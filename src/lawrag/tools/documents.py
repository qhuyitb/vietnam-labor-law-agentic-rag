"""Phần dùng chung của bốn tool tra cứu trên PostgreSQL: phân giải `ref` và dựng `Passage`.

`ref` là thứ người dùng hoặc Agent đưa vào, có thể là id gateway ("139264"), số hiệu đầy đủ
("45/2019/QH14"), số hiệu thiếu ký hiệu ("45/2019"), hay một đoạn tên ("Bộ luật Lao động").
Phân giải theo thứ tự chắc chắn giảm dần; tên thì so sau khi bỏ dấu và chữ hoa, và trả về danh
sách ứng viên khi nhiều văn bản cùng khớp thay vì tự chọn một.

Kho chỉ vài trăm văn bản nên khớp tên làm trong Python, không cần chỉ mục full-text; và cũng vì
SQLite (dùng trong test) không hạ chữ hoa có dấu được.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from lawrag.processing.definitions import normalize_term
from lawrag.retrieval.keyword import ARTICLE_RE, CLAUSE_RE, DOC_NUM_RE
from lawrag.storage.models import Article, Clause, Document
from lawrag.tools.base import Passage

MAX_CANDIDATES = 5


class DocumentInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    doc_num: str | None = None
    title: str
    doc_type: str | None = None
    agency_name: str | None = None
    issue_date: date | None = None
    eff_from: date | None = None
    eff_to: date | None = None
    eff_status_code: str | None = None
    eff_status_name: str | None = None
    eff_effect: str | None = None
    validity_conflict: bool = False
    validity_conflict_note: str | None = None
    source_url: str | None = None

    @classmethod
    def from_row(cls, row: Document) -> DocumentInfo:
        return cls(
            doc_id=row.doc_id,
            doc_num=row.doc_num,
            title=row.title,
            doc_type=row.doc_type,
            agency_name=row.agency_name,
            issue_date=row.issue_date,
            eff_from=row.eff_from,
            eff_to=row.eff_to,
            eff_status_code=row.eff_status_code,
            eff_status_name=row.eff_status_name,
            eff_effect=row.eff_effect,
            validity_conflict=row.validity_conflict,
            validity_conflict_note=row.validity_conflict_note,
            source_url=row.source_url,
        )


def resolve_document(session: Session, ref: str) -> tuple[Document | None, list[Document]]:
    """Trả (văn bản, ứng viên). Văn bản None và ứng viên rỗng nghĩa là không thấy trong kho."""
    ref = (ref or "").strip()
    if not ref:
        return None, []
    if ref.isdigit():
        return session.get(Document, ref), []

    match = DOC_NUM_RE.search(ref.upper())
    if match:
        row = session.scalar(select(Document).where(func.upper(Document.doc_num) == match.group(1)))
        return row, []

    # Số hiệu thiếu ký hiệu: "145/2020" khớp mọi doc_num bắt đầu bằng "145/2020/"
    parts = ref.split("/")
    if len(parts) == 2 and all(p.strip().isdigit() for p in parts):
        rows = list(session.scalars(select(Document).where(Document.doc_num.like(f"{ref}/%"))))
        return (rows[0], []) if len(rows) == 1 else (None, rows[:MAX_CANDIDATES])

    # Tên có thể kèm "Khoản 1 Điều 3 ..." do người dùng gõ liền; phần đó không thuộc tên văn bản
    name = CLAUSE_RE.sub("", ARTICLE_RE.sub("", ref)).strip(" ,.;")
    needle = normalize_term(name)
    if not needle:
        return None, []
    rows = [
        row
        for row in session.scalars(select(Document))
        if needle in normalize_term(row.title or "")
        or (row.doc_num and needle in normalize_term(row.doc_num))
    ]
    if len(rows) == 1:
        return rows[0], []
    # Nhiều ứng viên: ưu tiên văn bản còn hiệu lực lên đầu, để Agent hỏi lại hoặc chọn
    rows.sort(key=lambda r: (r.eff_effect not in ("in_force", "expired_partial"), r.title or ""))
    return None, rows[:MAX_CANDIDATES]


def citation_for(doc: Document, article_number: str | None, clause_number: str | None) -> str:
    """Cùng định dạng với `Chunk.citation` để trích dẫn từ tool và từ truy xuất giống nhau."""
    parts: list[str] = []
    if clause_number:
        parts.append(f"Khoản {clause_number}")
    if article_number:
        parts.append(f"Điều {article_number}")
    parts.append(f"{doc.title} {doc.doc_num}" if doc.doc_num else doc.title)
    return " ".join(parts)


def passage_from_article(doc: Document, article: Article) -> Passage:
    return Passage(
        chunk_id=article.article_id,
        doc_id=doc.doc_id,
        doc_num=doc.doc_num,
        doc_title=doc.title,
        doc_type=doc.doc_type,
        article_number=article.number,
        article_title=article.title,
        level="article",
        citation=citation_for(doc, article.number, None),
        text=article.text,
        eff_effect=doc.eff_effect,
        article_eff_effect=article.eff_effect,
        repealed_by_doc_id=article.repealed_by_doc_id,
        validity_conflict=doc.validity_conflict,
        eff_from=doc.eff_from,
        eff_to=doc.eff_to,
        source_url=doc.source_url,
    )


def passage_from_clause(doc: Document, article: Article, clause: Clause) -> Passage:
    return Passage(
        chunk_id=clause.clause_id,
        doc_id=doc.doc_id,
        doc_num=doc.doc_num,
        doc_title=doc.title,
        doc_type=doc.doc_type,
        article_number=article.number,
        article_title=article.title,
        clause_number=clause.number,
        level="clause",
        citation=citation_for(doc, article.number, clause.number),
        text=clause.text,
        eff_effect=doc.eff_effect,
        article_eff_effect=clause.eff_effect or article.eff_effect,
        repealed_by_doc_id=article.repealed_by_doc_id,
        validity_conflict=doc.validity_conflict,
        eff_from=doc.eff_from,
        eff_to=doc.eff_to,
        source_url=doc.source_url,
    )


def find_article(session: Session, doc_id: str, number: str) -> Article | None:
    return session.scalar(
        select(Article).where(Article.doc_id == doc_id, Article.number == str(number).strip())
    )
