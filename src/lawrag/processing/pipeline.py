"""Chạy bước xử lý offline: data/raw/docs/*.json → data/processed/chunks.jsonl.

Ba việc trong một lượt, vì cả ba đều chỉ đọc file trên đĩa và không gọi mạng:
làm sạch HTML → tách cấu trúc Điều/Khoản → chunking phân cấp kèm metadata.

Ngoài chunks.jsonl còn ghi hai file phục vụ kiểm tra chất lượng, đúng yêu cầu "kiểm tra tự động
số Điều liên tục, in báo cáo văn bản nào lỗi" của đề cương:
    data/processed/parser_report.jsonl   mỗi văn bản một dòng: số Điều, số Khoản, có dùng đường
                                         dự phòng không, danh sách cảnh báo
    data/processed/parser_issues.txt     chỉ những văn bản có cảnh báo, dạng dễ đọc để soi tay
và hai file để soát hiệu lực suy từ ngoài cạnh nguồn (deviation #50):
    data/processed/text_relations.jsonl  quan hệ "thay thế / bãi bỏ / hết hiệu lực" đọc từ câu chữ,
                                         kèm câu làm bằng chứng
    data/processed/validity_hints.jsonl  văn bản có cảnh báo hiệu lực B (văn bản cùng tên ban hành
                                         sau) hoặc C (hướng dẫn văn bản nay đã hết hiệu lực)

Văn bản ngoài phạm vi kho (văn bản địa phương, trôi sang lĩnh vực khác, xem processing/scope.py)
bị bỏ qua, quyết định cho từng văn bản ghi ở data/processed/scope.jsonl. `--all-docs` tắt bộ lọc.

Chạy lại luôn ghi đè toàn bộ đầu ra, vì đây là hàm thuần từ data/raw: đổi logic parse thì chạy
lại là xong, không phải crawl lại.

Cách chạy:
    python -m lawrag.processing.pipeline
    python -m lawrag.processing.pipeline --limit 20
    python -m lawrag.processing.pipeline --doc-ids 139264 175027
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from lawrag.config import get_settings
from lawrag.docnum import normalize_doc_num
from lawrag.processing.chunker import MAX_ARTICLE_CHARS, chunk_document
from lawrag.processing.generated_metadata import read_generated_metadata
from lawrag.processing.parser import parse_document
from lawrag.processing.relations import Relation, build_relations
from lawrag.processing.scope import scope_for_store
from lawrag.processing.text_relations import TextRelation, extract_text_relations
from lawrag.processing.validity import CorpusDoc, build_validity, superseded_by
from lawrag.processing.validity_overrides import override_corpus_effect
from lawrag.storage.raw import RawStore
from lawrag.vbpl.vocab import UnknownCodeError, eff_status


def corpus_effects(store: RawStore, paths: list[Path]) -> dict[str, str | None]:
    """eff_effect của mọi văn bản sẽ vào kho, để biết văn bản thay thế có trong kho và còn sống.

    Đọc từ manifest của crawler cho nhanh; văn bản nào manifest thiếu thì đọc thẳng file raw.
    """
    wanted = {p.stem for p in paths}
    effects: dict[str, str | None] = {}
    if store.manifest.exists():
        for row in store.read_jsonl(store.manifest):
            if str(row.get("id")) in wanted:
                effects[str(row["id"])] = row.get("effStatusEffect")
    for path in paths:
        if path.stem in effects:
            continue
        status = (store.read_json(path) or {}).get("effStatus") or {}
        code = status.get("code") if isinstance(status, dict) else None
        try:
            effects[path.stem] = eff_status(code).effect if code else None
        except UnknownCodeError:
            effects[path.stem] = None
    for doc_id, effect in list(effects.items()):
        effects[doc_id] = override_corpus_effect(doc_id, effect)
    return effects


def corpus_issue_dates(store: RawStore, paths: list[Path]) -> dict[str, date | None]:
    """Ngày ban hành (thiếu thì ngày có hiệu lực) của mọi văn bản sẽ vào kho, để `superseded_by`
    không tin cạnh "được thay thế" từ một văn bản ban hành trước. Đọc như `corpus_effects`."""
    wanted = {p.stem for p in paths}
    dates: dict[str, date | None] = {}

    def first_date(row: dict) -> date | None:
        for key in ("issueDate", "effFrom"):
            try:
                return datetime.fromisoformat(str(row[key]).replace("Z", "")).date()
            except (KeyError, TypeError, ValueError):
                continue
        return None

    if store.manifest.exists():
        for row in store.read_jsonl(store.manifest):
            if str(row.get("id")) in wanted:
                dates[str(row["id"])] = first_date(row)
    for path in paths:
        if path.stem not in dates:
            dates[path.stem] = first_date(store.read_json(path) or {})
    return dates


def corpus_eff_froms(store: RawStore, paths: list[Path]) -> dict[str, date | None]:
    """Ngày có hiệu lực của mọi văn bản sẽ vào kho, để suy ngày văn bản bị thay hết hiệu lực
    (`validity.inferred_eff_to`). Không lấy ngày ban hành thay khi thiếu: ngày ban hành sớm hơn ngày
    có hiệu lực, dùng nó sẽ cắt văn bản cũ sớm hơn thực tế. Đọc như `corpus_effects`."""
    wanted = {p.stem for p in paths}
    dates: dict[str, date | None] = {}

    def eff_from(row: dict) -> date | None:
        try:
            return datetime.fromisoformat(str(row["effFrom"]).replace("Z", "")).date()
        except (KeyError, TypeError, ValueError):
            return None

    if store.manifest.exists():
        for row in store.read_jsonl(store.manifest):
            if str(row.get("id")) in wanted:
                dates[str(row["id"])] = eff_from(row)
    for path in paths:
        if dates.get(path.stem) is None:
            dates[path.stem] = eff_from(store.read_json(path) or {})
    return dates


def corpus_text_relations(
    store: RawStore, paths: list[Path], issue_dates: dict[str, date | None] | None = None
) -> list[TextRelation]:
    """Quan hệ "thay thế / bãi bỏ / hết hiệu lực" đọc từ câu chữ của mọi văn bản sẽ vào kho.

    Số hiệu trong câu chỉ được đổi thành doc_id khi khớp đúng một văn bản trong kho (sau chuẩn hóa):
    văn bản ngoài kho không ảnh hưởng tìm kiếm, số hiệu trùng nhiều văn bản thì không đoán.
    `issue_dates` để bỏ số hiệu trùng với văn bản khác ngoài kho (năm ghi sau số hiệu lệch năm
    ban hành, `text_relations.same_document`).
    """
    index: dict[str, list[str]] = {}
    docs: dict[str, dict] = {}
    for path in paths:
        doc = store.read_json(path) or {}
        docs[path.stem] = doc
        if doc.get("docNum"):
            index.setdefault(normalize_doc_num(doc["docNum"]), []).append(path.stem)

    def resolve(num: str) -> str | None:
        found = index.get(normalize_doc_num(num), [])
        return found[0] if len(found) == 1 else None

    out: list[TextRelation] = []
    for doc_id, doc in docs.items():
        parsed = parse_document(doc)
        out.extend(
            extract_text_relations(
                doc_id,
                [(a.number, a.text) for a in parsed.articles],
                resolve,
                issue_dates=issue_dates,
            )
        )
    return out


def _iso_date(value: object) -> date | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "")).date()
    except (TypeError, ValueError):
        return None


def corpus_docs(
    store: RawStore,
    paths: list[Path],
    relations: list[Relation],
    text_relations: list[TextRelation],
    *,
    effects: dict[str, str | None],
    issue_dates: dict[str, date | None],
    today: date | None,
) -> dict[str, CorpusDoc]:
    """Thông tin cấp văn bản của cả kho cho cảnh báo B, C, kèm cờ đã bị thay thế (cạnh mã 12 hoặc
    câu chữ) để không lấy văn bản đã chết làm "văn bản mới hơn"."""
    rows = {}
    if store.manifest.exists():
        rows = {str(r.get("id")): r for r in store.read_jsonl(store.manifest)}
    out: dict[str, CorpusDoc] = {}
    for path in paths:
        row = rows.get(path.stem) or store.read_json(path) or {}
        doc = {"id": path.stem, **{k: row.get(k) for k in ("effTo", "issueDate", "effFrom")}}
        replaced = superseded_by(
            doc,
            relations,
            effects,
            today=today,
            issue_dates=issue_dates,
            text_relations=text_relations,
        )
        doc_type = row.get("docType")
        out[path.stem] = CorpusDoc(
            doc_id=path.stem,
            doc_num=row.get("docNum"),
            title=row.get("title") or "",
            doc_type=doc_type.get("name") if isinstance(doc_type, dict) else doc_type,
            agency=row.get("agencyName"),
            issue_date=issue_dates.get(path.stem),
            effect=effects.get(path.stem),
            superseded=replaced is not None,
            eff_from=_iso_date(row.get("effFrom")),
            eff_to=_iso_date(row.get("effTo")),
            replaced_by=replaced,
        )
    return out


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--raw-dir", type=Path, default=settings.raw_dir)
    parser.add_argument("--out-dir", type=Path, default=settings.data_dir / "processed")
    parser.add_argument("--doc-ids", nargs="*", help="chỉ xử lý các id này")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--max-article-chars", type=int, default=MAX_ARTICLE_CHARS)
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
    if args.limit:
        paths = paths[: args.limit]
    if not paths:
        raise SystemExit(f"không có file nào trong {store.docs}; chạy crawler trước")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    total_raw = len(paths)
    if not args.all_docs:
        scope = scope_for_store(
            store,
            paths,
            max_depth=args.max_depth,
            excluded_path=settings.excluded_ids_path,
            listed_path=settings.document_list_path,
        )
        RawStore.write_jsonl(args.out_dir / "scope.jsonl", [d.as_row() for d in scope.values()])
        paths = [p for p in paths if p.stem not in scope or scope[p.stem].keep]
        out_reasons = Counter(d.reason for d in scope.values() if not d.keep)

    # Hiệu lực cấp Điều cần lịch sử của chính văn bản và các cạnh quan hệ. Thiếu file nào thì
    # bỏ qua phần đó chứ không dừng: chunk vẫn dựng được, chỉ là không có hiệu lực cấp Điều.
    relations = build_relations(store.read_jsonl(store.edges))
    if not relations:
        print(f"chú ý: {store.edges} trống, chunk sẽ không có hiệu lực cấp Điều")
    # Văn bản bị thay thế chỉ suy được trong phạm vi kho đang chạy; chạy thử với --doc-ids/--limit
    # thì văn bản thay thế nằm ngoài tập đó sẽ không được tính.
    effects = corpus_effects(store, paths)
    issue_dates = corpus_issue_dates(store, paths)
    eff_froms = corpus_eff_froms(store, paths)
    try:
        today: date | None = datetime.fromisoformat(str(settings.snapshot_date)).date()
    except ValueError:
        today = None
    text_relations = corpus_text_relations(store, paths, issue_dates)
    RawStore.write_jsonl(
        args.out_dir / "text_relations.jsonl", [r.as_row() for r in text_relations]
    )
    docs_info = corpus_docs(
        store,
        paths,
        relations,
        text_relations,
        effects=effects,
        issue_dates=issue_dates,
        today=today,
    )
    hint_rows: list[dict] = []

    chunks_path = args.out_dir / "chunks.jsonl"
    report_path = args.out_dir / "parser_report.jsonl"
    issues_path = args.out_dir / "parser_issues.txt"
    generated_path = args.out_dir / "generated_article_metadata.jsonl"
    generated = read_generated_metadata(generated_path)
    generated_applied: set[str] = set()
    generated_stale: set[str] = set()

    total_chunks = fallback_docs = docs_with_warnings = appendix_chunks = 0
    docs_with_conflict = dated_chunks = superseded_docs = inferred_docs = 0
    reports: list[dict] = []
    issue_lines: list[str] = []

    with chunks_path.open("w", encoding="utf-8") as out:
        for path in paths:
            doc = store.read_json(path) or {}
            parsed = parse_document(doc)
            history = store.read_json(store.history / f"{path.stem}.json") or {}
            validity = build_validity(
                doc,
                history,
                relations,
                today=today,
                corpus_effects=effects,
                issue_dates=issue_dates,
                text_relations=text_relations,
                corpus_docs=docs_info,
                eff_froms=eff_froms,
            )
            if validity.hints:
                hint_rows.append(
                    {"doc_id": path.stem, "doc_num": doc.get("docNum"), "hints": validity.hints}
                )
            chunks = chunk_document(
                parsed,
                doc,
                snapshot_date=settings.snapshot_date,
                max_article_chars=args.max_article_chars,
                validity=validity,
                generated_metadata=generated,
            )
            eligible_article_ids = {
                chunk.parent_id or chunk.chunk_id
                for chunk in chunks
                if chunk.metadata.unit == "article" and not chunk.metadata.article_title
            }
            applied_in_document = {
                chunk.parent_id or chunk.chunk_id
                for chunk in chunks
                if chunk.metadata.generated_title
            }
            generated_applied.update(applied_in_document)
            generated_stale.update((eligible_article_ids & generated.keys()) - applied_in_document)
            for chunk in chunks:
                out.write(chunk.model_dump_json() + "\n")

            total_chunks += len(chunks)
            appendix_chunks += sum(1 for c in chunks if c.level == "appendix")
            fallback_docs += int(parsed.used_fallback)
            docs_with_conflict += int(validity.has_conflict)
            superseded_docs += int(validity.superseded_by_doc_id is not None)
            inferred_docs += int(validity.eff_to_inferred is not None)
            dated_chunks += sum(1 for c in chunks if c.metadata.article_eff_effect)
            reports.append(
                {
                    "doc_id": parsed.doc_id or path.stem,
                    "doc_num": doc.get("docNum"),
                    "articles": len(parsed.articles),
                    "clauses": sum(len(a.clauses) for a in parsed.articles),
                    "appendices": len(parsed.appendices),
                    "chunks": len(chunks),
                    "used_fallback": parsed.used_fallback,
                    "validity_conflict": validity.has_conflict,
                    "articles_with_own_status": sum(
                        1 for c in chunks if c.metadata.article_eff_effect
                    ),
                    "warnings": parsed.warnings,
                }
            )
            if parsed.warnings:
                docs_with_warnings += 1
                issue_lines.append(
                    f"{path.stem}\t{doc.get('docNum') or ''}\t"
                    f"{'fallback' if parsed.used_fallback else 'class'}\t"
                    + "; ".join(parsed.warnings)
                )

    RawStore.write_jsonl(report_path, reports)
    RawStore.write_jsonl(args.out_dir / "validity_hints.jsonl", hint_rows)
    issues_path.write_text("\n".join(issue_lines) + ("\n" if issue_lines else ""), encoding="utf-8")

    if args.all_docs:
        print(f"văn bản xử lý: {len(paths)} (không lọc phạm vi)")
    else:
        reasons = ", ".join(f"{k} {v}" for k, v in out_reasons.most_common())
        print(f"văn bản xử lý: {len(paths)}/{total_raw} (loại: {reasons or 'không'})")
    print(f"chunk sinh ra: {total_chunks} -> {chunks_path}, trong đó phụ lục: {appendix_chunks}")
    print(
        f"metadata Điều do máy sinh đã áp dụng: {len(generated_applied)}; "
        f"cache cũ/không khớp: {len(generated_stale)}"
    )
    print(f"dùng parser dự phòng (HTML cũ): {fallback_docs}")
    print(f"văn bản có cảnh báo: {docs_with_warnings} -> {issues_path}")
    print(f"văn bản có mâu thuẫn hiệu lực: {docs_with_conflict}")
    print(f"chunk có hiệu lực riêng ở cấp Điều/Khoản: {dated_chunks}")
    print(
        f"văn bản bị thay thế (cạnh mã 12 hoặc câu chữ của văn bản mới trong kho): "
        f"{superseded_docs}"
    )
    print(
        f"văn bản đã chết suy được ngày hết hiệu lực: {inferred_docs} "
        "(nguồn để trống, lấy từ văn bản thay trực tiếp)"
    )
    kinds = Counter(r.kind for r in text_relations)
    print(
        f"quan hệ đọc từ câu chữ: {len(text_relations)} "
        f"({', '.join(f'{k} {v}' for k, v in sorted(kinds.items()))}) -> text_relations.jsonl"
    )
    print(f"văn bản có cảnh báo hiệu lực (B, C): {len(hint_rows)} -> validity_hints.jsonl")
    return 0


if __name__ == "__main__":
    sys.exit(main())
