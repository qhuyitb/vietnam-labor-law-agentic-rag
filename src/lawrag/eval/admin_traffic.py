"""Dựng dữ liệu thật cho trang quản trị: hỏi thật qua API như người dùng (bước 7 buổi GPU, TODO GĐ 6).

Không ghi dữ liệu giả vào database (người dùng chọn cách B, 06/12): script chỉ gọi endpoint công khai
của API đang chạy (vLLM, PostgreSQL thật), nên mọi dòng ở `/admin` là do API tự ghi.

- Đăng ký vài tài khoản thử (`nguoidung<N>.<nhãn chạy>@example.com`, mật khẩu ngẫu nhiên in ra cuối)
  và hỏi thêm vài câu với tư cách khách (không đăng nhập, trong hạn mức khách). Email thử không nhận
  được mail xác minh nên API phải chạy với `AUTH_EMAIL_VERIFICATION=false`; còn bật thì script dừng.
- Khoảng 50 câu lấy từ bộ kiểm thử, đủ bốn loại kết quả: câu có căn cứ nhóm 1, 2, 3, 5 (answered),
  câu ngoài phạm vi (refused), câu không có căn cứ trong kho (no_basis), câu cần hỏi lại của
  `questions_hitl.jsonl` (clarify, trả lời bằng `clarify_reply` qua `/resume`; một câu bỏ dở không
  trả lời), cộng hai cặp câu nối tiếp trên cùng phiên.
- Bấm 👍/👎 cho mỗi câu trả lời theo nhãn của bộ kiểm thử (`judge`): trích dẫn trúng Điều nhãn thì
  "hữu ích", không thì "chưa tốt" kèm lý do. Câu nối tiếp không có nhãn nên không đánh giá.
- Mỗi tài khoản và khách gửi một góp ý chung.

Câu không trả lời được tự vào hàng đợi leo thang do graph ghi; script không đụng tới bảng nào.
Ghi từng lượt ra JSONL (`--out`), in bảng kết quả theo loại câu và outcome thực tế.
"""

from __future__ import annotations

import argparse
import json
import random
import secrets
import sys
import time
import uuid
from collections import Counter
from collections.abc import Callable, Generator, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import httpx

from lawrag.config import get_settings
from lawrag.eval.citation_eval import RunCitation, citation_matches
from lawrag.eval.testset import Question, read_questions

Kind = Literal["answered", "refused", "no_basis", "clarify", "follow_up"]

# Số câu mỗi loại; câu answered chia đều cho các nhóm trong ANSWERED_GROUPS
COUNTS: dict[str, int] = {"answered": 28, "refused": 6, "no_basis": 6, "clarify": 6}
ANSWERED_GROUPS = (1, 2, 3, 5)
ACCOUNTS = 3
# Hạn mức khách mặc định là 5 câu một ngày (`guest_quota_questions`), chừa một câu cho người chạy thử
GUEST_QUESTIONS = 4
GUEST = "khách"
TIMEOUT_S = 300.0
MAX_RETRIES = 3
MAX_WAIT_S = 900.0

# Hai cặp câu nối tiếp lấy từ bước 1 của buổi GPU (#172): câu sau chỉ hiểu được nhờ câu trước
FOLLOW_UPS: tuple[tuple[str, str], ...] = (
    (
        "Công ty cử tôi đi đào tạo nghề thì có phải ký hợp đồng đào tạo không?",
        "còn nếu tôi nghỉ việc trước thời hạn cam kết thì sao?",
    ),
    (
        "Thời gian thử việc tối đa là bao lâu?",
        "vậy lương trong thời gian đó được bao nhiêu?",
    ),
)

# Góp ý chung, mỗi người gửi một mục theo thứ tự tài khoản rồi khách
SITE_FEEDBACK: tuple[tuple[str, str], ...] = (
    (
        "feature",
        "Mong có thêm nút tải câu trả lời kèm trích dẫn về dạng PDF để gửi cho phòng nhân sự.",
    ),
    (
        "missing_document",
        "Không tìm thấy quy định về lao động là người giúp việc gia đình ở địa phương, nhờ bổ sung.",
    ),
    ("bug", "Trên điện thoại, khung trích dẫn đôi khi che mất nút gửi câu hỏi tiếp theo."),
    ("other", "Câu trả lời dễ hiểu, cảm ơn nhóm phát triển."),
)
GUEST_EMAIL = "khach.gopy@example.com"


@dataclass
class Item:
    """Một phiên hỏi: một câu, hoặc hai câu nối tiếp (`follow_up`)."""

    kind: Kind
    questions: list[str]
    source: Question | None = None
    # Câu bổ sung gửi qua /resume khi hệ thống hỏi lại; None là bỏ dở không trả lời
    reply: str | None = None
    owner: str = ""


