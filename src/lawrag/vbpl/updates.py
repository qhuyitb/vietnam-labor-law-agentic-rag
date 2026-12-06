"""Cập nhật tăng dần từ nguồn: hỏi vbpl.vn có gì đăng mới hoặc đăng lại kể từ lần trước.

Vì sao cần: `discover` dùng diagram đã cache, `crawl` bỏ qua văn bản đã có raw, nên chạy lại hai
bước đó không bao giờ thấy văn bản ban hành sau snapshot, cũng không tải lại văn bản đã đổi trên
nguồn. `delta` thì dò lại từng văn bản (2 request × ~2.300 văn bản, hơn 25 phút).

Cách làm (thăm dò 06/12, docs/notes/vbpl-survey.md mục 12):
1. Lật `POST /doc/all` sắp `publicDate` giảm dần, dừng khi tới mốc của lần trước. `publicDate` là
   thời điểm đăng **gần nhất**: văn bản cũ được biên tập lại cũng nhảy lên đầu. Mốc là `publicDate`
   mới nhất trong danh mục đã tải (`make coverage`) hoặc lần cập nhật trước, lùi lại
   `--overlap-days` ngày để bù item trượt trang khi nguồn đăng thêm văn bản trong lúc lật.
2. Văn bản trong kho (`manifest.jsonl`) có trong cửa sổ: được đăng lại, tải lại doc, history, diagram.
3. Văn bản quy phạm pháp luật trung ương ngoài kho: lấy diagram, đọc chiều ra
   (`documentNamesByType`, văn bản này tác động lên ai). Đích trong kho thì tải lại diagram của nó
   để `discover` thấy cạnh mới (lá hiệu lực, văn bản hướng dẫn); mã đổi hiệu lực (1/5/6/10/11/12)
   thì tải lại cả doc và history. Phần lớn văn bản bị sửa, bãi bỏ **không** được nguồn đăng lại,
   nên bước này không bỏ được. Mã 7 (hợp nhất) bỏ qua. Chỉ diễn giải cạnh có đích trong kho: mã lạ
   (`vocab.py`) trên cạnh chạm kho thì dừng cả lần chạy; trên cạnh khác thì chỉ in cảnh báo (06/12
   nguồn đã có mã 17, 18 chưa kiểm chứng, đều ngoài kho).
4. Ghi `data/raw/catalog/updates/<thời điểm>.json`: các item của cửa sổ (văn bản quy phạm trung
   ương và văn bản trong kho), cặp (id, publicDate) đã xử lý, và mốc mới. `coverage.read_catalog`
   đọc các file này, nên văn bản lao động mới thành điểm xuất phát của `discover` như danh mục.

Lần chạy sau bỏ qua cặp (id, publicDate) đã xử lý. Lỗi tạm thời (mạng, 5xx) thì item đó không
được đánh dấu, mốc mới không vượt qua nó, và lệnh trả mã 1; chạy lại sẽ thử lại. Id lỗi ở 3 lần
chạy (`GIVE_UP_AFTER`) thì bỏ cuộc: đánh dấu đã xử lý, ghi vào `report.gave_up`, in cảnh báo, để
một văn bản nguồn trả 5xx mãi không chặn mọi lần cập nhật sau. Không xóa gì
trong `data/raw`; tải đè doc, history, diagram như `crawler --refresh`.

Sau lệnh này chạy `make discover crawl process knowledge load-db index-sync` (DAG Airflow chế độ
`incremental` làm đúng chuỗi đó).

Bỏ sót đã biết: nguồn đổi trạng thái mà không đăng lại văn bản; quan hệ nguồn thêm vào một văn bản
sau khi nó đã được xử lý; item trượt trang quá khoảng chồng. `--full` (chế độ `full_check`) tải lại
doc, history, diagram của cả kho để bắt các trường hợp này.

Cách chạy:
    python -m lawrag.vbpl.updates --dry-run            # chỉ báo cáo, không ghi gì vào data/raw
    python -m lawrag.vbpl.updates                      # tải phần đổi
    python -m lawrag.vbpl.updates --since 2026-10-01   # đặt mốc tay
    python -m lawrag.vbpl.updates --full               # thêm: tải lại cả kho (~7 nghìn request)
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from lawrag.config import get_settings
from lawrag.domain import is_local_text
from lawrag.storage.raw import RawStore
from lawrag.vbpl.client import DocumentNotFoundError, GatewayClient, GatewayError
from lawrag.vbpl.coverage import NORMATIVE_GROUP, is_candidate, pages_mark, updates_dir
from lawrag.vbpl.crawler import crawl
from lawrag.vbpl.vocab import (
    CONSOLIDATION_CODE,
    VALIDITY_CODES,
    UnknownCodeError,
    reference_type,
)

JsonDict = dict[str, Any]

PAGE_SIZE = 500
DEFAULT_OVERLAP_DAYS = 7
# 40 trang × 500 = 20 nghìn lượt đăng; hai tháng 10–12/2026 mới có 11 trang
DEFAULT_MAX_PAGES = 40
# Một id lỗi tạm thời ở chừng này lần chạy thì bỏ cuộc (đánh dấu đã xử lý, in cảnh báo)
GIVE_UP_AFTER = 3

__all__ = [
    "UpdatePlan",
    "apply_update",
    "checkpoint",
    "list_since",
    "main",
    "plan_update",
    "seen",
    "updates_dir",
]


def _pub(item: JsonDict) -> str:
    return str(item.get("publicDate") or "")


def _update_files(store: RawStore) -> list[JsonDict]:
    return [store.read_json(p) or {} for p in sorted(updates_dir(store).glob("*.json"))]


def checkpoint(store: RawStore) -> str | None:
    """Mốc của lần cập nhật kế tiếp: `publicDate` mới nhất mà kho đã xét xong; None nếu chưa có."""
    marks = [pages_mark(store)] + [str(u.get("checkpoint") or "") for u in _update_files(store)]
    marks = [m for m in marks if m]
    return max(marks) if marks else None


def seen(store: RawStore) -> set[tuple[str, str]]:
    """Các cặp (id, publicDate) mà những lần trước đã xử lý xong."""
    return {
        (str(doc_id), str(public))
        for update in _update_files(store)
        for doc_id, public in update.get("processed") or []
    }


def _minus_days(mark: str, days: int) -> str:
    """Lùi mốc `days` ngày; publicDate có phần nghìn giây dài ngắn khác nhau nên chỉ đọc 19 ký tự."""
    moment = datetime.fromisoformat(mark[:19]) - timedelta(days=days)
    return moment.isoformat(timespec="seconds")


def list_since(
    client: GatewayClient,
    since: str,
    *,
    max_pages: int = DEFAULT_MAX_PAGES,
    page_size: int = PAGE_SIZE,
    log=print,
) -> list[JsonDict]:
    """Các item có `publicDate >= since`, mới nhất trước, mỗi id một lần."""
    found: dict[str, JsonDict] = {}
    for page in range(1, max_pages + 1):
        payload = client.list_documents(
            page_size=page_size, page_number=page, sort_by="publicDate", sort_direction="desc"
        )
        items = payload.get("items") or []
        for item in items:
            if item.get("id") and _pub(item) >= since:
                found.setdefault(str(item["id"]), item)
        if len(items) < page_size or _pub(items[-1]) < since:
            log(f"listing: {page} pages by publicDate back to {since}, {len(found)} documents")
            return list(found.values())
    raise SystemExit(
        f"{max_pages} pages without reaching {since}: the window is too large for an "
        "incremental update; run the DAG with mode=full_check (or raise --max-pages)"
    )


def _is_central(item: JsonDict) -> bool:
    """Văn bản quy phạm pháp luật trung ương: loại có thể tác động lên văn bản trong kho."""
    doc_type = item.get("docType")
    if not isinstance(doc_type, dict) or doc_type.get("parentCode") != NORMATIVE_GROUP:
        return False
    return not is_local_text(item.get("title"), item.get("agencyName"), item.get("docNum"))


@dataclass
class UpdatePlan:
    """Việc phải làm, dựng từ danh mục và diagram; chưa ghi gì xuống đĩa."""

    items: list[JsonDict]  # item của cửa sổ đáng lưu: quy phạm trung ương hoặc có trong kho
    new_candidates: list[str] = field(default_factory=list)
    republished: list[str] = field(default_factory=list)
    affected: dict[str, set[int]] = field(default_factory=dict)  # id trong kho -> mã quan hệ
    sources: dict[str, set[str]] = field(default_factory=dict)  # id trong kho -> item tác động
    diagrams: dict[str, JsonDict] = field(default_factory=dict)  # diagram của văn bản ngoài kho
    failed: list[str] = field(default_factory=list)  # item lỗi tạm thời, chưa xét được
    checked: list[str] = field(default_factory=list)  # item đã xét lần này
    # Mã quan hệ ngoài bảng đóng băng trên cạnh không chạm kho: mã -> item, để kiểm tay
    unknown_codes: dict[str, list[str]] = field(default_factory=dict)

    @property
    def refresh_docs(self) -> set[str]:
        """Tải lại doc và history: văn bản được đăng lại, hoặc bị đổi hiệu lực."""
        hit = {doc_id for doc_id, codes in self.affected.items() if codes & VALIDITY_CODES}
        return set(self.republished) | hit

    @property
    def refresh_diagrams(self) -> set[str]:
        """Tải lại diagram: văn bản được đăng lại, hoặc có quan hệ mới từ văn bản mới."""
        return set(self.republished) | set(self.affected)


def plan_update(
    client: GatewayClient,
    items: list[JsonDict],
    *,
    corpus: set[str],
    skip: set[tuple[str, str]],
    log=print,
) -> UpdatePlan:
    """Xếp loại item của cửa sổ, gọi diagram cho văn bản ngoài kho. Không ghi đĩa."""
    plan = UpdatePlan(items=[i for i in items if str(i["id"]) in corpus or _is_central(i)])
    for item in plan.items:
        doc_id = str(item["id"])
        if (doc_id, _pub(item)) in skip:
            continue
        if doc_id in corpus:
            plan.republished.append(doc_id)
            plan.checked.append(doc_id)
            continue
        try:
            diagram = client.get_diagram(doc_id)
        except DocumentNotFoundError:
            log(f"  [{doc_id}] diagram gone upstream (4xx), skipped")
            plan.checked.append(doc_id)
            continue
        except GatewayError as exc:
            log(f"  [{doc_id}] diagram failed: {exc}")
            plan.failed.append(doc_id)
            continue
        if is_candidate(item):
            # Văn bản lao động mới thành seed, discover sẽ đọc diagram của nó ở cả hai chiều:
            # mã lạ ở bất kỳ đâu thì dừng ngay tại đây, nêu rõ văn bản, thay vì để discover dừng sau
            for key in ("documentNamesByType", "documentNamesBySource"):
                for raw_code in diagram.get(key) or {}:
                    try:
                        reference_type(raw_code)
                    except UnknownCodeError as exc:
                        raise UnknownCodeError(f"{doc_id} (new labor document): {exc}") from exc
            plan.new_candidates.append(doc_id)
        plan.diagrams[doc_id] = diagram
        plan.checked.append(doc_id)
        for raw_code, targets in (diagram.get("documentNamesByType") or {}).items():
            hits = [str(t["id"]) for t in targets or [] if t and str(t.get("id")) in corpus]
            try:
                code = reference_type(raw_code).code
            except UnknownCodeError as exc:
                if hits:
                    # Cạnh chạm vào kho mà không biết nghĩa: dừng, không gán mặc định
                    raise UnknownCodeError(f"{doc_id} -> {', '.join(hits)}: {exc}") from exc
                # Cạnh không chạm kho thì không được diễn giải ở đâu; ghi lại để kiểm tay
                plan.unknown_codes.setdefault(str(raw_code), []).append(doc_id)
                continue
            if code == CONSOLIDATION_CODE:
                continue
            for target_id in hits:
                plan.affected.setdefault(target_id, set()).add(code)
                plan.sources.setdefault(target_id, set()).add(doc_id)
    return plan


def apply_update(
    client: GatewayClient,
    store: RawStore,
    plan: UpdatePlan,
    *,
    since: str,
    snapshot_date: str,
    extra_docs: set[str] | None = None,
    extra_diagrams: set[str] | None = None,
    log=print,
) -> int:
    """Tải phần đổi rồi ghi file cập nhật; trả số văn bản tải lỗi tạm thời."""
    store.ensure()
    for doc_id, diagram in plan.diagrams.items():
        store.write_json(store.diagrams / f"{doc_id}.json", diagram)

    bad: set[str] = set()
    docs = sorted(plan.refresh_docs | (extra_docs or set()))
    for n, doc_id in enumerate(docs, start=1):
        stats = crawl(
            client,
            store,
            [doc_id],
            snapshot_date=snapshot_date,
            refresh=True,
            # id từng lỗi 4xx ở bước khác (ví dụ diagram) vẫn phải thử lại khi nguồn vừa đổi nó
            retry_failures=True,
            log=lambda *_: None,
        )
        if stats["failed"]:
            bad.add(doc_id)
            log(f"  [{doc_id}] refresh failed")
        if n % 100 == 0:
            log(f"  refreshed {n}/{len(docs)} documents")
    diagrams = sorted(plan.refresh_diagrams | (extra_diagrams or set()))
    for n, doc_id in enumerate(diagrams, start=1):
        try:
            store.write_json(store.diagrams / f"{doc_id}.json", client.get_diagram(doc_id))
        except DocumentNotFoundError as exc:
            store.record_failure(doc_id, "diagram", str(exc))
            log(f"  [{doc_id}] diagram gone upstream (4xx)")
        except GatewayError as exc:
            bad.add(doc_id)
            log(f"  [{doc_id}] diagram refresh failed: {exc}")
        if n % 100 == 0:
            log(f"  refreshed {n}/{len(diagrams)} diagrams")

    # Lỗi lặp lại ở GIVE_UP_AFTER lần chạy (tính cả lần này) thì bỏ cuộc, để một văn bản nguồn trả
    # 5xx mãi không chặn mọi lần cập nhật sau; id bỏ cuộc được ghi lại và in cảnh báo
    errors = set(plan.failed) | bad
    history = Counter(
        doc_id
        for update in _update_files(store)
        for doc_id in (update.get("report") or {}).get("errors") or []
    )
    gave_up = {doc_id for doc_id in errors if history[doc_id] + 1 >= GIVE_UP_AFTER}
    for doc_id in sorted(gave_up):
        log(
            f"  WARNING [{doc_id}] failed {GIVE_UP_AFTER} runs in a row, giving up; check it by hand"
        )
    # Item chưa xong: lỗi diagram, văn bản đăng lại tải lỗi, hoặc tác động lên đích tải lỗi
    still_bad = bad - gave_up
    unfinished = (set(plan.failed) - gave_up) | still_bad
    for target in still_bad:
        unfinished |= plan.sources.get(target, set())
    by_id = {str(i["id"]): i for i in plan.items}
    processed = [
        [doc_id, _pub(by_id[doc_id])]
        for doc_id in plan.checked + sorted(gave_up & set(plan.failed))
        if doc_id not in unfinished
    ]
    pending = [_pub(i) for i in plan.items if str(i["id"]) in unfinished]
    # Mốc mới không vượt qua item chưa xong, để lần sau còn lật tới nó
    mark = min(pending) if pending else max((_pub(i) for i in plan.items), default=since)
    now = datetime.now()
    checked_at = now.isoformat(timespec="seconds")
    store.write_json(
        # micro giây trong tên để hai lần chạy cùng một giây không ghi đè nhau; tên sắp theo thời gian
        updates_dir(store) / f"{now.strftime('%Y%m%dT%H%M%S%f')}.json",
        {
            "checked_at": checked_at,
            "since": since,
            "checkpoint": mark,
            "items": plan.items,
            "processed": processed,
            "report": {
                "new_candidates": plan.new_candidates,
                "republished": plan.republished,
                "affected": {k: sorted(v) for k, v in sorted(plan.affected.items())},
                "failed": sorted(unfinished),
                "errors": sorted(errors),
                "gave_up": sorted(gave_up),
            },
        },
    )
    return len(unfinished)


def format_report(plan: UpdatePlan, names: dict[str, str]) -> str:
    """Báo cáo text: văn bản lao động mới, văn bản trong kho đăng lại, bị tác động theo mã."""
    by_id = {str(i["id"]): i for i in plan.items}
    label = {doc_id: str(i.get("docNum") or "?") for doc_id, i in by_id.items()}
    label.update(names)
    lines = [
        f"window: {len(plan.items)} normative or corpus documents, {len(plan.checked)} checked "
        f"now, {len(plan.failed)} failed",
        f"new labor documents (discover seeds): {len(plan.new_candidates)}",
    ]
    for doc_id in plan.new_candidates:
        lines.append(f"  {doc_id}\t{label[doc_id]}\t{str(by_id[doc_id].get('title') or '')[:100]}")
    lines.append(f"corpus documents republished: {len(plan.republished)}")
    for doc_id in plan.republished:
        lines.append(f"  {doc_id}\t{label.get(doc_id, '?')}")
    codes = Counter(code for found in plan.affected.values() for code in found)
    lines.append(
        f"corpus documents hit by a new document: {len(plan.affected)} ("
        + ", ".join(f"code {c}: {n}" for c, n in sorted(codes.items()))
        + ")"
    )
    for doc_id, found in sorted(plan.affected.items()):
        via = ", ".join(sorted(label.get(s, s) for s in plan.sources.get(doc_id, ())))
        lines.append(f"  {doc_id}\t{label.get(doc_id, '?')}\tcodes {sorted(found)} from {via}")
    for raw_code, doc_ids in sorted(plan.unknown_codes.items()):
        lines.append(
            f"WARNING unknown referenceType {raw_code} (edges outside the corpus, ignored; "
            f"verify on vbpl.vn and add to vocab.py): {', '.join(doc_ids[:5])}"
        )
    lines.append(
        f"to refresh: {len(plan.refresh_docs)} documents (doc + history), "
        f"{len(plan.refresh_diagrams)} diagrams"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None, client: GatewayClient | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--raw-dir", type=Path, default=settings.raw_dir)
    parser.add_argument("--since", help="mốc YYYY-MM-DD; mặc định lấy từ danh mục và lần trước")
    parser.add_argument("--overlap-days", type=int, default=DEFAULT_OVERLAP_DAYS)
    parser.add_argument("--max-pages", type=int, default=DEFAULT_MAX_PAGES)
    parser.add_argument("--dry-run", action="store_true", help="chỉ báo cáo, không ghi data/raw")
    parser.add_argument(
        "--full", action="store_true", help="tải lại thêm doc, history, diagram của cả kho"
    )
    args = parser.parse_args(argv)

    store = RawStore(args.raw_dir)
    manifest = {str(r["id"]): r for r in store.read_jsonl(store.manifest)}
    if not manifest:
        raise SystemExit(f"{store.manifest} is empty; run make discover crawl first")
    if args.since:
        since = args.since
    else:
        mark = checkpoint(store)
        if mark is None:
            raise SystemExit(
                f"no checkpoint: {store.root / 'catalog'} is empty; "
                "run make coverage first or pass --since YYYY-MM-DD"
            )
        since = _minus_days(mark, args.overlap_days)

    client = client or GatewayClient()
    items = list_since(client, since, max_pages=args.max_pages)
    plan = plan_update(client, items, corpus=set(manifest), skip=seen(store))
    names = {doc_id: str(row.get("docNum") or "?") for doc_id, row in manifest.items()}
    print(format_report(plan, names))
    if args.dry_run:
        print("dry run: nothing written")
        return 1 if plan.failed else 0

    extra_docs = set(manifest) if args.full else set()
    extra_diagrams = (
        {str(r["id"]) for r in store.read_jsonl(store.discovered)} if args.full else set()
    )
    errors = apply_update(
        client,
        store,
        plan,
        since=since,
        snapshot_date=settings.snapshot_date,
        extra_docs=extra_docs,
        extra_diagrams=extra_diagrams,
    )
    print(f"wrote {updates_dir(store)}; {errors} documents failed (run again to retry)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
