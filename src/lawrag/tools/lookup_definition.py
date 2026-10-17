"""Tool `lookup_definition`: tra định nghĩa đã trích từ Điều giải thích từ ngữ trong kho."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from lawrag.processing.definitions import normalize_term
from lawrag.storage.models import Article, Clause, Definition, Document
from lawrag.tools.base import DocumentInfo, Passage, ToolContext
from lawrag.tools.refs import parse_ref
from lawrag.tools.resolve import resolve_document


class LookupDefinitionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    term: str = Field(min_length=1, description="Thuật ngữ cần tra, ví dụ 'người lao động'.")
    scope: str | None = Field(
        default=None, description="Giới hạn theo số hiệu, tên hoặc doc_id của văn bản."
    )


class DefinitionEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    term: str
    definition: str
    passage: Passage


class LookupDefinitionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    found: bool
    message: str = ""
    document: DocumentInfo | None = None
    candidates: list[DocumentInfo] = Field(default_factory=list)
    definitions: list[DefinitionEntry] = Field(default_factory=list)


def lookup_definition(ctx: ToolContext, params: LookupDefinitionInput) -> LookupDefinitionResult:
    """Tìm khớp thuật ngữ chuẩn hóa, kèm đoạn Điều/Khoản làm nguồn trích dẫn."""
    with Session(ctx.require_engine()) as session:
        doc: Document | None = None
        note = ""
        if params.scope:
            resolution = resolve_document(ctx, session, params.scope, parse_ref(params.scope))
            if resolution.document is None:
                return LookupDefinitionResult(
                    found=False,
                    message=resolution.message,
                    candidates=resolution.candidates,
                )
            doc = resolution.document
            note = resolution.note

        stmt = (
            select(Definition, Document, Article)
            .join(Document, Definition.doc_id == Document.doc_id)
            .join(Article, Definition.article_id == Article.article_id)
            .where(Definition.term_normalized == normalize_term(params.term))
            .order_by(Document.doc_num, Definition.article_id, Definition.clause_number)
        )
        if doc:
            stmt = stmt.where(Definition.doc_id == doc.doc_id)
        rows = list(session.execute(stmt))

        entries: list[DefinitionEntry] = []
        for definition, document, article in rows:
            clause = session.scalar(
                select(Clause).where(
                    Clause.article_id == article.article_id,
                    Clause.number == definition.clause_number,
                )
            )
            passage = (
                Passage.from_clause(document, article, clause)
                if clause
                else Passage.from_article(document, article)
            )
            entries.append(
                DefinitionEntry(
                    term=definition.term,
                    definition=definition.definition,
                    passage=passage,
                )
            )
        return LookupDefinitionResult(
            found=bool(entries),
            message=note if entries else f"Kho không có định nghĩa khớp '{params.term}'.",
            document=DocumentInfo.from_row(doc) if doc else None,
            definitions=entries,
        )
