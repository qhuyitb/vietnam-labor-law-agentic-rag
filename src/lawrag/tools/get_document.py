"""Tool `get_document`: lấy nguyên văn một văn bản, một Điều hoặc một Khoản từ PostgreSQL.

`ref` nhận id nội bộ (doc_id, article_id, clause_id, cùng dạng với chunk_id), số hiệu
("45/2019/QH14", cả dạng thiếu ký hiệu "145/2020"), hoặc tên văn bản ("Bộ luật Lao động"). Số Điều,
số Khoản truyền ở `article_number`, `clause_number`; nếu bỏ trống thì đọc từ `ref` ("Điều 25 khoản
2 ..."). Ba kiểu kết quả:

- Tìm thấy Điều/Khoản: trả nguyên văn kèm hiệu lực. `include_parent` thêm cả Điều chứa Khoản;
  `include_neighbors` thêm Điều liền trước và liền sau.
- Chỉ có văn bản: trả thông tin văn bản và mục lục (số, tên, hiệu lực từng Điều), không trả toàn
  văn, vì toàn văn một Bộ luật vượt xa ngữ cảnh của mô hình. Agent gọi lại với số Điều cụ thể.
- Không tìm thấy, hoặc `ref` khớp nhiều văn bản: `found=False` kèm tối đa 5 ứng viên, văn bản còn
  hiệu lực xếp trước. Không có văn bản nào thì Agent mới được gọi `check_source` (CLAUDE.md).

Không tìm theo nội dung điều luật: đó là việc của `search_legal` và `keyword_search`.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from lawrag.storage.models import Article, Clause, Document
from lawrag.tools.base import DocumentInfo, Passage, ToolContext
from lawrag.tools.refs import ARTICLE_RE, CLAUSE_RE, parse_ref

# Mục lục dài quá thì cắt, để một Bộ luật 220 Điều không chiếm hết ngữ cảnh của mô hình 14B
MAX_OUTLINE = 80
MAX_CANDIDATES = 5


class GetDocumentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str = Field(
        description=(
            "Văn bản cần lấy: số hiệu ('45/2019/QH14'), tên ('Bộ luật Lao động'), hoặc id nội bộ "
            "lấy từ kết quả tool khác ('139264:25'). Có thể kèm 'Điều 25 khoản 2'."
        )
    )
    article_number: str | None = Field(default=None, description="số Điều, ví dụ '98' hoặc '35a'")
    clause_number: str | None = Field(default=None, description="số Khoản trong Điều đó")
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
    eff_effect: str | None = None


class GetDocumentResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    found: bool
    message: str = ""
    document: DocumentInfo | None = None
    passages: list[Passage] = Field(default_factory=list)
    outline: list[OutlineItem] = Field(default_factory=list)
    # Văn bản ứng viên khi `ref` chưa đủ để chọn một văn bản
    candidates: list[DocumentInfo] = Field(default_factory=list)


def get_document(ctx: ToolContext, params: GetDocumentInput) -> GetDocumentResult:
    parsed = parse_ref(params.ref)
    with Session(ctx.require_engine()) as session:
        if parsed.internal_id:
            return _by_internal_id(session, parsed.internal_id, params)

        article_number = params.article_number or parsed.article
        clause_number = params.clause_number or parsed.clause
        doc_ids, note = _resolve(ctx, params.ref, parsed)
        if not doc_ids:
            return GetDocumentResult(
                found=False,
                message=(
                    f"Kho không có văn bản khớp {params.ref!r}. Nếu chắc văn bản tồn tại thì gọi "
                    "check_source; nếu đang tìm theo nội dung thì dùng search_legal."
                ),
            )
        if len(doc_ids) > 1:
            docs = sorted(
                (DocumentInfo.from_row(d) for d in _documents(session, doc_ids)),
                key=lambda d: (not d.is_live, d.title),
            )
            more = f" (hiện {MAX_CANDIDATES}/{len(docs)})" if len(docs) > MAX_CANDIDATES else ""
            return GetDocumentResult(
                found=False,
                message=f"Nhiều văn bản khớp{more}; chọn một rồi gọi lại với doc_id hoặc số hiệu đầy đủ.",
                candidates=docs[:MAX_CANDIDATES],
            )

        doc = session.get(Document, doc_ids[0])
        if doc is None:  # bảng tra cũ hơn dữ liệu; không xảy ra trong một lần chạy
            return GetDocumentResult(found=False, message="Văn bản vừa bị xóa khỏi kho.")
        result = (
            _document_overview(session, doc)
            if article_number is None
            else _passages(session, doc, article_number, clause_number, params)
        )
        if note:
            result.message = f"{note} {result.message}".strip()
        return result


def _resolve(ctx: ToolContext, ref: str, parsed) -> tuple[list[str], str]:
    """doc_id khớp `ref` kèm ghi chú, theo thứ tự chắc chắn giảm dần: số hiệu đủ, số hiệu thiếu, tên.

    Theo tên: chỉ một văn bản **còn hiệu lực** có tên bắt đầu bằng `ref` thì chọn nó, vì người hỏi
    "Bộ luật Lao động" muốn bản đang áp dụng; các bản cũ cùng tên được nêu trong ghi chú.
    """
    if parsed.doc_num:
        return ctx.doc_ids_for(parsed.doc_num), ""
    if parsed.partial_doc_num:
        ids = [d for ids in ctx.doc_nums_starting(parsed.partial_doc_num).values() for d in ids]
        return ids, ""
    # Tên có thể kèm "Khoản 2 Điều 25" do người dùng gõ liền; phần đó không thuộc tên văn bản
    name = CLAUSE_RE.sub("", ARTICLE_RE.sub("", ref)).strip(" ,.;:-")
    prefix, contains = ctx.doc_ids_by_title(name)
    if not prefix:
        return contains, ""
    live = [d for d in prefix if ctx.is_live(d)]
    if len(live) == 1:
        others = len(prefix) - 1
        note = (
            f"Chọn bản còn hiệu lực; còn {others} văn bản cùng tên đã hết hiệu lực."
            if others
            else ""
        )
        return live, note
    return prefix, ""


def _documents(session: Session, doc_ids: list[str]) -> list[Document]:
    return list(session.scalars(select(Document).where(Document.doc_id.in_(doc_ids))))


def _by_internal_id(session: Session, ref: str, params: GetDocumentInput) -> GetDocumentResult:
    if ":" not in ref:
        doc = session.get(Document, ref)
        if doc is None:
            return GetDocumentResult(found=False, message=f"Kho không có văn bản id {ref}.")
        if params.article_number:
            return _passages(session, doc, params.article_number, params.clause_number, params)
        return _document_overview(session, doc)

    clause = session.get(Clause, ref)
    if clause is not None:
        article = clause.article
        doc = article.document
        passages = [Passage.from_clause(doc, article, clause)]
        if params.include_parent:
            passages.append(Passage.from_article(doc, article))
        passages += _neighbors(session, article, doc) if params.include_neighbors else []
        return GetDocumentResult(found=True, document=DocumentInfo.from_row(doc), passages=passages)

    article = session.get(Article, ref)
    if article is not None:
        doc = article.document
        passages = [Passage.from_article(doc, article)]
        passages += _neighbors(session, article, doc) if params.include_neighbors else []
        return GetDocumentResult(found=True, document=DocumentInfo.from_row(doc), passages=passages)
    return GetDocumentResult(
        found=False,
        message=f"Không có Điều/Khoản id {ref}. Phụ lục và đoạn tách nhỏ không tra theo id ở đây; "
        "gọi lại với số hiệu và số Điều.",
    )


def _outline(session: Session, doc: Document) -> tuple[list[OutlineItem], int]:
    articles = list(
        session.scalars(
            select(Article).where(Article.doc_id == doc.doc_id).order_by(Article.order_index)
        )
    )
    items = [
        OutlineItem(
            article_id=a.article_id, number=a.number, title=a.title, eff_effect=a.eff_effect
        )
        for a in articles
    ]
    return items[:MAX_OUTLINE], len(items)


def _document_overview(session: Session, doc: Document) -> GetDocumentResult:
    outline, total = _outline(session, doc)
    message = "Chỉ trả mục lục; gọi lại kèm article_number để lấy nguyên văn."
    if total > MAX_OUTLINE:
        message += f" Mục lục cắt ở {MAX_OUTLINE}/{total} Điều."
    return GetDocumentResult(
        found=True, message=message, document=DocumentInfo.from_row(doc), outline=outline
    )


def _passages(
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
        outline, _ = _outline(session, doc)
        return GetDocumentResult(
            found=False,
            message=f"{doc.doc_num} không có Điều {article_number}. Xem mục lục để chọn Điều đúng.",
            document=info,
            outline=outline,
        )

    passages: list[Passage] = []
    for article in articles:
        if clause_number is None:
            passages.append(Passage.from_article(doc, article))
        else:
            clause = next((c for c in article.clauses if c.number == clause_number), None)
            if clause is not None:
                passages.append(Passage.from_clause(doc, article, clause))
            if clause is None or params.include_parent:
                # Điều không tách Khoản (hoặc người gọi muốn cả Điều): trả cả Điều để không mất chữ
                passages.append(Passage.from_article(doc, article))
        if params.include_neighbors:
            passages += _neighbors(session, article, doc)

    message = ""
    if clause_number is not None and not any(p.clause_number for p in passages):
        message = (
            f"Không tách được Khoản {clause_number} riêng; trả nguyên văn cả Điều {article_number}."
        )
    return GetDocumentResult(found=True, message=message, document=info, passages=passages)


def _neighbors(session: Session, article: Article, doc: Document) -> list[Passage]:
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
    return [Passage.from_article(doc, a) for a in (before, after) if a is not None]
