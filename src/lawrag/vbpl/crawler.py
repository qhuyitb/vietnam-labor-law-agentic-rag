"""Tải raw JSON (văn bản và lịch sử hiệu lực) cho mọi id đã gom về data/raw.

Chạy lại được và tiếp tục được: file docs/{id}.json đã có chính là điểm đánh dấu, nên lần chạy
sau chỉ tải phần còn thiếu. Lỗi vĩnh viễn (4xx) ghi vào failed_ids.txt và lần sau bỏ qua, trừ khi
truyền --retry-failures. Không xóa gì; muốn tải đè thì dùng --refresh.

Mỗi văn bản tải xong thêm một dòng vào manifest.jsonl gồm các trường mà các bước sau sẽ lọc
(số hiệu, mã hiệu lực, các mốc ngày, độ dài nội dung, số thẻ prov-article), hai vân tay
content_hash và meta_hash để lần snapshot sau so được bằng `make delta`, và snapshot_date lấy
từ cấu hình, để kho luôn nói được dữ liệu là ảnh chụp tại thời điểm nào.

Cách chạy:
    python -m lawrag.vbpl.crawler                # lấy id từ data/raw/discovered.jsonl
    python -m lawrag.vbpl.crawler --ids 139264 175027
    python -m lawrag.vbpl.crawler --limit 20     # thử một lát cắt nhỏ trước
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

from lawrag.config import get_settings
from lawrag.storage.raw import RawStore
from lawrag.vbpl.client import (
    DocumentNotFoundError,
    GatewayClient,
    GatewayError,
    content_html,
    count_prov_articles,
)
from lawrag.vbpl.fingerprint import content_hash, history_hash, history_rows, meta_hash
from lawrag.vbpl.vocab import UnknownCodeError, eff_status

JsonDict = dict[str, Any]


def manifest_row(
    doc_id: str, doc: JsonDict, snapshot_date: str, history: JsonDict | None = None
) -> JsonDict:
    html = content_html(doc)
    status = doc.get("effStatus") or {}
    code = status.get("code") if isinstance(status, dict) else None
    try:
        effect = eff_status(code).effect if code else None
    except UnknownCodeError:
        effect = "UNKNOWN_CODE"
    doc_type = doc.get("docType") or {}
    return {
        "id": doc_id,
        "docNum": doc.get("docNum"),
        "title": doc.get("title"),
        "docType": doc_type.get("name") if isinstance(doc_type, dict) else doc_type,
        "agencyName": doc.get("agencyName"),
        "issueDate": doc.get("issueDate"),
        "effFrom": doc.get("effFrom"),
        "effTo": doc.get("effTo"),
        "effStatusCode": code,
        "effStatusEffect": effect,
        "isConsolidatedDocument": doc.get("isConsolidatedDocument"),
        "hasContent": doc.get("hasContent"),
        # Bốn trường metadata thêm, không tốn request (related-work-data.md mục 4)
        "documentFields": [
            f.get("name") for f in doc.get("documentFields") or [] if isinstance(f, dict)
        ],
        "documentMajors": [
            m.get("name") for m in doc.get("documentMajors") or [] if isinstance(m, dict)
        ],
        "publicDate": doc.get("publicDate"),
        "applicationNote": doc.get("applicationNote"),
        "content_chars": len(html),
        "prov_article_count": count_prov_articles(html),
        "references_len": len(doc.get("references") or []),
        # Ba vân tay để make delta phân biệt đổi thật với đổi vặt, xem vbpl/fingerprint.py.
        "content_hash": content_hash(doc),
        "meta_hash": meta_hash(doc),
        "history_hash": history_hash(history),
        "history_rows": len(history_rows(history)),
        "snapshot_date": snapshot_date,
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def crawl(
    client: GatewayClient,
    store: RawStore,
    doc_ids: list[str],
    *,
    snapshot_date: str,
    limit: int = 0,
    refresh: bool = False,
    retry_failures: bool = False,
    log=print,
) -> dict[str, int]:
    store.ensure()
    known_bad = set() if retry_failures else store.failed_ids()
    stats = {"fetched": 0, "skipped": 0, "gone": 0, "failed": 0, "empty_body": 0}

    for doc_id in doc_ids:
        if limit and stats["fetched"] >= limit:
            break
        doc_path = store.docs / f"{doc_id}.json"
        if doc_id in known_bad or (doc_path.exists() and not refresh):
            stats["skipped"] += 1
            continue
        try:
            doc = client.get_document(doc_id)
            history = client.get_history(doc_id)
        except DocumentNotFoundError as exc:
            store.record_failure(doc_id, "doc", str(exc))
            stats["gone"] += 1
            log(f"  [{doc_id}] gone upstream (4xx)")
            continue
        except GatewayError as exc:
            stats["failed"] += 1
            log(f"  [{doc_id}] failed: {exc}")
            continue

        store.write_json(doc_path, doc)
        store.write_json(store.history / f"{doc_id}.json", history)
        row = manifest_row(doc_id, doc, snapshot_date, history)
        store.append_jsonl(store.manifest, row)
        stats["fetched"] += 1
        if row["content_chars"] == 0:
            stats["empty_body"] += 1
        if stats["fetched"] % 50 == 0:
            log(f"  {stats['fetched']} fetched | gone {stats['gone']} | failed {stats['failed']}")

    log(
        f"fetched {stats['fetched']}, skipped {stats['skipped']}, gone {stats['gone']}, "
        f"failed {stats['failed']}, empty body {stats['empty_body']}"
    )
    return stats


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--raw-dir", type=Path, default=settings.raw_dir)
    parser.add_argument("--ids", nargs="*", help="chỉ định id; mặc định đọc discovered.jsonl")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--refresh", action="store_true", help="tải lại dù file đã tồn tại")
    parser.add_argument("--retry-failures", action="store_true")
    args = parser.parse_args(argv)

    store = RawStore(args.raw_dir)
    if args.ids:
        doc_ids = [str(i) for i in args.ids]
    else:
        doc_ids = [str(r["id"]) for r in store.read_jsonl(store.discovered)]
        if not doc_ids:
            raise SystemExit(
                f"{store.discovered} is empty; run python -m lawrag.vbpl.discover first"
            )
    crawl(
        GatewayClient(),
        store,
        doc_ids,
        snapshot_date=settings.snapshot_date,
        limit=args.limit,
        refresh=args.refresh,
        retry_failures=args.retry_failures,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
