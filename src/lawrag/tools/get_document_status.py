"""Tool `get_document_status`: hiệu lực hai cấp, lịch sử sự kiện, văn bản sửa đổi / thay thế / bãi bỏ.

Gộp "kiểm tra hiệu lực" với "lịch sử phiên bản" vào một tool (README của package giải thích vì
sao không tách). Hiệu lực cấp Điều lấy từ `articles.eff_effect` (đã suy ở bước xử lý), sự kiện
chi tiết lấy từ `article_status`, và ba danh sách văn bản tác động lấy từ `doc_relations` chiều
vào với mã 10 / 12 / 1 (5 và 11 gộp vào "đình chỉ").

Cờ `validity_conflict` được trả nguyên kèm ghi chú: đó là trường hợp nguồn ghi mâu thuẫn (ca
Luật BHXH 41/2024), Agent phải nói rõ với người dùng chứ không tự phân xử.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from lawrag.storage.models import ArticleStatus, Document
from lawrag.tools.base import ToolContext
from lawrag.tools.documents import DocumentInfo, find_article, resolve_document
from lawrag.tools.get_related_documents import RelatedDoc, related_docs


class GetDocumentStatusInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str = Field(min_length=1, description="văn bản: id, số hiệu hoặc tên")
    article_number: str | None = Field(
        default=None, description="số Điều, khi cần hiệu lực riêng của Điều đó"
    )


class StatusEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provision_text: str | None = None
    article_id: str | None = None
    status_code: str
    effect: str
    event_date: date | None = None
    source_doc_id: str | None = None
    source_doc_num: str | None = None
    source: str


class ArticleValidity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    article_number: str
    eff_effect: str | None = Field(
        description="hiệu lực riêng của Điều; None nghĩa là theo cấp văn bản"
    )
    repealed_by_doc_id: str | None = None
    effective_status: str = Field(
        description="hiệu lực áp dụng: cấp Điều nếu có, không thì cấp văn bản"
    )


class GetDocumentStatusResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    found: bool
    document: DocumentInfo | None = None
    article: ArticleValidity | None = None
    events: list[StatusEvent] = Field(default_factory=list)
    amended_by: list[RelatedDoc] = Field(default_factory=list)
    replaced_by: list[RelatedDoc] = Field(default_factory=list)
    repealed_by: list[RelatedDoc] = Field(default_factory=list)
    suspended_by: list[RelatedDoc] = Field(default_factory=list)
    candidates: list[DocumentInfo] = Field(default_factory=list)
    message: str


def get_document_status(ctx: ToolContext, inp: GetDocumentStatusInput) -> GetDocumentStatusResult:
    with ctx.session() as session:
        doc, candidates = resolve_document(session, inp.ref)
        if doc is None:
            infos = [DocumentInfo.from_row(c) for c in candidates]
            message = (
                "nhiều văn bản khớp, chọn một trong candidates"
                if infos
                else f"không thấy văn bản {inp.ref!r} trong kho"
            )
            return GetDocumentStatusResult(found=False, candidates=infos, message=message)

        info = DocumentInfo.from_row(doc)
        article_validity: ArticleValidity | None = None
        stmt = select(ArticleStatus).where(ArticleStatus.doc_id == doc.doc_id)
        if inp.article_number:
            article = find_article(session, doc.doc_id, inp.article_number)
            if article is not None:
                article_validity = ArticleValidity(
                    article_number=article.number or inp.article_number,
                    eff_effect=article.eff_effect,
                    repealed_by_doc_id=article.repealed_by_doc_id,
                    effective_status=article.eff_effect or doc.eff_effect or "unknown",
                )
                stmt = stmt.where(ArticleStatus.article_id == article.article_id)

        events = []
        for row in session.scalars(stmt.order_by(ArticleStatus.event_date, ArticleStatus.id)):
            source_doc = session.get(Document, row.source_doc_id) if row.source_doc_id else None
            events.append(
                StatusEvent(
                    provision_text=row.provision_text,
                    article_id=row.article_id,
                    status_code=row.status_code,
                    effect=row.effect,
                    event_date=row.event_date,
                    source_doc_id=row.source_doc_id,
                    source_doc_num=source_doc.doc_num if source_doc else None,
                    source=row.source,
                )
            )

        def incoming(codes: set[int]) -> list[RelatedDoc]:
            return related_docs(session, doc.doc_id, codes=frozenset(codes), direction="in")

        message = f"hiệu lực cấp văn bản: {doc.eff_status_name or doc.eff_effect or 'không rõ'}"
        if doc.validity_conflict:
            message += "; CHÚ Ý: dữ liệu hiệu lực của nguồn mâu thuẫn, nêu rõ với người dùng"
        if inp.article_number and article_validity is None:
            message += f"; không có Điều {inp.article_number} trong văn bản"

        return GetDocumentStatusResult(
            found=True,
            document=info,
            article=article_validity,
            events=events,
            amended_by=incoming({10}),
            replaced_by=incoming({12}),
            repealed_by=incoming({1}),
            suspended_by=incoming({5, 11}),
            message=message,
        )
