"""Tool `get_document_status`: hiệu lực của một văn bản (và tùy chọn một Điều/Khoản), lịch sử sự
kiện hiệu lực, và các văn bản đã sửa đổi, thay thế, bãi bỏ, đình chỉ nó.

Gộp "kiểm tra hiệu lực" với "lịch sử phiên bản" vào một tool để mô hình 14B ít phải chọn (README).

Ba lớp hiệu lực, trả đủ cả ba vì chúng có thể khác nhau:

- nguồn ghi (`eff_status_code`, `eff_effect`): đúng như vbpl.vn, kể cả khi nguồn sai;
- pipeline suy ra: `superseded_by_doc_id` khi văn bản bị một văn bản đang có hiệu lực trong kho thay
  thế (`processing/validity.superseded_by`), hiệu lực riêng của Điều/Khoản nêu tên trong history;
- `status`: một nhãn tổng hợp để Agent đọc nhanh (`superseded` thắng `eff_effect` của nguồn).

Cờ `validity_conflict` được trả nguyên kèm ghi chú: nguồn ghi mâu thuẫn (ca Luật BHXH 41/2024), Agent
phải nói rõ với người dùng, không tự phân xử. Phân xử là việc của node `filter_validity`.

`passages` là nguyên văn Điều hiệu lực ("Hiệu lực thi hành", hoặc "Điều khoản thi hành" có nói về
hiệu lực) của văn bản, và của tối đa hai văn bản trong kho đã thay thế, bãi bỏ nó (câu "văn bản cũ hết
hiệu lực kể từ ngày ..." thường nằm ở văn bản mới). Thông tin hiệu lực ở trên là metadata, không trích dẫn được;
trước đây câu hỏi "văn bản nào có hiệu lực vào ngày ..." không có đoạn nào làm căn cứ, mô hình chép
nhãn hiệu lực làm quote và `verify_citations` loại hết (buổi đo 01/11, q3-18; buổi 30/10, q3-16,
q3-23). Văn bản không có Điều nào như vậy thì `passages` rỗng.
"""

from __future__ import annotations

import unicodedata
from datetime import date

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from lawrag.storage.models import Article, ArticleStatus, Clause, Document
from lawrag.tools.base import DocumentInfo, Passage, ToolContext
from lawrag.tools.refs import parse_ref
from lawrag.tools.resolve import RelatedDoc, related_docs, resolve_document

# Mã quan hệ chiều vào làm thay đổi hiệu lực (vbpl/vocab.VALIDITY_CODES), chia theo nghĩa
AMENDED = {10}  # được sửa đổi bổ sung
REPLACED = {12}  # được thay thế
REPEALED = {1}  # bị bãi bỏ
SUSPENDED = {5, 11}  # bị đình chỉ thi hành, bị tạm ngưng hiệu lực
CORRECTED = {6}  # được đính chính

# Giữ các sự kiện mới nhất: văn bản bị sửa nhiều lần thì sự kiện mới mới là sự kiện còn tác dụng
MAX_EVENTS = 30
# Chuỗi thay thế dài nhất đi theo (A → B → C ...), chặn vòng do dữ liệu nguồn lỗi
MAX_CHAIN = 5


class GetDocumentStatusInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str = Field(
        description="Văn bản cần kiểm hiệu lực: số hiệu, tên văn bản, hoặc doc_id từ tool khác."
    )
    article_number: str | None = Field(
        default=None, description="số Điều, khi cần hiệu lực riêng của Điều đó"
    )
    clause_number: str | None = Field(default=None, description="số Khoản trong Điều đó")


class StatusEvent(BaseModel):
    """Một sự kiện hiệu lực trong history của nguồn hoặc suy từ cạnh văn bản sửa đổi."""

    model_config = ConfigDict(extra="forbid")

    status_code: str
    effect: str
    provision_text: str | None = None
    article_id: str | None = None
    event_date: date | None = None
    is_legal_date: bool = True
    source_doc_id: str | None = None
    source_doc_num: str | None = None
    source: str  # history | amending_edge


class ProvisionStatus(BaseModel):
    """Hiệu lực của một Điều (hoặc một Khoản) cụ thể."""

    model_config = ConfigDict(extra="forbid")

    article_id: str
    article_number: str | None
    clause_number: str | None = None
    # Hiệu lực riêng; None là theo văn bản
    eff_effect: str | None = None
    repealed_by_doc_id: str | None = None
    expired_clauses: list[str] = Field(default_factory=list)
    effective_status: str


class GetDocumentStatusResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    found: bool
    message: str = ""
    document: DocumentInfo | None = None
    # Nhãn tổng hợp: superseded / in_force / expired_partial / expired_total / not_yet_in_force ...
    status: str | None = None
    provisions: list[ProvisionStatus] = Field(default_factory=list)
    events: list[StatusEvent] = Field(default_factory=list)
    amended_by: list[RelatedDoc] = Field(default_factory=list)
    replaced_by: list[RelatedDoc] = Field(default_factory=list)
    repealed_by: list[RelatedDoc] = Field(default_factory=list)
    suspended_by: list[RelatedDoc] = Field(default_factory=list)
    corrected_by: list[RelatedDoc] = Field(default_factory=list)
    candidates: list[DocumentInfo] = Field(default_factory=list)
    # Nguyên văn Điều hiệu lực của văn bản và của văn bản thay thế trực tiếp, làm căn cứ trích dẫn
    passages: list[Passage] = Field(default_factory=list)


def get_document_status(
    ctx: ToolContext, params: GetDocumentStatusInput
) -> GetDocumentStatusResult:
    parsed = parse_ref(params.ref)
    article_number = params.article_number or parsed.article
    clause_number = params.clause_number or parsed.clause
    with Session(ctx.require_engine()) as session:
        if parsed.internal_id and ":" in parsed.internal_id:
            # id Điều/Khoản từ tool khác: tra đúng bảng, không đoán số Khoản từ đuôi id (đuôi có thể
            # là khóa nội bộ như "2@5", "idx3", không phải số Khoản)
            clause = session.get(Clause, parsed.internal_id)
            article = clause.article if clause else session.get(Article, parsed.internal_id)
            if article is None:
                return GetDocumentStatusResult(
                    found=False, message=f"Không có Điều/Khoản id {parsed.internal_id}."
                )
            doc = article.document
            article_number = article.number
            clause_number = clause.number if clause else None
            note = ""
        else:
            found = resolve_document(ctx, session, params.ref, parsed)
            if found.document is None:
                return GetDocumentStatusResult(
                    found=False, message=found.message, candidates=found.candidates
                )
            doc, note = found.document, found.note
        return _status(session, doc, article_number, clause_number, note)


def _status(
    session: Session,
    doc: Document,
    article_number: str | None,
    clause_number: str | None,
    note: str,
) -> GetDocumentStatusResult:
    info = DocumentInfo.from_row(doc)
    status = "superseded" if doc.superseded_by_doc_id else (doc.eff_effect or "unknown")

    params_clause = clause_number
    provisions: list[ProvisionStatus] = []
    missing_clause: list[str] | None = None  # số Khoản hiện có, khi hỏi Khoản không tồn tại
    events_stmt = select(ArticleStatus).where(ArticleStatus.doc_id == doc.doc_id)
    if article_number:
        articles = list(
            session.scalars(
                select(Article)
                .where(Article.doc_id == doc.doc_id, Article.number == article_number)
                .order_by(Article.order_index)
            )
        )
        if clause_number and articles and all(_lacks_clause(a, clause_number) for a in articles):
            missing_clause = [c.number for a in articles for c in a.clauses if c.number]
            clause_number = None  # trả hiệu lực cấp Điều, kèm báo Khoản không có
        provisions = [_provision(a, clause_number, status) for a in articles]
        events_stmt = events_stmt.where(
            ArticleStatus.article_id.in_([a.article_id for a in articles])
        )

    total_events = session.scalar(select(func.count()).select_from(events_stmt.subquery())) or 0
    newest = session.scalars(
        events_stmt.order_by(
            ArticleStatus.event_date.desc().nullslast(), ArticleStatus.id.desc()
        ).limit(MAX_EVENTS)
    )
    # Lấy các sự kiện mới nhất rồi trả theo thứ tự thời gian
    events = [_event(session, row) for row in reversed(list(newest))]

    def incoming(codes: set[int]) -> list[RelatedDoc]:
        related, _, _ = related_docs(session, doc.doc_id, codes=codes, direction="in")
        return related

    name = doc.doc_num or doc.title
    result = GetDocumentStatusResult(
        found=missing_clause is None,
        document=info,
        status=status,
        provisions=provisions,
        events=events,
        amended_by=incoming(AMENDED),
        replaced_by=incoming(REPLACED),
        repealed_by=incoming(REPEALED),
        suspended_by=incoming(SUSPENDED),
        corrected_by=incoming(CORRECTED),
    )
    result.passages = _effect_passages(session, doc, result)
    result.message = " ".join(
        part
        for part in (
            note,
            _summary(doc, status, result, _replacement_chain(session, doc)),
            f"{name} không có Điều {article_number}." if article_number and not provisions else "",
            f"Điều {article_number} {name} không có Khoản {params_clause}; các Khoản hiện có: "
            f"{', '.join(dict.fromkeys(missing_clause))}; trả hiệu lực cấp Điều."
            if missing_clause is not None
            else "",
            f"Chỉ trả {MAX_EVENTS}/{total_events} sự kiện mới nhất."
            if total_events > MAX_EVENTS
            else "",
        )
        if part
    )
    return result


