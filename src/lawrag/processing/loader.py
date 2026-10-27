"""Nạp kho tri thức vào PostgreSQL: data/raw -> 8 bảng documents, articles, clauses, doc_relations,
external_documents, article_status, definitions, snapshots.

Qdrant giữ chunk để tìm kiếm; PostgreSQL giữ phần tra cứu có cấu trúc mà tool cần hỏi đích danh
(văn bản số hiệu X còn hiệu lực không, Điều N thuộc Chương nào, thuật ngữ Y định nghĩa ở đâu).

Mọi dòng được dựng lại từ `data/raw` bằng đúng các hàm `make process` và `make knowledge` đang
dùng (parser, `build_validity`, `build_relations`, `extract_definitions`), nên ba nơi Qdrant,
`data/processed` và PostgreSQL không thể lệch nhau vì một logic viết hai lần.

Hai quy ước giữ khớp với Qdrant:
    articles.article_id  = `{doc_id}:{số Điều}`, trùng `chunk_id` cấp Điều và `parent_id` của chunk
                           cấp Khoản, nên từ kết quả truy xuất join thẳng sang bảng được
    clauses.clause_id    = `{article_id}:{số Khoản}`, trùng `chunk_id` cấp Khoản
Số lặp (luật sửa đổi trích lại nhiều Điều, mỗi Điều có khoản 1, 2) được thêm hậu tố `@<thứ tự>`
bằng đúng hàm `unique_key` của chunker, nên không dòng nào bị bỏ và khóa vẫn trùng `chunk_id`.

Chỉ nạp văn bản trong phạm vi kho, cùng bộ lọc `processing/scope.py` với `make process`, để
PostgreSQL và Qdrant chứa cùng một tập văn bản. `doc_relations` thì giữ cả đồ thị, và
`external_documents` giữ tên của văn bản ở đầu cạnh mà kho không nạp.

Mỗi lần chạy thay toàn bộ bảy bảng nội dung trong một transaction (xóa rồi chèn lại): kho tri
thức dựng lại được từ `data/raw` nên không cần upsert, và không sót dòng của văn bản đã bị loại.
Với `--doc-ids` thì chỉ thay các dòng của những văn bản đó, phần còn lại của kho giữ nguyên;
`doc_relations` và `external_documents` không thuộc riêng văn bản nào nên chỉ nạp lại khi chạy cả kho. Bảng `snapshots`
thì chỉ thêm hoặc cập nhật, vì đó là lịch sử các lần thu thập. Ba bảng vận hành (sessions,
query_logs, escalations) không bao giờ bị đụng tới.

Cách chạy:
    make load-db
    python -m lawrag.processing.loader [--dsn sqlite:///tmp.sqlite] [--raw-dir data/raw]
    python -m lawrag.processing.loader --doc-ids 139264 175027
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, String, delete, func, insert, inspect, select
from sqlalchemy.orm import Session

from lawrag.config import get_settings
from lawrag.processing.chunker import (
    VBPL_URL,
    article_validity,
    build_metadata,
    context_string,
    unique_key,
    validity_index,
)
from lawrag.processing.definitions import extract_definitions
from lawrag.processing.generated_metadata import matching_metadata, read_generated_metadata
from lawrag.processing.parser import parse_document
from lawrag.processing.pipeline import (
    corpus_docs,
    corpus_eff_froms,
    corpus_effects,
    corpus_issue_dates,
    corpus_text_relations,
)
from lawrag.processing.relations import (
    Relation,
    build_relations,
    diagram_names,
    external_documents,
)
from lawrag.processing.scope import ScopeDecision, scope_for_store
from lawrag.processing.validity import build_validity
from lawrag.storage.db import make_engine
from lawrag.storage.models import (
    Article,
    ArticleStatus,
    Base,
    Clause,
    Definition,
    DocRelation,
    Document,
    ExternalDocument,
    Snapshot,
)
from lawrag.storage.raw import JsonDict, RawStore
from lawrag.vbpl.vocab import UnknownCodeError, eff_status

# Thứ tự xóa: bảng con trước bảng cha (clauses -> articles -> documents) để không vướng khóa ngoại.
CONTENT_TABLES = (
    Definition,
    ArticleStatus,
    ExternalDocument,
    DocRelation,
    Clause,
    Article,
    Document,
)
# Bảng của cả đồ thị, không thuộc riêng văn bản nào: nạp một phần (--doc-ids) thì giữ nguyên
GRAPH_TABLES = (DocRelation, ExternalDocument)


@dataclass
class KnowledgeRows:
    """Các dòng sẽ chèn, theo bảng. Tách khỏi bước ghi để test được mà không cần cơ sở dữ liệu."""

    # None = cả kho; một tập id = chỉ thay dòng của những văn bản này (--doc-ids)
    doc_ids: set[str] | None = None
    snapshots: set[date] = field(default_factory=set)
    documents: list[JsonDict] = field(default_factory=list)
    articles: list[JsonDict] = field(default_factory=list)
    clauses: list[JsonDict] = field(default_factory=list)
    relations: list[JsonDict] = field(default_factory=list)
    external_documents: list[JsonDict] = field(default_factory=list)
    statuses: list[JsonDict] = field(default_factory=list)
    definitions: list[JsonDict] = field(default_factory=list)

    def by_table(self) -> list[tuple[type[Base], list[JsonDict]]]:
        """Thứ tự chèn: bảng cha trước bảng con."""
        return [
            (Document, self.documents),
            (Article, self.articles),
            (Clause, self.clauses),
            (DocRelation, self.relations),
            (ExternalDocument, self.external_documents),
            (ArticleStatus, self.statuses),
            (Definition, self.definitions),
        ]


def _as_date(value: Any) -> date | None:
    if not value:
        return None
    if isinstance(value, date):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "")).date()
    except ValueError:
        return None


def _name(value: Any) -> str | None:
    """Trường của gateway khi là chuỗi, khi là object {name: ...}; lấy phần tên."""
    if isinstance(value, dict):
        return value.get("name")
    return value or None


def article_id_of(doc_id: str, article_number: str | None) -> str | None:
    """article_id của một Điều khi chỉ biết số Điều (dòng hiệu lực, dòng thuật ngữ)."""
    return f"{doc_id}:{article_number}" if article_number else None


def document_row(
    doc: JsonDict,
    *,
    origin: JsonDict | None,
    conflicts: list[str],
    snapshot_date: date | None,
    domain: str,
    superseded_by_doc_id: str | None = None,
    hints: list[str] | None = None,
    eff_to_inferred: date | None = None,
    eff_to_inferred_by: str | None = None,
    replaced_directly_by_doc_id: str | None = None,
) -> JsonDict:
    """Một dòng bảng documents từ payload /doc/{id} và dòng discovered.jsonl của nó."""
    meta = build_metadata(doc)
    code = meta.eff_status_code
    try:
        status_name = eff_status(code).label_vi if code else None
    except UnknownCodeError:
        status_name = None
    content = doc.get("documentContent") or {}
    html = (content.get("content") or "") if isinstance(content, dict) else ""
    origin = origin or {}
    via = origin.get("via_code")
    return {
        "doc_id": meta.doc_id,
        "doc_num": meta.doc_num,
        "title": meta.doc_title,
        "doc_type": meta.doc_type,
        "doc_group": _name(doc.get("docGroup")),
        "agency_name": meta.agency_name,
        "issue_date": meta.issue_date,
        "eff_from": meta.eff_from,
        "eff_to": meta.eff_to,
        "eff_to_inferred": eff_to_inferred,
        "eff_to_inferred_by": eff_to_inferred_by,
        "replaced_directly_by_doc_id": replaced_directly_by_doc_id,
        "eff_status_code": code,
        "eff_status_name": status_name,
        "eff_effect": meta.eff_effect,
        "is_consolidated": bool(doc.get("isConsolidatedDocument")),
        "content_chars": len(html),
        "source_url": VBPL_URL.format(doc_id=meta.doc_id),
        "domain": domain,
        "origin": origin.get("origin"),
        "origin_via_code": int(via) if via is not None else None,
        "origin_from_doc_id": origin.get("from_id"),
        "validity_conflict": bool(conflicts),
        "validity_conflict_note": "; ".join(conflicts) or None,
        "superseded_by_doc_id": superseded_by_doc_id,
        "validity_hint": "; ".join(hints or []) or None,
        "snapshot_date": snapshot_date,
    }


def build_rows(
    store: RawStore,
    *,
    snapshot_date: date | None,
    today: date | None = None,
    domain: str = "labor",
    doc_ids: set[str] | None = None,
    scope: Mapping[str, ScopeDecision] | None = None,
    generated_metadata_path: Path | None = None,
) -> KnowledgeRows:
    """Dựng mọi dòng cần nạp từ data/raw. Hàm thuần: chỉ đọc file, không chạm cơ sở dữ liệu.

    `scope` là kết quả `scope_for_store`; văn bản bị loại thì không dựng dòng. None là không lọc.

    `doc_ids` giới hạn văn bản được dựng. Quan hệ vẫn đọc từ toàn bộ `edges.jsonl` vì hiệu lực
    cấp Điều của một văn bản phụ thuộc cạnh từ văn bản khác, nhưng chỉ đem nạp khi chạy cả kho.
    `generated_metadata_path` chỉ rõ cache cần ghép; None thì không đọc cache nào, thuận tiện cho test.
    """
    rows = KnowledgeRows(doc_ids=doc_ids)
    relations: list[Relation] = build_relations(store.read_jsonl(store.edges))
    if doc_ids is None:
        rows.relations = [r.as_row() for r in relations]

    origins = {str(r.get("id")): r for r in store.read_jsonl(store.discovered)}
    generated = read_generated_metadata(generated_metadata_path) if generated_metadata_path else {}
    # Ngày snapshot của từng văn bản lấy từ manifest (ngày crawl thật); thiếu thì dùng config.
    manifest_dates = {
        str(r.get("id")): _as_date(r.get("snapshot_date")) for r in store.read_jsonl(store.manifest)
    }

    paths = sorted(store.docs.glob("*.json"))
    if scope is not None:
        paths = [p for p in paths if p.stem not in scope or scope[p.stem].keep]
    # Cùng cách suy văn bản bị thay thế với `make process`, để PostgreSQL và Qdrant không lệch nhau.
    # Tính trên cả kho trước khi lọc `doc_ids`: nạp riêng văn bản X vẫn phải thấy văn bản thay thế X
    effects = corpus_effects(store, paths)
    issue_dates = corpus_issue_dates(store, paths)
    eff_froms = corpus_eff_froms(store, paths)
    text_relations = corpus_text_relations(store, paths, issue_dates)
    if doc_ids is None:
        names = diagram_names(
            store.read_json(p) or {} for p in sorted(store.diagrams.glob("*.json"))
        )
        rows.external_documents = external_documents(relations, names, {p.stem for p in paths})
    docs_info = corpus_docs(
        store,
        paths,
        relations,
        text_relations,
        effects=effects,
        issue_dates=issue_dates,
        today=today,
    )
    if doc_ids is not None:
        paths = [p for p in paths if p.stem in doc_ids]
    for path in paths:
        doc = store.read_json(path) or {}
        doc_id = str(doc.get("id") or path.stem)
        doc = {**doc, "id": doc_id}
        history = store.read_json(store.history / f"{doc_id}.json") or {}
        report = build_validity(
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
        index = validity_index(report)
        doc_snapshot = manifest_dates.get(doc_id) or snapshot_date

        rows.documents.append(
            document_row(
                doc,
                origin=origins.get(doc_id),
                conflicts=report.conflicts,
                snapshot_date=doc_snapshot,
                domain=domain,
                superseded_by_doc_id=report.superseded_by_doc_id,
                hints=report.hints,
                eff_to_inferred=report.eff_to_inferred,
                eff_to_inferred_by=report.eff_to_inferred_by,
                replaced_directly_by_doc_id=report.replaced_directly_by,
            )
        )
        if doc_snapshot is not None:
            rows.snapshots.add(doc_snapshot)

        parsed = parse_document(doc)
        doc_title = doc.get("title") or ""
        used_articles: set[str] = set()
        for article in parsed.articles:
            key = unique_key(article.number, article.order_index, used_articles)
            article_id = f"{doc_id}:{key}"
            generated_fields = (
                matching_metadata(generated, article_id, article.text)
                if article.unit == "article" and not article.title.strip()
                else None
            ) or {}
            status = article_validity(index, article.number)
            rows.articles.append(
                {
                    "article_id": article_id,
                    "doc_id": doc_id,
                    "number": article.number,
                    "title": article.title or None,
                    "text": article.text,
                    "order_index": article.order_index,
                    "part_title": article.part_title,
                    "chapter_title": article.chapter_title,
                    "section_title": article.section_title,
                    "context_string": context_string(doc_title, article),
                    "eff_effect": status.effect if status else None,
                    "repealed_by_doc_id": status.source_doc_id if status else None,
                    "from_fallback_parser": article.from_fallback_parser,
                    **generated_fields,
                }
            )
            used_clauses: set[str] = set()
            for clause in article.clauses:
                clause_key = unique_key(clause.number, clause.order_index, used_clauses)
                clause_id = f"{article_id}:{clause_key}"
                clause_status = article_validity(index, article.number, clause.number)
                rows.clauses.append(
                    {
                        "clause_id": clause_id,
                        "article_id": article_id,
                        "doc_id": doc_id,
                        "number": clause.number,
                        "text": clause.text,
                        "order_index": clause.order_index,
                        "eff_effect": clause_status.effect if clause_status else None,
                    }
                )

        for status in report.statuses:
            rows.statuses.append(
                {
                    "doc_id": status.doc_id,
                    "article_id": article_id_of(status.doc_id, status.article_number),
                    "provision_text": status.provision_text,
                    "status_code": status.status_code,
                    "effect": status.effect,
                    "event_date": status.event_date,
                    "source_doc_id": status.source_doc_id,
                    "source": status.source,
                    "is_legal_date": status.is_legal_date,
                }
            )

        # extract_definitions đã khử trùng theo term_normalized, khớp ràng buộc unique của bảng
        for definition in extract_definitions(parsed):
            rows.definitions.append(
                {
                    "term": definition.term,
                    "term_normalized": definition.term_normalized,
                    "definition": definition.definition,
                    "doc_id": doc_id,
                    "article_id": article_id_of(doc_id, definition.article_number),
                    "clause_number": definition.clause_number,
                }
            )

    return rows


def check_lengths(table: type[Base], rows: list[JsonDict]) -> None:
    """Báo lỗi rõ ràng khi giá trị dài hơn cột VARCHAR.

    PostgreSQL từ chối cả lô với một thông báo khó lần; SQLite thì im lặng nhận, nên test không
    bắt được. Kiểm trước ở đây để cả hai nơi cùng dừng, chỉ đúng dòng và cột. Không tự cắt
    ngắn: cắt số hiệu hay thuật ngữ là đổi nghĩa dữ liệu.
    """
    limits = {
        c.name: c.type.length
        for c in table.__table__.columns
        if isinstance(c.type, String) and c.type.length
    }
    for row in rows:
        for column, limit in limits.items():
            value = row.get(column)
            if isinstance(value, str) and len(value) > limit:
                raise ValueError(
                    f"{table.__tablename__}.{column} dài {len(value)} > {limit} ký tự: "
                    f"{value[:80]!r} (dòng {row.get('doc_id') or row})"
                )


def load(session: Session, rows: KnowledgeRows) -> None:
    """Thay nội dung kho tri thức bằng `rows`, cập nhật `snapshots`. Gọi trong transaction.

    Cả kho (`rows.doc_ids` là None): xóa sạch sáu bảng rồi chèn lại. Một phần: chỉ xóa dòng có
    `doc_id` thuộc phạm vi, kể cả id không còn trong data/raw (văn bản đã bị loại), và để nguyên
    `doc_relations`, `external_documents`.
    """
    for table, table_rows in rows.by_table():
        check_lengths(table, table_rows)

    # Snapshot phải có trước vì documents.snapshot_date là khóa ngoại
    for snapshot_date in rows.snapshots:
        if session.get(Snapshot, snapshot_date) is None:
            session.add(Snapshot(snapshot_date=snapshot_date))
    session.flush()

    for table in CONTENT_TABLES:
        if rows.doc_ids is None:
            session.execute(delete(table))
        elif table not in GRAPH_TABLES:
            session.execute(delete(table).where(table.doc_id.in_(rows.doc_ids)))
    for table, table_rows in rows.by_table():
        if table_rows:
            session.execute(insert(table), table_rows)

    # Đếm lại từ bảng chứ không từ lượt nạp này, để nạp một phần không làm sai số của cả kho
    for snapshot in session.scalars(select(Snapshot)):
        snapshot.document_count = (
            session.scalar(
                select(func.count())
                .select_from(Document)
                .where(Document.snapshot_date == snapshot.snapshot_date)
            )
            or 0
        )


def ensure_schema(engine: Engine) -> None:
    """Loader không tự tạo bảng, vì schema do Alembic quản; thiếu bảng thì bảo chạy migrate."""
    names = set(inspect(engine).get_table_names())
    missing = [t.__tablename__ for t in (Snapshot, *CONTENT_TABLES) if t.__tablename__ not in names]
    if missing:
        raise SystemExit(f"thiếu bảng {missing}; chạy `make migrate` trước")


def load_corpus(
    engine: Engine,
    store: RawStore,
    *,
    snapshot_date: str | date | None,
    today: date | None = None,
    domain: str = "labor",
    doc_ids: set[str] | None = None,
    scope: Mapping[str, ScopeDecision] | None = None,
    generated_metadata_path: Path | None = None,
) -> KnowledgeRows:
    """Dựng từ data/raw rồi nạp vào `engine` trong một transaction; trả về các dòng đã nạp.

    Điểm vào cho code gọi trực tiếp (test của tools dựng cơ sở dữ liệu mẫu bằng hàm này), còn
    `main()` chỉ bọc thêm phần đọc cờ và in kết quả.
    """
    ensure_schema(engine)
    rows = build_rows(
        store,
        snapshot_date=_as_date(snapshot_date),
        today=today,
        domain=domain,
        doc_ids=doc_ids,
        scope=scope,
        generated_metadata_path=generated_metadata_path,
    )
    with Session(engine) as session, session.begin():
        load(session, rows)
    return rows


def table_counts(session: Session) -> Counter[str]:
    """Số dòng từng bảng sau khi nạp, để in ra và đối chiếu."""
    counts: Counter[str] = Counter()
    for table in (Snapshot, *reversed(CONTENT_TABLES)):
        counts[table.__tablename__] = session.scalar(select(func.count()).select_from(table)) or 0
    return counts


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--raw-dir", type=Path, default=settings.raw_dir)
    parser.add_argument(
        "--dsn",
        default=settings.postgres_dsn,
        help="mặc định POSTGRES_DSN; sqlite:///tmp.sqlite để thử không cần PostgreSQL",
    )
    parser.add_argument(
        "--today",
        default=settings.snapshot_date,
        help="mốc thời gian để kiểm tra hiệu lực (mặc định là snapshot_date, giống make knowledge)",
    )
    parser.add_argument(
        "--doc-ids",
        nargs="+",
        help="chỉ thay dòng của các văn bản này; id không còn trong data/raw thì bị xóa khỏi bảng",
    )
    parser.add_argument("--max-depth", type=int, default=settings.scope_max_depth)
    parser.add_argument(
        "--all-docs", action="store_true", help="bỏ bộ lọc phạm vi, nạp mọi văn bản trong raw"
    )
    parser.add_argument(
        "--generated-metadata",
        type=Path,
        default=settings.data_dir / "processed" / "generated_article_metadata.jsonl",
        help="cache metadata Điều do máy sinh (mặc định trong data/processed)",
    )
    args = parser.parse_args(argv)

    store = RawStore(args.raw_dir)
    if not any(store.docs.glob("*.json")):
        raise SystemExit(f"không có file nào trong {store.docs}; chạy crawler trước")
    doc_ids = {str(i) for i in args.doc_ids} if args.doc_ids else None

    scope = None
    if not args.all_docs:
        scope = scope_for_store(
            store,
            sorted(store.docs.glob("*.json")),
            max_depth=args.max_depth,
            excluded_path=settings.excluded_ids_path,
            listed_path=settings.document_list_path,
        )

    engine = make_engine(args.dsn)
    rows = load_corpus(
        engine,
        store,
        snapshot_date=settings.snapshot_date,
        today=_as_date(args.today),
        domain=settings.domain,
        doc_ids=doc_ids,
        scope=scope,
        generated_metadata_path=args.generated_metadata,
    )
    with Session(engine) as session:
        counts = table_counts(session)

    for name in ("snapshots", *(t.__tablename__ for t in reversed(CONTENT_TABLES))):
        print(f"{name}: {counts[name]}")
    if doc_ids is not None:
        loaded = {d["doc_id"] for d in rows.documents}
        print(
            f"nạp một phần: {len(loaded)} văn bản, doc_relations và external_documents giữ nguyên"
        )
        for missing in sorted(doc_ids - loaded):
            print(f"  {missing}: không có trong {store.docs} hoặc ngoài phạm vi, đã xóa khỏi bảng")
    conflicts = sum(1 for d in rows.documents if d["validity_conflict"])
    print(f"văn bản có mâu thuẫn hiệu lực: {conflicts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