@dataclass
class Report:
    rows: list[dict[str, Any]] = field(default_factory=list)
    errors: int = 0

    def outcomes(self) -> Counter[tuple[str, str]]:
        """Số lượt hỏi và lượt bổ sung theo (loại câu, outcome thực tế); lượt lỗi tính là "lỗi"."""
        return Counter(
            (r["kind"], r.get("outcome") or "lỗi")
            for r in self.rows
            if r["step"] in ("ask", "resume")
        )


def build_plan(questions: list[Question], hitl: list[Question], rng: random.Random) -> list[Item]:
    """Chọn câu theo COUNTS (tất định theo `rng`), thêm câu nối tiếp, xáo trộn, gán người hỏi."""
    items: list[Item] = []
    per_group = COUNTS["answered"] // len(ANSWERED_GROUPS)
    for group in ANSWERED_GROUPS:
        pool = [
            q
            for q in questions
            if q.group == group and q.has_basis and q.expected_route == "retrieve"
        ]
        items += [Item("answered", [q.question], q) for q in _sample(rng, pool, per_group)]
    refused = [q for q in questions if q.expected_route == "refuse"]
    items += [Item("refused", [q.question], q) for q in _sample(rng, refused, COUNTS["refused"])]
    no_basis = [q for q in questions if not q.has_basis]
    items += [Item("no_basis", [q.question], q) for q in _sample(rng, no_basis, COUNTS["no_basis"])]
    clarify = _sample(rng, [q for q in hitl if q.clarify_reply], COUNTS["clarify"])
    # Câu cuối bỏ dở để trang quản trị có một câu đang chờ bổ sung
    items += [
        Item("clarify", [q.question], q, reply=q.clarify_reply if i < len(clarify) - 1 else None)
        for i, q in enumerate(clarify)
    ]
    items += [Item("follow_up", list(pair)) for pair in FOLLOW_UPS]
    rng.shuffle(items)
    _assign_owners(items)
    return items


def _sample(rng: random.Random, pool: list[Question], k: int) -> list[Question]:
    if len(pool) < k:
        raise SystemExit(f"bộ kiểm thử thiếu câu: cần {k}, chỉ có {len(pool)}")
    return rng.sample(sorted(pool, key=lambda q: q.id), k)


def _assign_owners(items: list[Item]) -> None:
    """Xoay vòng tài khoản và khách; khách hỏi tối đa GUEST_QUESTIONS câu, phần dư chuyển cho tài
    khoản."""
    owners = [*account_names(), GUEST]
    guest_used = 0
    for i, item in enumerate(items):
        owner = owners[i % len(owners)]
        if owner == GUEST:
            if guest_used + len(item.questions) <= GUEST_QUESTIONS:
                guest_used += len(item.questions)
            else:
                owner = owners[i % ACCOUNTS]
        item.owner = owner


def account_names() -> list[str]:
    return [f"nguoidung{n}" for n in range(1, ACCOUNTS + 1)]


def judge(item: Item, answer: dict[str, Any]) -> tuple[str, list[str], str | None] | None:
    """Đánh giá như người dùng biết đáp án: (rating, reasons, comment), None là không đánh giá."""
    source = item.source
    if source is None or answer.get("answer_id") is None:
        return None
    outcome = answer.get("outcome")
    if source.expected_route == "refuse":
        if outcome == "refused":
            return "up", [], None
        return "down", ["other"], "Câu này ngoài phạm vi pháp luật lao động, không nên trả lời."
    if not source.has_basis:
        if outcome in ("no_basis", "refused"):
            return "up", [], None
        return "down", ["wrong_info"], "Kho không có căn cứ cho câu này mà vẫn trả lời."
    if outcome != "answered":
        return (
            "down",
            ["incomplete"],
            "Luật có quy định về việc này nhưng không nhận được câu trả lời.",
        )
    cited = [RunCitation.model_validate(c) for c in answer.get("citations") or []]
    if any(
        citation_matches(c, gold, doc_num_by_passage={}, doc_num_by_doc_id={})
        for c in cited
        for gold in source.gold
    ):
        return "up", [], None
    labels = "; ".join(g.label() for g in source.gold)
    return "down", ["wrong_citation"], f"Căn cứ đúng phải là {labels}."


def new_session_id() -> str:
    return f"adm-{uuid.uuid4().hex}"


