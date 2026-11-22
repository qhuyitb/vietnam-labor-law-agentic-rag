"""Tra cứu dùng chung cho các tool đọc PostgreSQL: chọn văn bản từ `ref`, và đọc cạnh quan hệ.

`resolve_document` gom cách phân giải `ref` của mọi tool tra cứu (`get_document`,
`get_document_status`, `get_related_documents`), để cùng một chữ người dùng gõ luôn ra cùng một văn
bản ở mọi tool. Thứ tự chắc chắn giảm dần: id văn bản, số hiệu đủ, số hiệu thiếu ký hiệu, tên.

`related_docs` đọc bảng `doc_relations`. Cạnh đã chuẩn hóa: văn bản tác động luôn là `source`, nên
"văn bản bị ai thay thế" là cạnh chiều vào (`target` là văn bản đang xét).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from lawrag.docnum import VBPL_DOCUMENT_URL
from lawrag.storage.models import DocRelation, Document, ExternalDocument
from lawrag.tools.base import DocumentInfo, ToolContext
from lawrag.tools.refs import (
    ARTICLE_RE,
    CLAUSE_RE,
    ParsedRef,
    doc_num_prefix,
    expand_abbreviations,
)
from lawrag.vbpl.vocab import GUIDANCE_CODE, VALIDITY_CODES

MAX_CANDIDATES = 5

# Chữ đệm giữa số Điều và tên văn bản: "Điều 25 của Bộ luật Lao động", "theo Nghị định ..."
_LEADING_FILLER_RE = re.compile(r"^(?:(?:của|theo|tại|trong|thuộc)\s+)+", re.IGNORECASE)
# "Bộ luật Lao động năm 2019": tên trong kho không có "năm", năm dùng để lọc ứng viên
_YEAR_RE = re.compile(r"\bnăm\s+(\d{4})\b", re.IGNORECASE)


@dataclass
class Resolution:
    """Kết quả chọn văn bản: đúng một văn bản, hoặc danh sách ứng viên, hoặc không có gì."""

    document: Document | None = None
    candidates: list[DocumentInfo] = field(default_factory=list)
    total_candidates: int = 0
    note: str = ""
    ref: str = ""

    @property
    def message(self) -> str:
        """Thông báo cho Agent khi chưa chọn được văn bản."""
        if self.candidates:
            more = (
                f" (hiện {len(self.candidates)}/{self.total_candidates})"
                if self.total_candidates > len(self.candidates)
                else ""
            )
            return (
                f"{self.note} Nhiều văn bản khớp{more}; chọn một rồi gọi lại với doc_id hoặc số "
                "hiệu đầy đủ."
            ).strip()
        return (
            f"Kho không có văn bản khớp '{self.ref}'. Nếu đang tìm theo nội dung hoặc chỉ nhớ tên "
            "gần đúng thì dùng search_legal; chỉ gọi check_source khi có số hiệu đủ mà kho không có."
        )


def resolve_document(
    ctx: ToolContext,
    session: Session,
    ref: str,
    parsed: ParsedRef,
    *,
    allow_title_substring: bool = True,
) -> Resolution:
    """Chọn văn bản cho `ref` (id nội bộ cấp văn bản đã được người gọi xử lý trước nếu cần).

    `allow_title_substring=False` bỏ đường lùi "tên chỉ chứa `ref`": chỉ nhận tên trùng hoặc bắt đầu
    bằng `ref`. `check_source` dùng cờ này để không coi văn bản chỉ nhắc tới tên là chính văn bản.
    """
    ref = unicodedata.normalize("NFC", ref or "").strip()
    if parsed.internal_id and ":" not in parsed.internal_id:
        doc = session.get(Document, parsed.internal_id)
        return Resolution(document=doc, ref=ref)

    doc_ids, note = _match(ctx, session, ref, parsed, allow_title_substring=allow_title_substring)
    if len(doc_ids) == 1:
        return Resolution(document=session.get(Document, doc_ids[0]), note=note, ref=ref)
    if not doc_ids:
        return Resolution(ref=ref)
    docs = sorted(
        (
            DocumentInfo.from_row(d)
            for d in session.scalars(select(Document).where(Document.doc_id.in_(doc_ids)))
        ),
        key=lambda d: (not d.is_live, d.title),
    )
    return Resolution(
        candidates=docs[:MAX_CANDIDATES], total_candidates=len(docs), note=note, ref=ref
    )


def _match(
    ctx: ToolContext,
    session: Session,
    ref: str,
    parsed: ParsedRef,
    *,
    allow_title_substring: bool = True,
) -> tuple[list[str], str]:
    """Theo tên: chỉ một văn bản **còn hiệu lực** có tên bắt đầu bằng `ref` thì chọn nó, vì người
    hỏi "Bộ luật Lao động" muốn bản đang áp dụng; các bản cũ cùng tên được nêu trong ghi chú."""
    if parsed.doc_num:
        ids = ctx.doc_ids_for(parsed.doc_num)
        if ids:
            return ids, ""
        # Số hiệu đủ gõ lệch phần ký hiệu ("145/2020/NĐ"): lùi về "số/năm" và nói rõ đã lùi
        prefix = doc_num_prefix(parsed.doc_num)
        ids = [d for ids in ctx.doc_nums_starting(prefix).values() for d in ids]
        note = f"Không có số hiệu {parsed.doc_num}; khớp theo {prefix}." if ids else ""
        return ids, note
    if parsed.partial_doc_num:
        ids = [d for ids in ctx.doc_nums_starting(parsed.partial_doc_num).values() for d in ids]
        return ids, ""
    # Tên có thể kèm "Khoản 2 Điều 25 của ..." do người dùng gõ liền; phần đó không thuộc tên văn bản
    name = CLAUSE_RE.sub("", ARTICLE_RE.sub("", ref)).strip(" ,.;:-")
    name = expand_abbreviations(_LEADING_FILLER_RE.sub("", name))
    year = _YEAR_RE.search(name)
    name = _YEAR_RE.sub("", name).strip(" ,.;:-")
    prefix, contains = ctx.doc_ids_by_title(name)
    if year:
        prefix = _issued_in(session, prefix, year.group(1))
        contains = _issued_in(session, contains, year.group(1))
    if not prefix:
        return (contains if allow_title_substring else []), ""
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


def _issued_in(session: Session, doc_ids: list[str], year: str) -> list[str]:
    """Giữ văn bản có năm trong số hiệu hoặc ngày ban hành bằng `year`."""
    if not doc_ids:
        return []
    rows = session.execute(
        select(Document.doc_id, Document.doc_num, Document.issue_date).where(
            Document.doc_id.in_(doc_ids)
        )
    )
    keep = {
        doc_id
        for doc_id, doc_num, issued in rows
        if f"/{year}/" in f"{doc_num or ''}/" or (issued and str(issued.year) == year)
    }
    return [d for d in doc_ids if d in keep]


class RelatedDoc(BaseModel):
    """Một văn bản ở đầu kia của cạnh quan hệ.

    Văn bản ngoài kho có id, link vbpl.vn, và tên, số hiệu lấy từ `/diagram` khi có
    (`external_documents`); không có hiệu lực hay ngày vì kho không tải văn bản đó.
    """

    model_config = ConfigDict(extra="forbid")

    doc_id: str
    reference_type: int
    label: str
    in_corpus: bool
    doc_num: str | None = None
    title: str | None = None
    doc_type: str | None = None
    eff_effect: str | None = None
    eff_from: str | None = None
    source_url: str
    direction: Literal["in", "out"] = "in"


def external_names(session: Session, doc_ids: list[str]) -> dict[str, ExternalDocument]:
    """Tên và số hiệu của văn bản ngoài kho, theo id; id không có tên thì không có trong kết quả."""
    if not doc_ids:
        return {}
    stmt = select(ExternalDocument).where(ExternalDocument.doc_id.in_(doc_ids))
    return {e.doc_id: e for e in session.scalars(stmt)}


# Cạnh "Căn cứ ban hành" (mã 3) chiều vào: nguồn ghi văn bản lấy văn bản này làm căn cứ. Nguồn thiếu
# cạnh mã 9 cho nhiều văn bản hướng dẫn: 145/2020/NĐ-CP, nghị định hướng dẫn chính của Bộ luật Lao động,
# chỉ có mã 3 tới BLLĐ (buổi đo 01/11), nên tra văn bản hướng dẫn chỉ bằng mã 9 bỏ sót nó.
BASIS_CODE = 3
_GUIDANCE_TITLE_RE = re.compile(r"quy định chi tiết|hướng dẫn")
INFERRED_GUIDANCE_LABEL = (
    "Văn bản quy định chi tiết, hướng dẫn thi hành (suy ra từ căn cứ ban hành và tên văn bản)"
)


def _norm_title(text: str | None) -> str:
    return " ".join(unicodedata.normalize("NFC", text or "").casefold().split())


def _short_name(doc: Document) -> str | None:
    """Tên ngắn của Luật/Bộ luật để nhận ra trong tên văn bản khác ("bộ luật lao động"); None nếu
    không phải luật (tên nghị định, thông tư quá chung, nhận bằng số hiệu)."""
    name = _norm_title(doc.title).split(" số ")[0].strip()
    return name if name.startswith(("luật ", "bộ luật ")) and len(name) > len("luật ") else None


def _names_target(source: Document, target: Document) -> bool:
    title = _norm_title(source.title)
    if not _GUIDANCE_TITLE_RE.search(title):
        return False
    if target.doc_num and _norm_title(target.doc_num) in title:
        return True
    name = _short_name(target)
    return bool(name and name in title)


def inferred_guidance_edges(session: Session, doc_id: str) -> list[DocRelation]:
    """Cạnh mã 3 chiều vào mà văn bản nguồn (có trong kho) là văn bản hướng dẫn chính văn bản này.

    Điều kiện: tên văn bản nguồn có "quy định chi tiết" hoặc "hướng dẫn", và nêu văn bản đích theo số
    hiệu hoặc tên luật. Văn bản chỉ lấy văn bản này làm căn cứ mà hướng dẫn văn bản khác (tên nêu
    văn bản khác) không tính. Văn bản đã có cạnh mã 9 thì không lặp lại.
    """
    target = session.get(Document, doc_id)
    if target is None:
        return []
    guided = set(
        session.scalars(
            select(DocRelation.source_doc_id).where(
                DocRelation.target_doc_id == doc_id, DocRelation.reference_type == GUIDANCE_CODE
            )
        )
    )
    edges = list(
        session.scalars(
            select(DocRelation)
            .where(DocRelation.target_doc_id == doc_id, DocRelation.reference_type == BASIS_CODE)
            .order_by(DocRelation.id)
        )
    )
    sources = {
        d.doc_id: d
        for d in session.scalars(
            select(Document).where(Document.doc_id.in_([e.source_doc_id for e in edges]))
        )
    }
    return [
        e
        for e in edges
        if e.source_doc_id not in guided
        and e.source_doc_id in sources
        and _names_target(sources[e.source_doc_id], target)
    ]


def guidance_doc_ids(session: Session, doc_id: str) -> list[str]:
    """Văn bản trong kho hướng dẫn văn bản này: cạnh mã 9, rồi cạnh suy từ mã 3."""
    coded = list(
        session.scalars(
            select(DocRelation.source_doc_id)
            .join(Document, Document.doc_id == DocRelation.source_doc_id)
            .where(DocRelation.target_doc_id == doc_id, DocRelation.reference_type == GUIDANCE_CODE)
            .order_by(DocRelation.id)
        )
    )
    inferred = [e.source_doc_id for e in inferred_guidance_edges(session, doc_id)]
    return list(dict.fromkeys([*coded, *inferred]))


def related_docs(
    session: Session,
    doc_id: str,
    *,
    codes: set[int] | None = None,
    direction: Literal["in", "out", "both"] = "in",
    limit: int | None = None,
) -> tuple[list[RelatedDoc], int, bool]:
    """Trả quan hệ, tổng số trước giới hạn và cờ cho biết danh sách đã bị cắt."""
    directions: tuple[Literal["in", "out"], ...] = (
        ("in", "out") if direction == "both" else (direction,)
    )
    out: list[RelatedDoc] = []
    for current_direction in directions:
        mine = DocRelation.target_doc_id if current_direction == "in" else DocRelation.source_doc_id
        stmt = select(DocRelation).where(mine == doc_id)
        if codes:
            stmt = stmt.where(DocRelation.reference_type.in_(codes))
        edges = list(session.scalars(stmt.order_by(DocRelation.id)))
        inferred_ids: set[int] = set()
        if codes and GUIDANCE_CODE in codes and current_direction == "in":
            extra = inferred_guidance_edges(session, doc_id)
            inferred_ids = {e.id for e in extra}
            edges += extra
        other_ids = [
            edge.source_doc_id if current_direction == "in" else edge.target_doc_id
            for edge in edges
        ]
        docs = {
            d.doc_id: d
            for d in session.scalars(select(Document).where(Document.doc_id.in_(other_ids)))
        }
        externals = external_names(session, [i for i in other_ids if i not in docs])
        for edge, other_id in zip(edges, other_ids, strict=True):
            doc = docs.get(other_id)
            external = externals.get(other_id)
            out.append(
                RelatedDoc(
                    doc_id=other_id,
                    reference_type=edge.reference_type,
                    label=INFERRED_GUIDANCE_LABEL if edge.id in inferred_ids else edge.label_vi,
                    in_corpus=doc is not None,
                    doc_num=doc.doc_num if doc else (external.doc_num if external else None),
                    title=doc.title if doc else (external.name if external else None),
                    doc_type=doc.doc_type if doc else None,
                    eff_effect=doc.eff_effect if doc else None,
                    eff_from=doc.eff_from.isoformat() if doc and doc.eff_from else None,
                    source_url=(
                        doc.source_url
                        if doc and doc.source_url
                        else VBPL_DOCUMENT_URL.format(doc_id=other_id)
                    ),
                    direction=current_direction,
                )
            )
    priority_codes = set(VALIDITY_CODES) | {GUIDANCE_CODE}
    out.sort(
        key=lambda item: (
            item.reference_type not in priority_codes and item.label != INFERRED_GUIDANCE_LABEL,
            item.direction != "in",
        )
    )
    total = len(out)
    truncated = limit is not None and total > limit
    return (out[:limit] if limit is not None else out), total, truncated
