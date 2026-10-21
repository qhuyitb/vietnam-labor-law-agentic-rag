"""Tool tra định nghĩa đã trích từ phần giải thích từ ngữ trong kho PostgreSQL."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, case, select
from sqlalchemy.orm import Session

from lawrag.processing.definitions import normalize_term
from lawrag.storage.models import Article, Clause, Definition, Document
from lawrag.tools.base import DocumentInfo, Passage, ToolContext
from lawrag.tools.refs import parse_ref
from lawrag.tools.resolve import resolve_document


class LookupDefinitionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    term: str = Field(min_length=2, description="Thuật ngữ cần tra.")
    scope: str | None = Field(
        default=None, description="Tùy chọn: giới hạn theo số hiệu, tên hoặc doc_id văn bản."
    )
    limit: int = Field(default=10, ge=1, le=50)


class DefinitionInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    term: str
    definition: str
    passage: Passage
    exact: bool = Field(description="Thuật ngữ khớp chính xác sau chuẩn hóa hay khớp chuỗi con.")


class LookupDefinitionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    found: bool
    term: str
    definitions: list[DefinitionInfo] = Field(default_factory=list)
    candidates: list[DocumentInfo] = Field(default_factory=list)
    message: str


def lookup_definition(ctx: ToolContext, params: LookupDefinitionInput) -> LookupDefinitionResult:
    """Ưu tiên khớp chính xác; mọi kết quả đều kèm Passage văn bản làm nguồn."""
    needle = normalize_term(params.term)
    if not needle:
        return LookupDefinitionResult(
            found=False, term=params.term, message="Thuật ngữ không có ký tự để tra."
        )

    with Session(ctx.require_engine()) as session:
        doc_id: str | None = None
        if params.scope:
            resolution = resolve_document(ctx, session, params.scope, parse_ref(params.scope))
            if resolution.document is None:
                return LookupDefinitionResult(
                    found=False,
                    term=params.term,
                    candidates=resolution.candidates,
                    message=resolution.message,
                )
            doc_id = resolution.document.doc_id

        base = (
            select(Definition, Document, Article, Clause)
            .join(Document, Document.doc_id == Definition.doc_id)
            .join(Article, Article.article_id == Definition.article_id)
            .outerjoin(
                Clause,
                and_(
                    Definition.clause_number.is_not(None),
                    Clause.article_id == Definition.article_id,
                    Clause.number == Definition.clause_number,
                ),
            )
        )
        if doc_id is not None:
            base = base.where(Definition.doc_id == doc_id)
        live_first = case(
            (
                and_(
                    Document.eff_effect.in_(("in_force", "expired_partial")),
                    Document.superseded_by_doc_id.is_(None),
                ),
                0,
            ),
            else_=1,
        )
        ordering = (live_first, Document.doc_id, Definition.term)
        exact_rows = list(
            session.execute(
                base.where(Definition.term_normalized == needle)
                .order_by(*ordering)
                .limit(params.limit)
            )
        )
        exact = bool(exact_rows)
        rows = exact_rows or list(
            session.execute(
                base.where(Definition.term_normalized.contains(needle, autoescape=True))
                .order_by(*ordering)
                .limit(params.limit)
            )
        )

        definitions: list[DefinitionInfo] = []
        for row, doc, article, clause in rows:
            passage = (
                Passage.from_clause(doc, article, clause)
                if clause is not None
                else Passage.from_article(doc, article)
            )
            definitions.append(
                DefinitionInfo(
                    term=row.term,
                    definition=row.definition,
                    passage=passage,
                    exact=exact,
                )
            )

    if not definitions:
        message = f"Không tìm thấy định nghĩa cho {params.term!r}; thử search_legal."
    elif exact:
        message = f"{len(definitions)} định nghĩa khớp chính xác."
    else:
        message = f"Không khớp chính xác; tìm được {len(definitions)} định nghĩa chứa chuỗi."
    return LookupDefinitionResult(
        found=bool(definitions), term=params.term, definitions=definitions, message=message
    )
