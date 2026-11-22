"""Dựng phần tri thức ngoài chunk: quan hệ văn bản, hiệu lực cấp Điều, bảng thuật ngữ.

Đây là bước offline thứ hai, chạy sau `pipeline.py`. Cùng đọc `data/raw`, nhưng thay vì sinh
chunk để embedding thì sinh ba bảng tra cứu mà Agent sẽ dùng:

| Đầu ra | Phục vụ |
|---|---|
| `relations.jsonl` | tool `get_related_documents`, và bước suy hiệu lực |
| `external_documents.jsonl` | tên, số hiệu của văn bản ở đầu cạnh mà kho không nạp (từ `/diagram`) |
| `article_status.jsonl` | node `filter_validity`, tool `get_document_status` |
| `definitions.jsonl` | tool `lookup_definition` |
| `validity_conflicts.txt` | danh sách chờ người duyệt, không phải lỗi hệ thống |

Hiệu lực cấp Điều và thuật ngữ chỉ lấy từ văn bản trong phạm vi kho (processing/scope.py), cùng
bộ lọc với `pipeline.py`; `relations.jsonl` thì giữ cả đồ thị vì suy hiệu lực cần mọi cạnh.

Về `validity_conflicts.txt`: nguồn là cơ quan nhà nước nên bước này **không tự sửa dữ liệu**, chỉ
đánh dấu và liệt kê. Đã gặp thật hai ca: Luật Bảo hiểm xã hội 41/2024 bị ghi hết hiệu lực toàn bộ
sau sáu tháng, và Bộ luật Lao động 2019 từng bị ghi hết hiệu lực rồi sửa lại. Ca thứ hai là lần nhập
sai đã được sửa, trạng thái hiện tại không mâu thuẫn, nên chỉ có dòng trong file (đuôi "chỉ để
duyệt") chứ không gắn cờ `validity_conflict` lên chunk.

Cách chạy:
    python -m lawrag.processing.knowledge
    python -m lawrag.processing.knowledge --doc-ids 139264 175027
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

from lawrag.config import get_settings
from lawrag.processing.definitions import extract_definitions
from lawrag.processing.parser import parse_document
from lawrag.processing.relations import build_relations, diagram_names, external_documents
from lawrag.processing.scope import scope_for_store
from lawrag.processing.validity import build_validity
from lawrag.storage.raw import RawStore


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--raw-dir", type=Path, default=settings.raw_dir)
    parser.add_argument("--out-dir", type=Path, default=settings.data_dir / "processed")
    parser.add_argument("--doc-ids", nargs="*", help="chỉ xử lý các id này")
    parser.add_argument(
        "--today",
        default=settings.snapshot_date,
        help="mốc thời gian để kiểm tra hiệu lực (mặc định là snapshot_date)",
    )
    parser.add_argument("--max-depth", type=int, default=settings.scope_max_depth)
    parser.add_argument(
        "--all-docs", action="store_true", help="bỏ bộ lọc phạm vi, xử lý mọi văn bản trong raw"
    )
    args = parser.parse_args(argv)

    store = RawStore(args.raw_dir)
    paths = sorted(store.docs.glob("*.json"))
    if args.doc_ids:
        wanted = {str(i) for i in args.doc_ids}
        paths = [p for p in paths if p.stem in wanted]
    if not paths:
        raise SystemExit(f"không có file nào trong {store.docs}; chạy crawler trước")
    if not args.all_docs:
        scope = scope_for_store(
            store,
            paths,
            max_depth=args.max_depth,
            excluded_path=settings.excluded_ids_path,
            listed_path=settings.document_list_path,
        )
        paths = [p for p in paths if p.stem not in scope or scope[p.stem].keep]

    try:
        today: date | None = datetime.fromisoformat(str(args.today)).date()
    except ValueError:
        today = None

    args.out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Quan hệ văn bản: dựng một lần cho cả kho, các bước sau tra trên đó
    relations = build_relations(store.read_jsonl(store.edges))
    RawStore.write_jsonl(args.out_dir / "relations.jsonl", [r.as_row() for r in relations])
    # Chỉ đúng khi chạy cả kho: với --doc-ids thì văn bản trong kho ngoài danh sách bị coi là ngoài kho
    externals = []
    if not args.doc_ids:
        names = diagram_names(
            store.read_json(p) or {} for p in sorted(store.diagrams.glob("*.json"))
        )
        externals = external_documents(relations, names, {p.stem for p in paths})
        RawStore.write_jsonl(args.out_dir / "external_documents.jsonl", externals)

    status_rows: list[dict] = []
    definition_rows: list[dict] = []
    conflict_lines: list[str] = []
    docs_with_conflict = docs_with_review_note = 0

    for path in paths:
        doc = store.read_json(path) or {}
        doc_id = str(doc.get("id") or path.stem)
        history = store.read_json(store.history / f"{doc_id}.json") or {}

        report = build_validity(doc, history, relations, today=today)
        status_rows.extend(row.as_row() for row in report.statuses)
        if report.has_conflict:
            docs_with_conflict += 1
            for conflict in report.conflicts:
                conflict_lines.append(
                    f"{doc_id}\t{report.doc_num or ''}\t{report.eff_status_code or ''}\t{conflict}"
                )
        docs_with_review_note += bool(report.review_notes)
        for note in report.review_notes:
            conflict_lines.append(
                f"{doc_id}\t{report.doc_num or ''}\t{report.eff_status_code or ''}\t{note}"
                " (chỉ để duyệt, không gắn cờ)"
            )

        definition_rows.extend(d.as_row() for d in extract_definitions(parse_document(doc)))

    RawStore.write_jsonl(args.out_dir / "article_status.jsonl", status_rows)
    RawStore.write_jsonl(args.out_dir / "definitions.jsonl", definition_rows)
    (args.out_dir / "validity_conflicts.txt").write_text(
        "\n".join(conflict_lines) + ("\n" if conflict_lines else ""), encoding="utf-8"
    )

    print(f"văn bản xử lý: {len(paths)}")
    print(f"quan hệ: {len(relations)} -> relations.jsonl")
    print(f"văn bản ngoài kho có tên: {len(externals)} -> external_documents.jsonl")
    print(f"sự kiện hiệu lực cấp Điều: {len(status_rows)} -> article_status.jsonl")
    print(f"thuật ngữ: {len(definition_rows)} -> definitions.jsonl")
    print(f"văn bản có mâu thuẫn hiệu lực: {docs_with_conflict} -> validity_conflicts.txt")
    print(f"văn bản có ghi chú để duyệt (không gắn cờ): {docs_with_review_note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
