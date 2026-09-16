"""Nạp kho tri thức vào PostgreSQL: snapshots, documents, articles, clauses, doc_relations,
article_status, definitions.

Đây là bước đánh chỉ mục thứ hai, song song với `indexer.py`: Qdrant giữ vector để tìm, PostgreSQL
giữ phần tra cứu có cấu trúc mà các tool `get_document`, `get_document_status`,
`get_related_documents`, `lookup_definition` cần đọc theo khóa chính xác (số hiệu, số Điều).

Nguồn đọc là `data/raw` (docs, history, edges, discovered) và kết quả của `make knowledge`
(`relations.jsonl`, `article_status.jsonl`, `definitions.jsonl`). Không tự suy lại quan hệ hay
thuật ngữ, để một bảng chỉ có một nơi sinh ra; riêng hiệu lực cấp Điều thì gọi lại
`build_validity` đúng như `pipeline.py`, vì cần cả cờ mâu thuẫn cho `documents`.

Bảy bảng này đều **dựng lại được**: chạy lại là xóa văn bản cũ rồi ghi mới theo `doc_id`, ba bảng
dẫn xuất (quan hệ, hiệu lực, thuật ngữ) xóa toàn bộ rồi nạp lại. Ba bảng vận hành (sessions,
query_logs, escalations) không bị đụng tới.

Id Điều và Khoản đặt giống hệt `chunker.py` (`{doc_id}:{số Điều}` và `{article_id}:{số Khoản}`)
để `chunk_id` trong Qdrant tra ngược được sang `articles` / `clauses`.

    make load-db
    .venv/bin/python -m lawrag.processing.loader [--dsn ...] [--doc-ids ...]
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, delete, inspect
from sqlalchemy.orm import Session as OrmSession

from lawrag.config import get_settings
from lawrag.processing.chunker import article_key, article_validity, build_metadata, validity_index
from lawrag.processing.chunker import context_string as build_context_string
from lawrag.processing.parser import parse_document
from lawrag.processing.relations import build_relations
from lawrag.processing.validity import build_validity
from lawrag.storage.models import (
    Article,
    ArticleStatus,
    Clause,
    Definition,
    DocRelation,
    Document,
    Snapshot,
)
from lawrag.storage.raw import RawStore
from lawrag.vbpl.vocab import UnknownCodeError, eff_status

JsonDict = dict[str, Any]

# Bảng phải có sẵn trước khi nạp; thiếu nghĩa là chưa chạy `make migrate`.
REQUIRED_TABLES = ("snapshots", "documents", "articles", "clauses")


def _as_date(value: Any) -> date | None:
    if not value:
        return None
    if isinstance(value, date):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "")).date()
    except ValueError:
        return None


def _article_id(doc_id: str, article_number: str | None) -> str | None:
    """Id Điều dùng cho các bảng dẫn xuất. Không có số Điều thì để None, không đoán."""
    return f"{doc_id}:{article_number}" if article_number else None


def document_rows(
    doc: JsonDict,
    history: JsonDict,
    relations: list,
    *,
    origin: JsonDict | None = None,
    snapshot_date: str | date | None = None,
    today: date | None = None,
) -> Document:
    """Dựng một `Document` kèm toàn bộ `Article` và `Clause` con từ raw JSON của văn bản."""
    parsed = parse_document(doc)
    meta = build_metadata(doc, snapshot_date)
    report = build_validity(doc, history, relations, today=today)
    index = validity_index(report)

    status = doc.get("effStatus") or {}
    code = status.get("code") if isinstance(status, dict) else None
    try:
        status_name = eff_status(code).label_vi if code else None
    except UnknownCodeError:
        status_name = None
    content = (doc.get("documentContent") or {}).get("content") or ""

    document = Document(
        doc_id=meta.doc_id,
        doc_num=meta.doc_num,
        title=meta.doc_title,
        doc_type=meta.doc_type,
        doc_group=doc.get("docGroup") if isinstance(doc.get("docGroup"), str) else None,
        agency_name=meta.agency_name,
        issue_date=meta.issue_date,
        eff_from=meta.eff_from,
        eff_to=meta.eff_to,
        eff_status_code=meta.eff_status_code,
        eff_status_name=status_name,
        eff_effect=meta.eff_effect,
        is_consolidated=bool(doc.get("isConsolidatedDocument")),
        content_chars=len(content),
        fields=meta.fields,
        majors=meta.majors,
        public_date=_as_date(doc.get("publicDate")),
        application_note=doc.get("applicationNote") or None,
        source_url=meta.source_url,
        domain=meta.domain,
        origin=(origin or {}).get("origin"),
        origin_via_code=(origin or {}).get("via_code"),
        origin_from_doc_id=(origin or {}).get("from_id"),
        validity_conflict=report.has_conflict,
        validity_conflict_note="; ".join(report.conflicts) or None,
        snapshot_date=_as_date(snapshot_date),
    )

    for article in parsed.articles:
        article_id = f"{parsed.doc_id}:{article_key(article)}"
        art_status = article_validity(index, article.number)
        row = Article(
            article_id=article_id,
            doc_id=parsed.doc_id,
            number=article.number,
            title=article.title or None,
            text=article.text,
            order_index=article.order_index,
            part_title=article.part_title,
            chapter_title=article.chapter_title,
            section_title=article.section_title,
            context_string=build_context_string(meta.doc_title, article),
            eff_effect=art_status.effect if art_status else None,
            repealed_by_doc_id=art_status.source_doc_id if art_status else None,
            from_fallback_parser=article.from_fallback_parser,
        )
        for clause in article.clauses:
            clause_key = clause.number or f"idx{clause.order_index}"
            clause_status = article_validity(index, article.number, clause.number)
            row.clauses.append(
                Clause(
                    clause_id=f"{article_id}:{clause_key}",
                    doc_id=parsed.doc_id,
                    number=clause.number,
                    text=clause.text,
                    order_index=clause.order_index,
                    eff_effect=clause_status.effect if clause_status else None,
                )
            )
        document.articles.append(row)
    return document


def relation_rows(rows: Iterable[JsonDict]) -> list[DocRelation]:
    return [
        DocRelation(
            source_doc_id=str(r["source_doc_id"]),
            target_doc_id=str(r["target_doc_id"]),
            reference_type=int(r["reference_type"]),
            label_vi=r["label_vi"],
            group=r["group"],
            seen_on_doc_id=r.get("seen_on_doc_id"),
        )
        for r in rows
    ]


def status_rows(rows: Iterable[JsonDict]) -> list[ArticleStatus]:
    return [
        ArticleStatus(
            doc_id=str(r["doc_id"]),
            article_id=_article_id(str(r["doc_id"]), r.get("article_number")),
            provision_text=r.get("provision_text"),
            status_code=r["status_code"],
            effect=r["effect"],
            event_date=_as_date(r.get("event_date")),
            source_doc_id=r.get("source_doc_id"),
            source=r.get("source") or "history",
            is_legal_date=bool(r.get("is_legal_date", True)),
        )
        for r in rows
    ]


def definition_rows(rows: Iterable[JsonDict]) -> list[Definition]:
    return [
        Definition(
            term=r["term"],
            term_normalized=r["term_normalized"],
            definition=r["definition"],
            doc_id=str(r["doc_id"]),
            article_id=_article_id(str(r["doc_id"]), r.get("article_number")),
            clause_number=r.get("clause_number"),
        )
        for r in rows
    ]


def load_corpus(
    engine: Engine,
    store: RawStore,
    processed_dir: Path,
    *,
    snapshot_date: str,
    doc_ids: set[str] | None = None,
    today: date | None = None,
) -> dict[str, int]:
    """Nạp toàn bộ kho vào cơ sở dữ liệu. Trả về số dòng mỗi bảng để in ra."""
    paths = sorted(store.docs.glob("*.json"))
    if doc_ids:
        paths = [p for p in paths if p.stem in doc_ids]
    if not paths:
        raise SystemExit(f"không có file nào trong {store.docs}; chạy crawler trước")

    relations = build_relations(store.read_jsonl(store.edges))
    origins = {str(r["id"]): r for r in store.read_jsonl(store.discovered)}
    snap_date = _as_date(snapshot_date)

    counts = {"documents": 0, "articles": 0, "clauses": 0}
    with OrmSession(engine) as session:
        if snap_date is not None:
            session.merge(Snapshot(snapshot_date=snap_date, document_count=len(paths)))
            session.flush()

        for path in paths:
            doc = store.read_json(path) or {}
            doc_id = str(doc.get("id") or path.stem)
            history = store.read_json(store.history / f"{doc_id}.json") or {}
            document = document_rows(
                doc,
                history,
                relations,
                origin=origins.get(doc_id),
                snapshot_date=snapshot_date,
                today=today,
            )
            # Xóa bản cũ (Điều, Khoản đi theo cascade) rồi ghi mới, để Điều đã biến mất khỏi
            # nguồn không còn sót lại trong bảng.
            existing = session.get(Document, doc_id)
            if existing is not None:
                session.delete(existing)
                session.flush()
            session.add(document)
            counts["documents"] += 1
            counts["articles"] += len(document.articles)
            counts["clauses"] += sum(len(a.clauses) for a in document.articles)

        # Ba bảng dẫn xuất: nạp lại toàn bộ khi nạp cả kho; khi chỉ nạp vài văn bản thì chỉ
        # thay phần thuộc các văn bản đó.
        scope = doc_ids or {p.stem for p in paths}
        full = doc_ids is None
        for model, rows, key in (
            (
                DocRelation,
                relation_rows(RawStore.read_jsonl(processed_dir / "relations.jsonl")),
                None,
            ),
            (
                ArticleStatus,
                status_rows(RawStore.read_jsonl(processed_dir / "article_status.jsonl")),
                "doc_id",
            ),
            (
                Definition,
                definition_rows(RawStore.read_jsonl(processed_dir / "definitions.jsonl")),
                "doc_id",
            ),
        ):
            if full:
                session.execute(delete(model))
                kept = rows
            elif key is None:
                # Quan hệ không thuộc riêng văn bản nào; chỉ nạp lại khi nạp cả kho.
                kept = []
            else:
                session.execute(delete(model).where(getattr(model, key).in_(scope)))
                kept = [r for r in rows if getattr(r, key) in scope]
            session.add_all(kept)
            counts[model.__tablename__] = len(kept)
        session.commit()
    return counts


def ensure_schema(engine: Engine) -> None:
    """Bảng phải có trước; loader không tự tạo, vì schema do Alembic quản."""
    names = set(inspect(engine).get_table_names())
    missing = [t for t in REQUIRED_TABLES if t not in names]
    if missing:
        raise SystemExit(f"thiếu bảng {missing} trong cơ sở dữ liệu; chạy `make migrate` trước")


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--raw-dir", type=Path, default=settings.raw_dir)
    parser.add_argument("--processed-dir", type=Path, default=settings.data_dir / "processed")
    parser.add_argument("--dsn", default=settings.postgres_dsn, help="mặc định POSTGRES_DSN")
    parser.add_argument("--doc-ids", nargs="*", help="chỉ nạp các id này")
    parser.add_argument(
        "--today",
        default=settings.snapshot_date,
        help="mốc thời gian để kiểm tra hiệu lực (mặc định là snapshot_date)",
    )
    args = parser.parse_args(argv)

    for name in ("relations.jsonl", "article_status.jsonl", "definitions.jsonl"):
        if not (args.processed_dir / name).exists():
            raise SystemExit(f"không thấy {args.processed_dir / name}; chạy `make knowledge` trước")

    engine = create_engine(args.dsn)
    ensure_schema(engine)
    counts = load_corpus(
        engine,
        RawStore(args.raw_dir),
        args.processed_dir,
        snapshot_date=settings.snapshot_date,
        doc_ids={str(i) for i in args.doc_ids} if args.doc_ids else None,
        today=_as_date(args.today),
    )
    for table, n in counts.items():
        print(f"{table}: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
