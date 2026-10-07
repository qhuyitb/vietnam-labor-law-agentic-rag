"""Tool `get_document`: lấy nguyên văn một văn bản, một Điều hoặc một Khoản từ PostgreSQL.

`ref` nhận cả id nội bộ (doc_id, article_id, clause_id, cùng dạng với chunk_id) lẫn chữ người dùng
gõ ("Điều 25 khoản 2 Bộ luật Lao động 45/2019/QH14"). Ba kiểu kết quả:

- Tìm thấy Điều/Khoản: trả nguyên văn kèm hiệu lực. `include_parent` thêm cả Điều chứa Khoản;
  `include_neighbors` thêm Điều liền trước và liền sau.
- Chỉ có số hiệu: trả thông tin văn bản và mục lục (số và tên từng Điều), không trả toàn văn, vì
  toàn văn một Bộ luật vượt xa ngữ cảnh của mô hình. Agent gọi lại với số Điều cụ thể.
- Không tìm thấy, hoặc số hiệu thiếu ký hiệu khớp nhiều văn bản: `found=False` kèm gợi ý. Không có
  văn bản nào thì Agent mới được gọi `check_source` (CLAUDE.md).

Không tìm theo nội dung: đó là việc của `search_legal` và `keyword_search`.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from lawrag.storage.models import Article, Clause, Document
from lawrag.tools.base import DocumentInfo, Provision, ToolContext
from lawrag.tools.refs import parse_ref

# Mục lục dài quá thì cắt, để một Bộ luật 220 Điều không chiếm hết ngữ cảnh
MAX_OUTLINE = 300


class GetDocumentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str = Field(
        description=(
            "Số hiệu văn bản, có thể kèm Điều và Khoản (ví dụ 'Điều 25 khoản 2 45/2019/QH14'), "
            "hoặc id nội bộ lấy từ kết quả tool khác (ví dụ '139264:25')"
        )
    )
    include_parent: bool = Field(
        default=False, description="khi hỏi một Khoản, trả thêm toàn văn Điều chứa Khoản đó"
    )
    include_neighbors: bool = Field(
        default=False, description="trả thêm Điều liền trước và liền sau trong cùng văn bản"
    )


class OutlineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    article_id: str
    number: str | None
    title: str | None


class GetDocumentResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    found: bool
    message: str = ""
    document: DocumentInfo | None = None
    provisions: list[Provision] = Field(default_factory=list)
    outline: list[OutlineItem] = Field(default_factory=list)
    # Văn bản ứng viên khi số hiệu chưa đủ để chọn một văn bản
    candidates: list[DocumentInfo] = Field(default_factory=list)


def get_document(ctx: ToolContext, params: GetDocumentInput) -> GetDocumentResult:
    parsed = parse_ref(params.ref)
    with Session(ctx.engine) as session:
        if parsed.internal_id:
            return _by_internal_id(session, parsed.internal_id, params)

        doc_ids: list[str] = []
        if parsed.doc_num:
            doc_ids = ctx.doc_ids_for(parsed.doc_num)
        elif parsed.partial_doc_num:
            matches = ctx.doc_nums_starting(parsed.partial_doc_num)
            doc_ids = [d for ids in matches.values() for d in ids]
        else:
            return GetDocumentResult(
                found=False,
                message=(
                    "Không đọc được số hiệu văn bản trong ref. Ghi số hiệu đầy đủ "
                    "(ví dụ 145/2020/NĐ-CP), hoặc dùng search_legal để tìm theo nội dung."
                ),
            )

        if not doc_ids:
            wanted = parsed.doc_num or parsed.partial_doc_num
            return GetDocumentResult(
                found=False,
                message=f"Kho không có văn bản số hiệu {wanted}. Có thể gọi check_source để "
                "kiểm văn bản có tồn tại trên vbpl.vn không.",
            )
        if len(doc_ids) > 1:
            docs = [DocumentInfo.from_row(d) for d in _documents(session, doc_ids)]
            return GetDocumentResult(
                found=False,
                message="Số hiệu khớp nhiều văn bản; gọi lại với số hiệu đầy đủ của một văn bản.",
                candidates=docs,
            )

        doc = session.get(Document, doc_ids[0])
        if doc is None:  # bảng tra cũ hơn dữ liệu; không xảy ra trong một lần chạy
            return GetDocumentResult(found=False, message="Văn bản vừa bị xóa khỏi kho.")
        if parsed.article is None:
            return _document_overview(session, doc)
        return _provisions(session, doc, parsed.article, parsed.clause, params)


def _documents(session: Session, doc_ids: list[str]) -> list[Document]:
    return list(session.scalars(select(Document).where(Document.doc_id.in_(doc_ids))))


def _by_internal_id(session: Session, ref: str, params: GetDocumentInput) -> GetDocumentResult:
    if ":" not in ref:
        doc = session.get(Document, ref)
        if doc is None:
            return GetDocumentResult(found=False, message=f"Kho không có văn bản id {ref}.")
        return _document_overview(session, doc)

    clause = session.get(Clause, ref)
    if clause is not None:
        article = clause.article
        doc = article.document
        provisions = [_clause_provision(article, clause, doc)]
        if params.include_parent:
            provisions.append(_article_provision(article, doc))
        provisions += _neighbors(session, article, doc) if params.include_neighbors else []
        return GetDocumentResult(
            found=True, document=DocumentInfo.from_row(doc), provisions=provisions
        )

    article = session.get(Article, ref)
    if article is not None:
        doc = article.document
        provisions = [_article_provision(article, doc)]
        provisions += _neighbors(session, article, doc) if params.include_neighbors else []
        return GetDocumentResult(
            found=True, document=DocumentInfo.from_row(doc), provisions=provisions
        )
    return GetDocumentResult(
        found=False,
        message=f"Không có Điều/Khoản id {ref}. Phụ lục và đoạn tách nhỏ không tra theo id ở đây; "
        "gọi lại với số hiệu và số Điều.",
    )


def _document_overview(session: Session, doc: Document) -> GetDocumentResult:
    articles = list(
        session.scalars(
            select(Article).where(Article.doc_id == doc.doc_id).order_by(Article.order_index)
        )
    )
    outline = [
        OutlineItem(article_id=a.article_id, number=a.number, title=a.title) for a in articles
    ]
    message = "Chỉ trả mục lục; gọi lại kèm số Điều để lấy nguyên văn."
    if len(outline) > MAX_OUTLINE:
        message += f" Mục lục cắt ở {MAX_OUTLINE}/{len(outline)} Điều."
    return GetDocumentResult(
        found=True,
        message=message,
        document=DocumentInfo.from_row(doc),
        outline=outline[:MAX_OUTLINE],
    )


def _provisions(
    session: Session,
    doc: Document,
    article_number: str,
    clause_number: str | None,
    params: GetDocumentInput,
) -> GetDocumentResult:
    # Một số hiệu Điều có thể xuất hiện nhiều lần (luật sửa đổi trích lại Điều trùng số): trả hết
    articles = list(
        session.scalars(
            select(Article)
            .where(Article.doc_id == doc.doc_id, Article.number == article_number)
            .order_by(Article.order_index)
        )
    )
    info = DocumentInfo.from_row(doc)
    if not articles:
        return GetDocumentResult(
            found=False,
            message=f"{doc.doc_num} không có Điều {article_number}. Xem mục lục để chọn Điều đúng.",
            document=info,
            outline=_document_overview(session, doc).outline,
        )

    provisions: list[Provision] = []
    for article in articles:
        if clause_number is None:
            provisions.append(_article_provision(article, doc))
        else:
            clause = next((c for c in article.clauses if c.number == clause_number), None)
            if clause is not None:
                provisions.append(_clause_provision(article, clause, doc))
            if clause is None or params.include_parent:
                # Điều không tách Khoản (hoặc người gọi muốn cả Điều): trả cả Điều để không mất chữ
                provisions.append(_article_provision(article, doc))
        if params.include_neighbors:
            provisions += _neighbors(session, article, doc)

    message = ""
    if clause_number is not None and not any(p.clause_number for p in provisions):
        message = (
            f"Không tách được Khoản {clause_number} riêng; trả nguyên văn cả Điều {article_number}."
        )
    return GetDocumentResult(found=True, message=message, document=info, provisions=provisions)


def _neighbors(session: Session, article: Article, doc: Document) -> list[Provision]:
    before = session.scalars(
        select(Article)
        .where(Article.doc_id == doc.doc_id, Article.order_index < article.order_index)
        .order_by(Article.order_index.desc())
        .limit(1)
    ).first()
    after = session.scalars(
        select(Article)
        .where(Article.doc_id == doc.doc_id, Article.order_index > article.order_index)
        .order_by(Article.order_index)
        .limit(1)
    ).first()
    return [_article_provision(a, doc) for a in (before, after) if a is not None]


def _article_provision(article: Article, doc: Document) -> Provision:
    return Provision(
        provision_id=article.article_id,
        doc_id=doc.doc_id,
        doc_num=doc.doc_num,
        article_number=article.number,
        article_title=article.title,
        context_string=article.context_string,
        text=article.text,
        eff_effect=article.eff_effect,
        repealed_by_doc_id=article.repealed_by_doc_id,
    )


def _clause_provision(article: Article, clause: Clause, doc: Document) -> Provision:
    return Provision(
        provision_id=clause.clause_id,
        doc_id=doc.doc_id,
        doc_num=doc.doc_num,
        article_number=article.number,
        article_title=article.title,
        clause_number=clause.number,
        context_string=article.context_string,
        text=clause.text,
        eff_effect=clause.eff_effect or article.eff_effect,
        repealed_by_doc_id=article.repealed_by_doc_id,
    )
