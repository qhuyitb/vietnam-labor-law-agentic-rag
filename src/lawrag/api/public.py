"""API công khai cho cổng thông tin: số liệu kho, tra cứu văn bản, đọc nội dung một Điều.

Không cần đăng nhập. Văn bản quản trị viên đã cho ngừng sử dụng (`disabled_documents`) bị ẩn như
không có trong kho, vì Agent cũng không trích dẫn chúng. Chỉ đọc, không có thông tin vận hành (chỉ
mục, cờ dữ liệu, hàng đợi): những thứ đó ở `/admin/corpus-status`.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from lawrag.api.admin_documents import RelationOut, _relations
from lawrag.api.deps import LIKE_ESCAPE, like_pattern, runtime_of
from lawrag.api.runtime import ServiceError, raise_mapped
from lawrag.storage.models import (
    Article,
    ArticleStatus,
    Clause,
    DisabledDocument,
    Document,
    ExternalDocument,
    Snapshot,
)

router = APIRouter(prefix="/public", tags=["public"])

MAX_PAGE_SIZE = 50


def _not_disabled():  # noqa: ANN202 - biểu thức SQL
    return Document.doc_id.not_in(select(DisabledDocument.doc_id))


def _visible(db: Session, doc_id: str) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None or db.get(DisabledDocument, doc_id) is not None:
        raise ServiceError(404, "không tìm thấy văn bản trong kho")
    return doc


class PublicStats(BaseModel):
    snapshot_date: date | None
    documents: int
    in_force_documents: int
    articles: int
    clauses: int
    last_loaded_at: datetime | None


@router.get("/stats", response_model=PublicStats)
def stats(request: Request) -> PublicStats:
    """Số liệu kho cho trang giới thiệu (không tính văn bản đang ngừng sử dụng)."""
    disabled = select(DisabledDocument.doc_id)

    def count(db: Session, model: Any, *where: Any) -> int:
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    try:
        with Session(runtime_of(request).engine) as db:
            return PublicStats(
                snapshot_date=db.scalar(select(func.max(Snapshot.snapshot_date))),
                documents=count(db, Document, Document.doc_id.not_in(disabled)),
                in_force_documents=count(
                    db,
                    Document,
                    Document.doc_id.not_in(disabled),
                    Document.eff_effect == "in_force",
                ),
                articles=count(db, Article, Article.doc_id.not_in(disabled)),
                clauses=count(db, Clause, Clause.doc_id.not_in(disabled)),
                last_loaded_at=db.scalar(select(func.max(Document.updated_at))),
            )
    except Exception as exc:
        raise_mapped(exc)


class PublicDocument(BaseModel):
    doc_id: str
    doc_num: str | None
    title: str
    doc_type: str | None
    issue_date: date | None
    eff_effect: str | None
    eff_status_name: str | None
    source_url: str | None


class PublicDocumentPage(BaseModel):
    items: list[PublicDocument]
    total: int
    page: int
    page_size: int


def _doc_out(doc: Document) -> PublicDocument:
    return PublicDocument(
        doc_id=doc.doc_id,
        doc_num=doc.doc_num,
        title=doc.title,
        doc_type=doc.doc_type,
        issue_date=doc.issue_date,
        eff_effect=doc.eff_effect,
        eff_status_name=doc.eff_status_name,
        source_url=doc.source_url,
    )


@router.get("/documents", response_model=PublicDocumentPage)
def list_documents(
    request: Request,
    q: str | None = Query(None, max_length=200, description="tìm trong số hiệu hoặc tên văn bản"),
    doc_type: str | None = Query(None, max_length=80),
    eff_effect: str | None = Query(None, max_length=40),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=MAX_PAGE_SIZE),
) -> PublicDocumentPage:
    """Tra cứu văn bản trong kho, ban hành mới nhất trước."""
    stmt = select(Document).where(_not_disabled())
    if q and q.strip():
        needle = like_pattern(q)
        stmt = stmt.where(
            or_(
                func.lower(Document.doc_num).like(needle, escape=LIKE_ESCAPE),
                func.lower(Document.title).like(needle, escape=LIKE_ESCAPE),
            )
        )
    if doc_type:
        stmt = stmt.where(Document.doc_type == doc_type)
    if eff_effect:
        stmt = stmt.where(Document.eff_effect == eff_effect)
    try:
        with Session(runtime_of(request).engine) as db:
            total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
            rows = db.scalars(
                stmt.order_by(Document.issue_date.desc().nulls_last(), Document.doc_id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
            items = [_doc_out(d) for d in rows]
    except Exception as exc:
        raise_mapped(exc)
    return PublicDocumentPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/document-types", response_model=list[str])
def document_types(request: Request) -> list[str]:
    """Các loại văn bản có trong kho (Bộ luật, Luật, Nghị định...), cho ô lọc."""
    try:
        with Session(runtime_of(request).engine) as db:
            rows = db.scalars(
                select(Document.doc_type)
                .where(_not_disabled(), Document.doc_type.is_not(None))
                .group_by(Document.doc_type)
                .order_by(func.count().desc())
            ).all()
            return [r for r in rows if r]
    except Exception as exc:
        raise_mapped(exc)


class ArticleSummary(BaseModel):
    article_id: str
    number: str | None
    title: str | None
    chapter_title: str | None
    eff_effect: str | None


class PublicDocumentDetail(PublicDocument):
    agency_name: str | None
    eff_from: date | None
    eff_to: date | None
    articles: list[ArticleSummary]
    relations: list[RelationOut]
    relation_total: int


@router.get("/documents/{doc_id}", response_model=PublicDocumentDetail)
def get_document(doc_id: str, request: Request) -> PublicDocumentDetail:
    """Một văn bản: thông tin, hiệu lực, mục lục các Điều, văn bản liên quan."""
    try:
        with Session(runtime_of(request).engine) as db:
            doc = _visible(db, doc_id)
            articles = db.scalars(
                select(Article).where(Article.doc_id == doc_id).order_by(Article.order_index)
            ).all()
            relations, relation_total = _relations(db, doc_id)
            return PublicDocumentDetail(
                **_doc_out(doc).model_dump(),
                agency_name=doc.agency_name,
                eff_from=doc.eff_from,
                eff_to=doc.eff_to,
                articles=[
                    ArticleSummary(
                        article_id=a.article_id,
                        number=a.number,
                        title=a.title,
                        chapter_title=a.chapter_title,
                        eff_effect=a.eff_effect,
                    )
                    for a in articles
                ],
                relations=relations,
                relation_total=relation_total,
            )
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)


class ArticleValidityEvent(BaseModel):
    """Một sự kiện hiệu lực của Điều (bảng `article_status`): Điều, hay một Khoản của nó, hết hiệu lực
    từ ngày nào, do văn bản nào. `eff_effect` của Điều chỉ có khi cả Điều bị tác động; Khoản hết hiệu
    lực thì Điều vẫn để trống, nên giao diện đọc danh sách này để ghi nhãn đúng phần bị tác động."""

    provision_text: str | None  # "Khoản 7, Điều 4", None khi nguồn không ghi
    effect: str
    event_date: date | None
    source_doc_id: str | None
    source_doc_num: str | None
    # Văn bản tác động có trong kho thì giao diện dẫn sang `/documents/{source_doc_id}`
    source_in_corpus: bool
    # history: nguồn vbpl ghi; amending_text, amending_edge: suy từ văn bản sửa đổi
    source: str


class PublicArticle(ArticleSummary):
    doc_id: str
    text: str
    validity_events: list[ArticleValidityEvent]


def _validity_events(db: Session, article_id: str) -> list[ArticleValidityEvent]:
    rows = db.scalars(
        select(ArticleStatus)
        .where(ArticleStatus.article_id == article_id)
        .order_by(ArticleStatus.event_date.is_(None), ArticleStatus.event_date, ArticleStatus.id)
    ).all()
    sources = {r.source_doc_id for r in rows if r.source_doc_id}
    known = {
        d.doc_id: d.doc_num
        for d in db.scalars(select(Document).where(Document.doc_id.in_(sources), _not_disabled()))
    }
    external = {
        x.doc_id: x.doc_num
        for x in db.scalars(select(ExternalDocument).where(ExternalDocument.doc_id.in_(sources)))
    }
    return [
        ArticleValidityEvent(
            provision_text=r.provision_text,
            effect=r.effect,
            event_date=r.event_date,
            source_doc_id=r.source_doc_id,
            source_doc_num=known.get(r.source_doc_id) or external.get(r.source_doc_id)
            if r.source_doc_id
            else None,
            source_in_corpus=r.source_doc_id in known,
            source=r.source,
        )
        for r in rows
    ]


@router.get("/articles/{article_id}", response_model=PublicArticle)
def get_article(article_id: str, request: Request) -> PublicArticle:
    """Nội dung nguyên văn một Điều, kèm các sự kiện hiệu lực của Điều và của từng Khoản."""
    try:
        with Session(runtime_of(request).engine) as db:
            a = db.get(Article, article_id)
            if a is None:
                raise ServiceError(404, "không tìm thấy Điều này trong kho")
            _visible(db, a.doc_id)
            return PublicArticle(
                article_id=a.article_id,
                doc_id=a.doc_id,
                number=a.number,
                title=a.title,
                chapter_title=a.chapter_title,
                eff_effect=a.eff_effect,
                text=a.text,
                validity_events=_validity_events(db, a.article_id),
            )
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)
