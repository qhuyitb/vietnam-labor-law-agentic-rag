"""Chấm chất lượng câu trả lời của một lần chạy bằng judge (deviation #79).

Mỗi câu `answered` ngoài nhóm 4 thành một `JudgeItem` (xem `judge_items.py`), `jev_judge.py` hỏi
judge và tính chỉ số kiểu RAGAS. Judge theo `JUDGE_BACKEND`: `qwen` (mặc định, Qwen3-32B tự host,
`qwen_judge.py`) hoặc `jev` (TypeSafe Jev, chạy lại kết quả cũ). Lệnh này lo phần vận hành: chạy
tiếp được sau khi ngắt, tóm tắt, so hai run.

Kết quả chấm ghi dạng append vào `<out-dir>/<run-stem>.<backend>-<lang>.jsonl` (`.qwen-en.jsonl`,
`.jev-en.jsonl`, nên hai judge không ghi đè nhau), mỗi lần hỏi một dòng
`{id, group, attempt, lang, model, scores, error, context_source, context_truncated,
log_mismatch, run_file, run_config}`. Một câu "đã chấm" khi dòng cuối của nó không có `error`
(kể cả khi vài chỉ số là None); dòng có `error` được hỏi lại đến tối đa 3 lần. Chỉ số None
(thiếu đơn vị, request lỗi) không bao giờ thành 0: bảng nào cũng ghi `valid/attempted`.

Cách dùng:
    make eval-answers ARGS="score --file docs/results/baseline/agent-test-<giờ>.jsonl"
    make eval-answers ARGS="score --file <run.jsonl> --workers 4" # 4 request song song (vLLM gộp batch)
    make eval-answers ARGS="summary --file <run.jsonl>"          # dựng lại .md, không gọi judge
    make eval-answers ARGS="compare --a <agent.jsonl> --b <baseline.jsonl>"
    make eval-answers ARGS="check --file <run.jsonl>"            # một request, in phản hồi thô và chỉ số
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import requests

from lawrag.config import get_settings
from lawrag.eval.jev_judge import (
    JevScores,
    _parse_answers,
    ask_judge,
    build_request,
    judge_item,
    judge_model_name,
    metrics_from_probs,
)
from lawrag.eval.judge_items import JudgeItem, SkippedRow, build_items, run_config

MAX_ATTEMPTS = 3
METRICS = (
    "faithfulness",
    "contradiction_rate",
    "context_recall",
    "context_precision",
    "answer_correctness",
    "ac_conclusion",
    "ac_no_contradiction",
    "correctness_expected",
    "answer_relevancy",
)
# Nhóm 5 (tính toán): đáp án là con số tự tính kèm phép tính, không có nguyên văn trong điều luật,
# nên context_recall gần như luôn 0 và answer_correctness trừ điểm câu đúng số mà không chép phép
# tính (buổi chấm 22/11, deviation #82). Nhóm 5 đọc correctness_level/correctness_expected cùng
# `number_correct` tất định.
NOT_APPLICABLE = {5: frozenset({"context_recall", "answer_correctness"})}
JUDGE_NAMES = {"qwen": "Qwen3-32B", "jev": "Jev"}


def scored_path(run_path: Path, out_dir: Path, lang: str, backend: str) -> Path:
    return out_dir / f"{run_path.stem}.{backend}-{lang}.jsonl"


def read_scored(path: Path) -> dict[str, dict]:
    """id -> dòng cuối cùng của câu đó. Dòng hỏng (ghi dở khi bị ngắt) bị bỏ qua."""
    scored: dict[str, dict] = {}
    if not path.is_file():
        return scored
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and "id" in row:
                scored[row["id"]] = row
    return scored


def _ends_with_newline(path: Path) -> bool:
    with path.open("rb") as stream:
        stream.seek(-1, 2)
        return stream.read(1) == b"\n"


def pending(
    items: list[JudgeItem], scored: dict[str, dict], *, max_attempts: int = MAX_ATTEMPTS
) -> list[JudgeItem]:
    """Câu chưa chấm, hoặc dòng cuối có lỗi mà chưa đủ `max_attempts` lần hỏi."""
    todo = []
    for item in items:
        row = scored.get(item.id)
        if row is None or (row.get("error") and row.get("attempt", 1) < max_attempts):
            todo.append(item)
    return todo


def metric_value(row: dict | None, name: str) -> float | None:
    """Giá trị chỉ số của một dòng đã chấm: None khi thiếu hoặc không có lần hỏi nào thành công.

    Quy tắc chung cho `summarise`, `compare` và `judge_agreement`: dòng chỉ có lỗi "unparsed: ..."
    mà chỉ số vẫn tính được thì vẫn tính; dòng `repeats == 0` (request lỗi hết) thì không.
    """
    scores = (row or {}).get("scores") or {}
    if not scores.get("repeats") or name in NOT_APPLICABLE.get((row or {}).get("group"), ()):
        return None
    return scores.get(name)


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _stats(rows: list[dict]) -> dict[str, Any]:
    metrics = {}
    for name in METRICS:
        values = [v for r in rows if (v := metric_value(r, name)) is not None]
        metrics[name] = {"mean": _mean(values), "valid": len(values)}
    instab = [v for r in rows if (v := (r.get("scores") or {}).get("instability")) is not None]
    return {
        "attempted": len(rows),
        "errors": sum(1 for r in rows if r.get("error")),
        "metrics": metrics,
        "instability": _mean(instab),
        "input_tokens": sum((r.get("scores") or {}).get("input_tokens") or 0 for r in rows),
    }


def summarise(
    scored: dict[str, dict], items: list[JudgeItem], skipped: list[SkippedRow]
) -> dict[str, Any]:
    """Trung bình mỗi chỉ số trên giá trị hợp lệ, theo nhóm và toàn bộ; `scored` đã khử trùng."""
    ids = {i.id for i in items}
    rows = [r for k, r in scored.items() if k in ids]
    groups = {
        g: _stats([r for r in rows if r.get("group") == g])
        for g in sorted({r.get("group") for r in rows})
    }
    return {
        "n_scored": sum(1 for r in rows if (r.get("scores") or {}).get("repeats")),
        "dropped_by_generator": sum(i.dropped_by_generator for i in items),
        "overall": _stats(rows),
        "groups": groups,
        "skipped": dict(Counter(s.reason for s in skipped)),
        "n_items": len(items),
        "context_source": dict(Counter(r.get("context_source") for r in rows)),
        "context_truncated": sum(1 for r in rows if r.get("context_truncated")),
        "log_mismatch": sum(r.get("log_mismatch") or 0 for r in rows),
    }


def _fmt(value: float | None) -> str:
    return "-" if value is None else f"{value:.3f}"


def render_summary(
    result: dict[str, Any], *, name: str, lang: str, model: str | None, backend: str = "jev"
) -> str:
    lines = [
        f"# Chấm câu trả lời bằng {JUDGE_NAMES[backend]}: {name}",
        "",
        f"Mô hình: `{model or 'không rõ'}`, lời câu hỏi: `{lang}`. "
        f"{result['n_items']} câu cần chấm, {result['n_scored']} đã chấm; mỗi ô là `trung bình (hợp lệ/đã hỏi)`, "
        "chỉ số None không tính vào trung bình.",
        "",
    ]
    columns = [("tổng", None, result["overall"])] + [
        (f"nhóm {g}", g, s) for g, s in result["groups"].items()
    ]
    lines.append("| Chỉ số | " + " | ".join(c for c, _, _ in columns) + " |")
    lines.append("|---|" + "---|" * len(columns))
    for metric in METRICS:
        cells = []
        for _, group, stat in columns:
            m = stat["metrics"][metric]
            if metric in NOT_APPLICABLE.get(group, ()):
                cells.append("không áp dụng")
            else:
                cells.append(f"{_fmt(m['mean'])} ({m['valid']}/{stat['attempted']})")
        lines.append(f"| {metric} | " + " | ".join(cells) + " |")
    lines.append(
        "| instability (TB) | " + " | ".join(_fmt(s["instability"]) for _, _, s in columns) + " |"
    )
    lines.append("| câu lỗi | " + " | ".join(str(s["errors"]) for _, _, s in columns) + " |")
    lines += [
        "",
        "Nhóm 5: context_recall và answer_correctness không áp dụng (đáp án là con số tự tính, "
        "không có nguyên văn trong điều luật); cột tổng của hai chỉ số này không gồm nhóm 5. "
        "Nhóm 5 đọc correctness_level, correctness_expected và `number_correct` của `eval-citations`.",
        f"Tổng input tokens: {result['overall']['input_tokens']}.",
        f"Nguồn ngữ cảnh: {result['context_source']}; bị cắt: {result['context_truncated']}; "
        f"log khác chunk: {result['log_mismatch']}; "
        f"đoạn generate đã bỏ vì ngân sách token: {result['dropped_by_generator']}.",
        "Câu bỏ qua theo lý do: "
        + (", ".join(f"{k}={v}" for k, v in sorted(result["skipped"].items())) or "không")
        + ".",
        "",
    ]
    return "\n".join(lines)


def compare(scored_a: dict[str, dict], scored_b: dict[str, dict]) -> dict[str, Any]:
    """Trung bình riêng từng run và trung bình trên các id hợp lệ ở cả hai, theo nhóm và tổng.

    Hai run trả lời tập câu khác nhau nên trung bình riêng bị lệch; cột ghép cặp mới so được.
    """

    def cell(rows_a: dict[str, dict], rows_b: dict[str, dict], metric: str) -> dict[str, Any]:
        def valid(rows: dict[str, dict]) -> dict[str, float]:
            return {k: v for k, r in rows.items() if (v := metric_value(r, metric)) is not None}

        va, vb = valid(rows_a), valid(rows_b)
        both = sorted(va.keys() & vb.keys())
        return {
            "a_mean": _mean(list(va.values())),
            "a_valid": len(va),
            "b_mean": _mean(list(vb.values())),
            "b_valid": len(vb),
            "paired_n": len(both),
            "paired_a": _mean([va[k] for k in both]),
            "paired_b": _mean([vb[k] for k in both]),
        }

    def block(ra: dict[str, dict], rb: dict[str, dict]) -> dict[str, Any]:
        return {m: cell(ra, rb, m) for m in METRICS}

    groups = sorted(
        {r.get("group") for r in (*scored_a.values(), *scored_b.values())},
        key=lambda g: (g is None, g),
    )
    return {
        "overall": block(scored_a, scored_b),
        "groups": {
            g: block(
                {k: r for k, r in scored_a.items() if r.get("group") == g},
                {k: r for k, r in scored_b.items() if r.get("group") == g},
            )
            for g in groups
        },
    }


def render_compare(
    report: dict[str, Any], *, name_a: str, name_b: str, lang: str, backend: str = "jev"
) -> str:
    lines = [
        f"# So sánh {JUDGE_NAMES[backend]}: {name_a} (A) và {name_b} (B)",
        "",
        f"Lời câu hỏi `{lang}`. Mỗi chỉ số có hai phần: trung bình riêng của từng run "
        "(trên tập câu run đó trả lời, không so được trực tiếp) và trung bình trên các câu "
        "hợp lệ ở cả hai run (ghép cặp, `n` là số câu). Chỉ số None không tính.",
        "",
    ]
    blocks = [("Tổng", report["overall"])] + [(f"Nhóm {g}", b) for g, b in report["groups"].items()]
    for title, block in blocks:
        lines += [
            f"## {title}",
            "",
            "| Chỉ số | A riêng | B riêng | A ghép | B ghép | n ghép |",
            "|---|---|---|---|---|---|",
        ]
        for metric, c in block.items():
            lines.append(
                f"| {metric} | {_fmt(c['a_mean'])} ({c['a_valid']}) | "
                f"{_fmt(c['b_mean'])} ({c['b_valid']}) | {_fmt(c['paired_a'])} | "
                f"{_fmt(c['paired_b'])} | n={c['paired_n']} |"
            )
        lines.append("")
    return "\n".join(lines)


def _model_of(scored: dict[str, dict]) -> str | None:
    for row in scored.values():
        if row.get("model"):
            return row["model"]
    return None


def _write_summary(
    run: Path, args: argparse.Namespace, items: list[JudgeItem], skipped: list[SkippedRow]
) -> Path:
    scored = read_scored(scored_path(run, args.out_dir, args.lang, args.backend))
    text = render_summary(
        summarise(scored, items, skipped),
        name=run.stem,
        lang=args.lang,
        model=_model_of(scored),
        backend=args.backend,
    )
    out = args.out_dir / f"{run.stem}.{args.backend}-{args.lang}.md"
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"Đã ghi {out}")
    return out


def read_ids(path: Path) -> set[str]:
    """Id từ CSV có cột `id` (phiếu gán nhãn, UTF-8 có BOM) hoặc file chữ mỗi dòng một id."""
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            return {row["id"].strip() for row in csv.DictReader(stream) if row.get("id")}
    with path.open(encoding="utf-8-sig") as stream:
        return {line.strip() for line in stream if line.strip()}


def _load_items(
    parser: argparse.ArgumentParser, args: argparse.Namespace, settings: Any
) -> tuple[list[JudgeItem], list[SkippedRow]]:
    for path in (args.file, *args.questions, args.chunks):
        if not path.is_file():
            parser.error(f"không thấy file: {path}")
    items, skipped = build_items(
        args.file,
        args.questions,
        args.chunks,
        split=args.split,
        context_chars=settings.judge_context_chars,
    )
    if args.ids is not None:
        if not args.ids.is_file():
            parser.error(f"không thấy file: {args.ids}")
        wanted = read_ids(args.ids)
        missing = sorted(wanted - {i.id for i in items})
        if missing:
            print(
                f"Cảnh báo: {len(missing)} id trong --ids không có trong các câu chấm được: {missing}"
            )
        items = [i for i in items if i.id in wanted]
    return items, skipped


def _judge_with_reask(
    item: JudgeItem, settings: Any, session: requests.Session, args: argparse.Namespace
) -> JevScores:
    scores = judge_item(item, settings, session=session, lang=args.lang, repeats=args.repeats)
    if args.repeats == 1 and scores.uncertain_units > 0:
        # Đơn vị có xác suất trong vùng mơ hồ (chỉ Jev; Qwen trả 1/0): hỏi lại, lấy trung bình.
        again = judge_item(
            item,
            settings,
            session=session,
            lang=args.lang,
            repeats=settings.jev_uncertain_repeats,
        )
        if again.repeats > 0:
            # Lần hỏi đầu vẫn bị tính tiền: cộng token để tổng phản ánh đúng.
            again.input_tokens += scores.input_tokens
            scores = again
    return scores


def _score(parser: argparse.ArgumentParser, args: argparse.Namespace, settings: Any) -> int:
    if args.repeats < 1:
        parser.error("--repeats phải ≥ 1")
    if args.workers < 1:
        parser.error("--workers phải ≥ 1")
    if args.backend == "jev" and not settings.typesafe_api_key:
        parser.error("thiếu TYPESAFE_API_KEY trong .env")
    items, skipped = _load_items(parser, args, settings)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    path = scored_path(args.file, args.out_dir, args.lang, args.backend)
    scored = read_scored(path)
    todo = pending(items, scored)
    if args.limit:
        todo = todo[: args.limit]
    config = run_config(args.file)
    print(f"{len(items)} câu, {len(todo)} câu cần hỏi {JUDGE_NAMES[args.backend]} lần này.")
    with (
        requests.Session() as session,
        path.open("a", encoding="utf-8") as out,
        ThreadPoolExecutor(max_workers=args.workers) as pool,
    ):
        if path.stat().st_size > 0 and not _ends_with_newline(path):
            out.write("\n")  # lần trước bị ngắt giữa dòng: không dán dòng mới vào dòng hỏng
        # `map` giữ thứ tự; chỉ luồng chính ghi file nên dòng không xen nhau
        results = pool.map(lambda it: _judge_with_reask(it, settings, session, args), todo)
        for n, (item, scores) in enumerate(zip(todo, results, strict=True), 1):
            prev = scored.get(item.id)
            row = {
                "id": item.id,
                "group": item.group,
                "attempt": (prev.get("attempt", 1) + 1) if prev else 1,
                "lang": args.lang,
                "model": scores.model,
                "scores": scores.model_dump(),
                "error": scores.error,
                "context_source": item.context_source,
                "context_truncated": item.context_truncated,
                "log_mismatch": item.log_mismatch,
                "dropped_by_generator": item.dropped_by_generator,
                "run_file": args.file.name,
                "run_config": config,
            }
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
            scored[item.id] = row
            print(f"[{n}/{len(todo)}] {item.id} lần {row['attempt']}: {scores.error or 'ok'}")
    _write_summary(args.file, args, items, skipped)
    return 0


def _check_qwen(body: dict[str, Any], settings: Any, lang: str) -> dict[str, Any] | None:
    """Một lần hỏi Qwen, in đầu ra thô của mô hình; lỗi thì in lỗi và trả None."""
    with requests.Session() as session:
        payload, err = ask_judge(
            session, body, settings, lang=lang, seed=settings.judge_seed, sleep=time.sleep
        )
    print(f"{len(body['questions'])} câu hỏi, {settings.judge_base_url}")
    if payload is None:
        print(f"Lỗi: {err}")
        return None
    print(payload["raw"])
    print(f"input tokens: {payload['usage']['input_tokens']}")
    return payload


def _check(parser: argparse.ArgumentParser, args: argparse.Namespace, settings: Any) -> int:
    if args.backend == "jev" and not settings.typesafe_api_key:
        parser.error("thiếu TYPESAFE_API_KEY trong .env")
    items, _ = _load_items(parser, args, settings)
    if not items:
        parser.error("run không có câu nào để chấm")
    body, plan = build_request(
        items[0], model=judge_model_name(settings), lang=args.lang, nonce=uuid.uuid4().hex
    )
    print(f"{items[0].id}: ", end="")
    if args.backend == "qwen":
        payload = _check_qwen(body, settings, args.lang)
        if payload is None:
            return 1
    else:
        url = f"{settings.jev_base_url.rstrip('/')}/systemone"
        with requests.Session() as session:
            resp = session.post(
                url,
                json=body,
                headers={"Authorization": f"Bearer {settings.typesafe_api_key}"},
                timeout=settings.jev_timeout_s,
            )
        print(f"{len(body['questions'])} câu hỏi, HTTP {resp.status_code}")
        print(resp.text)
        if resp.status_code != 200:
            return 1
        try:
            payload = resp.json()
        except ValueError as exc:
            print(f"Không đọc được phản hồi: {exc!r}")
            return 1
    try:
        probs, correctness, unparsed = _parse_answers(payload["answers"], body["questions"])
    except (KeyError, TypeError, AttributeError) as exc:
        print(f"Không đọc được phản hồi: {exc!r}")
        return 1
    metrics = metrics_from_probs(plan, probs, correctness)
    print(f"Id đọc không được: {', '.join(unparsed) or 'không'}")
    print(f"Chỉ số tính được: {json.dumps(metrics, ensure_ascii=False)}")
    return 1 if unparsed else 0


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser, *, run: bool = True) -> None:
        if run:
            p.add_argument("--file", type=Path, required=True, help="JSONL của lần chạy cần chấm")
            p.add_argument(
                "--questions",
                type=Path,
                nargs="+",
                default=[settings.data_dir / "testset" / "questions.jsonl"],
                help="một hoặc nhiều file câu hỏi (run gộp nhiều file thì truyền đủ)",
            )
            p.add_argument(
                "--chunks", type=Path, default=settings.data_dir / "processed" / "chunks.jsonl"
            )
            p.add_argument("--split", choices=("dev", "test", "all"), default="all")
            p.add_argument(
                "--ids",
                type=Path,
                help="chỉ chấm các id trong file này (CSV có cột id, hoặc mỗi dòng một id)",
            )
        p.add_argument("--lang", choices=("en", "vi"), default="en", help="ngôn ngữ lời câu hỏi")
        p.add_argument("--out-dir", type=Path, default=Path("docs/results/judge"))

    p_score = sub.add_parser("score", help="hỏi judge, ghi thêm vào JSONL, chạy tiếp được")
    add_common(p_score)
    p_score.add_argument("--repeats", type=int, default=1, help="số lần hỏi mỗi câu (mặc định 1)")
    p_score.add_argument("--limit", type=int, default=0, help="chỉ hỏi N câu cần chấm (0 = hết)")
    p_score.add_argument(
        "--workers", type=int, default=1, help="số câu hỏi song song (Qwen trên vLLM: 4)"
    )
    p_sum = sub.add_parser("summary", help="dựng lại .md từ JSONL đã chấm, không gọi judge")
    add_common(p_sum)
    p_cmp = sub.add_parser("compare", help="so hai run đã chấm, có cột ghép cặp")
    p_cmp.add_argument("--a", type=Path, required=True, help="run A (thường là agent)")
    p_cmp.add_argument("--b", type=Path, required=True, help="run B (thường là bản cơ sở)")
    add_common(p_cmp, run=False)
    p_chk = sub.add_parser("check", help="gửi một request cho câu đầu tiên, in phản hồi thô")
    add_common(p_chk)
    args = parser.parse_args(argv)
    args.backend = settings.judge_backend

    if args.command == "compare":
        paths = [scored_path(p, args.out_dir, args.lang, args.backend) for p in (args.a, args.b)]
        for path in paths:
            if not path.is_file():
                parser.error(f"chưa có kết quả chấm: {path}")
        report = compare(read_scored(paths[0]), read_scored(paths[1]))
        out = args.out_dir / f"{args.a.stem}-vs-{args.b.stem}.{args.backend}-{args.lang}.md"
        text = render_compare(
            report, name_a=args.a.stem, name_b=args.b.stem, lang=args.lang, backend=args.backend
        )
        out.write_text(text, encoding="utf-8")
        print(text)
        print(f"Đã ghi {out}")
        return 0
    if args.command == "score":
        return _score(parser, args, settings)
    if args.command == "check":
        return _check(parser, args, settings)
    items, skipped = _load_items(parser, args, settings)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    _write_summary(args.file, args, items, skipped)
    return 0


if __name__ == "__main__":
    sys.exit(main())