def post(
    client: httpx.Client, path: str, body: dict[str, Any], *, sleep: Callable[[float], None]
) -> httpx.Response:
    """POST, chờ rồi gửi lại khi bị rate limit (429), tối đa MAX_RETRIES lần."""
    r = client.post(path, json=body)
    for _ in range(MAX_RETRIES):
        if r.status_code != 429:
            break
        wait = float(r.headers.get("Retry-After") or 10)
        if wait > MAX_WAIT_S:  # hết hạn mức ngày của khách: không chờ cả ngày, trả 429 để báo lỗi
            break
        print(f"  429 ở {path}, chờ {wait:.0f} giây", file=sys.stderr)
        sleep(wait)
        r = client.post(path, json=body)
    return r


def sign_up(
    client: httpx.Client, email: str, password: str, name: str, *, sleep: Callable[[float], None]
) -> None:
    """Đăng ký (đặt cookie phiên cho `client`); email đã có thì đăng nhập."""
    r = post(
        client,
        "/auth/register",
        {"email": email, "password": password, "display_name": name},
        sleep=sleep,
    )
    if r.status_code == 409:
        r = post(client, "/auth/login", {"email": email, "password": password}, sleep=sleep)
    if r.status_code not in (200, 201):
        raise SystemExit(f"không đăng ký được {email}: HTTP {r.status_code} {r.text[:200]}")
    # API bật xác minh email thì đăng ký không đặt cookie: các câu sau sẽ thành câu của khách
    if r.json().get("email_verified") is False:
        raise SystemExit(
            f"{email} chưa xác minh email nên không có phiên đăng nhập: "
            "chạy API với AUTH_EMAIL_VERIFICATION=false khi dựng dữ liệu cho trang quản trị"
        )


def run_item(
    client: httpx.Client, item: Item, *, sleep: Callable[[float], None]
) -> Iterator[dict[str, Any]]:
    """Chạy một phiên, trả từng bản ghi (hỏi, bổ sung, đánh giá) để ghi JSONL."""
    session_id = new_session_id()
    base = {
        "kind": item.kind,
        "owner": item.owner,
        "session_id": session_id,
        "id": item.source.id if item.source else None,
    }
    for text in item.questions:
        answer = yield from _ask(
            client,
            "/invoke",
            {"question": text, "session_id": session_id},
            {**base, "step": "ask", "text": text},
            sleep=sleep,
        )
        if answer is None:
            return
        if answer.get("awaiting_reply") and item.reply:
            answer = yield from _ask(
                client,
                "/resume",
                {"session_id": session_id, "reply": item.reply},
                {**base, "step": "resume", "text": item.reply},
                sleep=sleep,
            )
            if answer is None:
                return
        verdict = judge(item, answer)
        if verdict:
            rating, reasons, comment = verdict
            body = {
                "answer_id": answer["answer_id"],
                "session_id": session_id,
                "rating": rating,
                "reasons": reasons,
                "comment": comment,
            }
            try:
                status: int | None = post(
                    client, "/feedback/answers", body, sleep=sleep
                ).status_code
            except httpx.HTTPError:
                status = None
            yield {
                **base,
                "step": "feedback",
                "rating": rating,
                "reasons": reasons,
                "status": status,
            }


def _ask(
    client: httpx.Client,
    path: str,
    body: dict[str, Any],
    record: dict[str, Any],
    *,
    sleep: Callable[[float], None],
) -> Generator[dict[str, Any], None, dict[str, Any] | None]:
    """Gửi câu hỏi hoặc câu bổ sung, yield bản ghi, trả về `Answer` (None khi lỗi)."""
    started = time.perf_counter()
    try:
        r = post(client, path, body, sleep=sleep)
    except httpx.HTTPError as exc:
        yield {**record, "status": None, "error": repr(exc)}
        return None
    seconds = round(time.perf_counter() - started, 1)
    if r.status_code != 200:
        yield {**record, "status": r.status_code, "error": r.text[:300], "seconds": seconds}
        return None
    answer = r.json()
    yield {
        **record,
        "status": 200,
        "outcome": answer.get("outcome"),
        "awaiting_reply": answer.get("awaiting_reply", False),
        "answer_id": answer.get("answer_id"),
        "citations": [c.get("citation") for c in answer.get("citations") or []],
        "seconds": seconds,
    }
    return answer


