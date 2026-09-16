"""Tool `get_document`: lấy nguyên văn một Điều hoặc Khoản theo văn bản người dùng nêu.

`ref` nhận cả id nội bộ lẫn số hiệu hoặc tên người dùng gõ (phân giải ở `documents.py`). Không
chỉ Điều thì không trả cả văn bản (quá dài cho ngữ cảnh), mà trả mục lục các Điều để Agent chọn.
`include_parent` kèm cả Điều cha khi hỏi một Khoản; `include_neighbors` kèm Điều liền trước và
liền sau, cho câu hỏi kiểu "điều tiếp theo quy định gì".
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from lawrag.retrieval.keyword import parse_references
from lawrag.storage.models import Article, Clause
from lawrag.tools.base import Passage, ToolContext
from lawrag.tools.documents import (
    DocumentInfo,
    find_article,
    passage_from_article,
    passage_from_clause,
    resolve_document,
)

MAX_TOC = 60


class GetDocumentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str = Field(
        min_length=1,
        description="văn bản: id, số hiệu ('45/2019/QH14'), hoặc tên ('Bộ luật Lao động'); "
        "có thể kèm 'Điều 98' / 'Khoản 2 Điều 98'",
    )
    article_number: str | None = Field(default=None, description="số Điều, ví dụ '98' hoặc '35a'")
    clause_number: str | None = Field(default=None, description="số Khoản trong Điều đó")
    include_parent: bool = Field(default=True, description="kèm cả Điều cha khi hỏi một Khoản")
    include_neighbors: bool = Field(default=False, description="kèm Điều liền trước và liền sau")


class ArticleBrief(BaseModel):
    model_config = ConfigDict(extra="forbid")

    number: str | None
    title: str | None
    eff_effect: str | None = None


class GetDocumentResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    found: bool
    document: DocumentInfo | None = None
    passages: list[Passage] = Field(default_factory=list)
    table_of_contents: list[ArticleBrief] = Field(default_factory=list)
    candidates: list[DocumentInfo] = Field(default_factory=list)
    message: str


def get_document(ctx: ToolContext, inp: GetDocumentInput) -> GetDocumentResult:
    refs = parse_references(inp.ref)
    article_number = inp.article_number or (refs.articles[0] if refs.articles else None)
    clause_number = inp.clause_number or (refs.clauses[0] if refs.clauses else None)

    with ctx.session() as session:
        doc, candidates = resolve_document(session, inp.ref)
        if doc is None:
            infos = [DocumentInfo.from_row(c) for c in candidates]
            if infos:
                message = "nhiều văn bản khớp, chọn một trong candidates rồi gọi lại với doc_id"
            else:
                message = (
                    f"không thấy văn bản {inp.ref!r} trong kho; nếu người dùng chắc chắn văn bản "
                    "tồn tại thì gọi check_source"
                )
            return GetDocumentResult(found=False, candidates=infos, message=message)

        info = DocumentInfo.from_row(doc)
        if article_number is None:
            toc = [
                ArticleBrief(number=a.number, title=a.title, eff_effect=a.eff_effect)
                for a in session.scalars(
                    select(Article)
                    .where(Article.doc_id == doc.doc_id)
                    .order_by(Article.order_index)
                    .limit(MAX_TOC)
                )
            ]
            return GetDocumentResult(
                found=True,
                document=info,
                table_of_contents=toc,
                message=f"văn bản có {len(toc)} Điều (tối đa {MAX_TOC} liệt kê); nêu article_number để lấy nguyên văn",
            )

        article = find_article(session, doc.doc_id, article_number)
        if article is None:
            return GetDocumentResult(
                found=True,
                document=info,
                message=f"văn bản có trong kho nhưng không có Điều {article_number}",
            )

        passages: list[Passage] = []
        if clause_number:
            clause = session.scalar(
                select(Clause).where(
                    Clause.article_id == article.article_id, Clause.number == str(clause_number)
                )
            )
            if clause is None:
                return GetDocumentResult(
                    found=True,
                    document=info,
                    passages=[passage_from_article(doc, article)],
                    message=f"Điều {article_number} không có Khoản {clause_number}; trả cả Điều",
                )
            passages.append(passage_from_clause(doc, article, clause))
            if inp.include_parent:
                passages.append(passage_from_article(doc, article))
        else:
            passages.append(passage_from_article(doc, article))

        if inp.include_neighbors:
            neighbors = session.scalars(
                select(Article)
                .where(
                    Article.doc_id == doc.doc_id,
                    Article.order_index.in_([article.order_index - 1, article.order_index + 1]),
                )
                .order_by(Article.order_index)
            )
            passages.extend(passage_from_article(doc, n) for n in neighbors)

        return GetDocumentResult(found=True, document=info, passages=passages, message="ok")