def _norm(text: str | None) -> str:
    return " ".join(unicodedata.normalize("NFC", text or "").casefold().split())


# Tên Điều hiệu lực chung của văn bản, phân biệt với Điều nói hiệu lực một phần ("Hiệu lực đối với
# nơi sử dụng dưới 10 người lao động" của 10/2012/QH13)
_EFFECT_TITLE_PREFIXES = ("hiệu lực thi hành", "hiệu lực và", "hiệu lực của")
# Số văn bản thay thế, bãi bỏ tối đa lấy Điều hiệu lực kèm theo
MAX_EFFECT_KILLERS = 2


def is_effect_article(title: str | None, text: str | None = None) -> bool:
    """Điều nói về hiệu lực của văn bản theo đủ ba tầng của `effect_article`, xét trên một Điều.

    `filter_validity` dùng để nhận đoạn hiệu lực mà tool này trả kèm (không có session ở node).
    """
    t = _norm(title)
    return "hiệu lực" in t or (t.startswith("điều khoản thi hành") and "hiệu lực" in _norm(text))


def effect_article(session: Session, doc_id: str) -> Article | None:
    """Điều quy định hiệu lực của văn bản; None nếu không có.

    Ba tầng, lấy tầng cao nhất có Điều khớp, trong tầng lấy Điều sau cùng (Điều hiệu lực nằm cuối
    văn bản): (1) tên bắt đầu bằng "Hiệu lực thi hành", "Hiệu lực và ...", "Hiệu lực của ...", hoặc
    tên chính là câu "... có hiệu lực ..."; (2) tên có chữ "hiệu lực" ở chỗ khác; (3) "Điều khoản thi
    hành" có nội dung nói về hiệu lực.
    """
    articles = list(
        session.scalars(
            select(Article).where(Article.doc_id == doc_id).order_by(Article.order_index)
        )
    )
    titles = [(a, _norm(a.title)) for a in articles]
    tiers = (
        [a for a, t in titles if t.startswith(_EFFECT_TITLE_PREFIXES) or "có hiệu lực" in t],
        [a for a, t in titles if "hiệu lực" in t],
        [
            a
            for a, t in titles
            if t.startswith("điều khoản thi hành") and "hiệu lực" in _norm(a.text)
        ],
    )
    return next((tier[-1] for tier in tiers if tier), None)


def _effect_passages(
    session: Session, doc: Document, result: GetDocumentStatusResult
) -> list[Passage]:
    """Điều hiệu lực của văn bản, rồi của các văn bản trong kho đã thay thế hoặc bãi bỏ nó.

    Văn bản thay thế trực tiếp (`replaced_directly_by_doc_id`) đứng trước, rồi tới cạnh thay thế, bãi
    bỏ của nguồn: nguồn có thể ghi một văn bản "thay thế" chỉ thay một phần (58/2014/QH13 bị
    84/2015/QH13 thay phần tai nạn lao động, còn 41/2024/QH15 mới là văn bản bãi bỏ nó).
    """
    killer_ids = [doc.replaced_directly_by_doc_id] if doc.replaced_directly_by_doc_id else []
    killer_ids += [r.doc_id for r in [*result.replaced_by, *result.repealed_by] if r.in_corpus]
    docs = [doc]
    for doc_id in dict.fromkeys(killer_ids):
        if len(docs) > MAX_EFFECT_KILLERS or doc_id == doc.doc_id:
            continue
        killer = session.get(Document, doc_id)
        if killer is not None:
            docs.append(killer)
    passages: list[Passage] = []
    for d in docs:
        article = effect_article(session, d.doc_id)
        if article is not None:
            passages.append(Passage.from_article(d, article))
    return passages


def _lacks_clause(article: Article, clause_number: str) -> bool:
    """Điều có tách Khoản mà không có Khoản này. Điều không tách Khoản thì không tính là thiếu."""
    return bool(article.clauses) and all(c.number != clause_number for c in article.clauses)