def run(
    plan: list[Item],
    make_client: Callable[[], httpx.Client],
    *,
    tag: str,
    out: Path | None,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[Report, dict[str, str]]:
    """Đăng ký tài khoản, chạy hết `plan`, gửi góp ý chung. Trả báo cáo và mật khẩu từng email."""
    report = Report()
    passwords: dict[str, str] = {}
    clients: dict[str, httpx.Client] = {GUEST: make_client()}
    for name in account_names():
        email = f"{name}.{tag}@example.com"
        passwords[email] = secrets.token_urlsafe(12)
        clients[name] = make_client()
        sign_up(clients[name], email, passwords[email], f"Người dùng thử {name[-1]}", sleep=sleep)
    sink = out.open("a", encoding="utf-8") if out else None
    try:

        def record(row: dict[str, Any]) -> None:
            report.rows.append(row)
            if row.get("error") or (row.get("status") or 0) >= 400:
                report.errors += 1
            if sink:
                sink.write(json.dumps(row, ensure_ascii=False) + "\n")
                sink.flush()

        for n, item in enumerate(plan, 1):
            print(f"[{n}/{len(plan)}] {item.kind} ({item.owner}): {item.questions[0][:70]}")
            for row in run_item(clients[item.owner], item, sleep=sleep):
                if row["step"] != "feedback":
                    print(
                        f"  {row['step']}: {row.get('outcome') or row.get('error')}"
                        f" ({row.get('seconds', '?')} s)"
                    )
                record(row)
        for (kind, content), owner in zip(SITE_FEEDBACK, [*account_names(), GUEST], strict=False):
            body = {"kind": kind, "content": content}
            if owner == GUEST:
                body["email"] = GUEST_EMAIL
            r = post(clients[owner], "/feedback/site", body, sleep=sleep)
            record({"step": "site", "kind": kind, "owner": owner, "status": r.status_code})
    finally:
        if sink:
            sink.close()
        for client in clients.values():
            client.close()
    return report, passwords


def summary(report: Report) -> str:
    """Bảng số lượt theo loại câu (dự kiến) × outcome thực tế, cộng số đánh giá và lỗi."""
    counts = report.outcomes()
    outcomes = ["answered", "clarify", "refused", "no_basis", "lỗi"]
    lines = ["| loại câu | " + " | ".join(outcomes) + " |", "|---" * (len(outcomes) + 1) + "|"]
    for kind in ["answered", "refused", "no_basis", "clarify", "follow_up"]:
        cells = [str(counts.get((kind, o), 0)) for o in outcomes]
        lines.append(f"| {kind} | " + " | ".join(cells) + " |")
    ratings = Counter(r["rating"] for r in report.rows if r["step"] == "feedback")
    lines.append("")
    lines.append(
        f"Đánh giá: {ratings.get('up', 0)} hữu ích, {ratings.get('down', 0)} chưa tốt. "
        f"Lỗi: {report.errors}."
    )
    seen = {o for (_, o) in counts}
    missing = [o for o in outcomes[:4] if o not in seen]
    if missing:
        lines.append(f"Chưa có outcome: {', '.join(missing)}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    testset = settings.data_dir / "testset"
    parser = argparse.ArgumentParser(description="Hỏi thật qua API để trang quản trị có dữ liệu")
    parser.add_argument("--api", required=True, help="địa chỉ API, vd http://127.0.0.1:8090")
    parser.add_argument("--questions", type=Path, default=testset / "questions.jsonl")
    parser.add_argument("--hitl", type=Path, default=testset / "questions_hitl.jsonl")
    parser.add_argument("--seed", type=int, default=0, help="seed chọn câu")
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="file JSONL ghi từng lượt (mặc định data/admin_traffic/<thời điểm>.jsonl)",
    )
    parser.add_argument("--dry-run", action="store_true", help="chỉ in kế hoạch, không gọi API")
    args = parser.parse_args(argv)

    plan = build_plan(
        read_questions(args.questions), read_questions(args.hitl), random.Random(args.seed)
    )
    asked = sum(len(item.questions) for item in plan)
    print(
        f"{len(plan)} phiên, {asked} câu hỏi, "
        f"{sum(1 for i in plan if i.reply)} câu bổ sung qua /resume"
    )
    if args.dry_run:
        for item in plan:
            ident = item.source.id if item.source else "-"
            print(f"{item.kind:9} {ident:6} {item.owner:11} {' → '.join(item.questions)}")
        return 0

    tag = datetime.now().strftime("%Y%m%d%H%M")
    out = args.out or settings.data_dir / "admin_traffic" / f"{tag}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    report, passwords = run(
        plan, lambda: httpx.Client(base_url=args.api, timeout=TIMEOUT_S), tag=tag, out=out
    )
    print()
    print(summary(report))
    print(f"\nTừng lượt: {out}")
    print("Tài khoản thử (mật khẩu chỉ in ở đây):")
    for email, password in passwords.items():
        print(f"  {email}  {password}")
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