def _provision(article: Article, clause_number: str | None, doc_status: str) -> ProvisionStatus:
    expired = sorted(
        (c.number for c in article.clauses if c.number and c.eff_effect),
        key=lambda n: (len(n), n),
    )
    own = article.eff_effect
    if clause_number:
        clause = next((c for c in article.clauses if c.number == clause_number), None)
        own = (clause.eff_effect if clause else None) or article.eff_effect
    return ProvisionStatus(
        article_id=article.article_id,
        article_number=article.number,
        clause_number=clause_number,
        eff_effect=own,
        repealed_by_doc_id=article.repealed_by_doc_id,
        expired_clauses=expired,
        # Văn bản đã bị thay thế thì mọi Điều chết theo, dù Điều không có sự kiện riêng
        effective_status="superseded" if doc_status == "superseded" else (own or doc_status),
    )


def _event(session: Session, row: ArticleStatus) -> StatusEvent:
    source = session.get(Document, row.source_doc_id) if row.source_doc_id else None
    return StatusEvent(
        status_code=row.status_code,
        effect=row.effect,
        provision_text=row.provision_text,
        article_id=row.article_id,
        event_date=row.event_date,
        is_legal_date=row.is_legal_date,
        source_doc_id=row.source_doc_id,
        source_doc_num=source.doc_num if source else None,
        source=row.source,
    )


def _replacement_chain(session: Session, doc: Document) -> list[Document]:
    """Văn bản thay thế nối tiếp: A bị B thay, B lại bị C thay... Dừng khi gặp vòng hoặc quá dài."""
    chain: list[Document] = []
    seen = {doc.doc_id}
    current = doc
    while current.superseded_by_doc_id and current.superseded_by_doc_id not in seen:
        nxt = session.get(Document, current.superseded_by_doc_id)
        if nxt is None or len(chain) >= MAX_CHAIN:
            break
        chain.append(nxt)
        seen.add(nxt.doc_id)
        current = nxt
    return chain


def _summary(
    doc: Document, status: str, result: GetDocumentStatusResult, chain: list[Document]
) -> str:
    """Một câu tóm tắt để Agent đọc nhanh, kèm cảnh báo khi dữ liệu nguồn mâu thuẫn."""
    source_says = doc.eff_status_name or doc.eff_effect or "không rõ"
    parts = [f"Nguồn ghi: {source_says}."]
    if status == "superseded":
        replacer = next(
            (r for r in result.replaced_by if r.doc_id == doc.superseded_by_doc_id), None
        )
        # `superseded_by_doc_id` có thể suy từ câu chữ của văn bản mới (deviation #50), không có cạnh
        # mã 12 nên không nằm trong `replaced_by`; khi đó lấy số hiệu từ chuỗi thay thế (`chain[0]` là
        # chính văn bản đó), không để Agent nhận id nội bộ
        direct = chain[0] if chain and chain[0].doc_id == doc.superseded_by_doc_id else None
        name = (
            (replacer.doc_num if replacer else None)
            or (direct.doc_num if direct else None)
            or doc.superseded_by_doc_id
        )
        eff_from = (replacer.eff_from if replacer else None) or (
            direct.eff_from if direct else None
        )
        when = f" (có hiệu lực từ {eff_from})" if eff_from else ""
        parts.append(f"Đã bị {name}{when} thay thế; dùng văn bản thay thế.")
        if len(chain) > 1:
            # Văn bản thay thế trực tiếp cũng đã bị thay: chỉ tới văn bản cuối chuỗi
            last = chain[-1]
            path = " → ".join(d.doc_num or d.doc_id for d in chain)
            parts.append(
                f"{name} cũng đã bị thay thế ({path}); văn bản đang áp dụng là "
                f"{last.doc_num or last.doc_id}."
            )
    else:
        # Có cạnh bãi bỏ/thay thế mà pipeline không suy ra `superseded` (văn bản tác động nằm ngoài
        # kho, chưa có hiệu lực, hoặc chính nó cũng đã chết): nói ra để Agent không bỏ sót
        killers = [*result.repealed_by, *result.replaced_by]
        if killers:
            listed = ", ".join(
                f"{r.doc_num or r.doc_id} ({r.label}{'' if r.in_corpus else ', ngoài kho'})"
                for r in killers
            )
            parts.append(
                f"Có văn bản bãi bỏ hoặc thay thế: {listed}; kiểm hiệu lực của văn bản đó trước "
                "khi dùng văn bản này."
            )
    if doc.validity_conflict:
        # Ghi chú đã đổi id thành số hiệu (`DocumentInfo.from_row`)
        conflict_note = result.document.validity_conflict_note if result.document else None
        parts.append(
            f"CHÚ Ý: dữ liệu hiệu lực của nguồn mâu thuẫn ({conflict_note}); "
            "nêu rõ với người dùng, không tự kết luận."
        )
    if doc.validity_hint:
        parts.append(f"CẦN KIỂM: {doc.validity_hint}.")
    return " ".join(parts)
