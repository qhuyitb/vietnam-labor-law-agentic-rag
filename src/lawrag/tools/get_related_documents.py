"""Tool theo các cạnh quan hệ văn bản đã nạp, không tự suy diễn quan hệ mới."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from lawrag.docnum import VBPL_DOCUMENT_URL
from lawrag.storage.models import Article, Clause, Document
from lawrag.tools.base import DocumentInfo, ToolContext
from lawrag.tools.refs import parse_ref
from lawrag.tools.resolve import RelatedDoc, external_names, related_docs, resolve_document
from lawrag.vbpl.vocab import (
    CONSOLIDATION_CODE,
    GUIDANCE_CODE,
    REFERENCE_TYPES,
)

Relation = Literal[
    "guidance",
    "amendment",
    "replacement",
    "repeal",
    "suspension",
    "consolidation",
    "citation",
    "all",
]
Direction = Literal["in", "out", "both"]

_CODES_BY_LABEL = {value.label_vi: code for code, value in REFERENCE_TYPES.items()}
RELATION_CODES: dict[str, set[int] | None] = {
    "guidance": {GUIDANCE_CODE},
    "amendment": {_CODES_BY_LABEL["Văn bản được sửa đổi bổ sung"]},
    "replacement": {_CODES_BY_LABEL["Văn bản được thay thế"]},
    "repeal": {_CODES_BY_LABEL["Văn bản bị bãi bỏ"]},
    "suspension": {
        _CODES_BY_LABEL["Văn bản bị đình chỉ thi hành"],
        _CODES_BY_LABEL["Văn bản bị tạm ngưng hiệu lực"],
    },
    "consolidation": {CONSOLIDATION_CODE},
    "citation": {code for code, value in REFERENCE_TYPES.items() if value.group == "open_citation"},
    "all": None,
}


class GetRelatedDocumentsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str = Field(min_length=1, description="Số hiệu, tên văn bản hoặc doc_id.")
    relation: Relation = Field(
        default="all",
        description="Nhóm quan hệ: guidance, amendment, replacement, repeal, suspension, "
        "consolidation, citation hoặc all. Mã 2 (công bố) và 6 (đính chính) chỉ có trong all.",
    )
    direction: Direction = Field(
        default="both", description="in: cạnh đi vào văn bản; out: cạnh đi ra; both: cả hai."
    )
    limit: int = Field(default=30, ge=1, le=100)


class GetRelatedDocumentsResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    found: bool
    document: DocumentInfo | None = None
    related: list[RelatedDoc] = Field(default_factory=list)
    # Văn bản thay trực tiếp văn bản này, khi hỏi `replacement` hoặc `all`, không phụ thuộc
    # `direction`: trace q3-12 (26/10 tối) mô hình hỏi văn bản thay 90/2019 bằng `direction="out"`
    # và nhận về văn bản 90/2019 đã thay; quan hệ chỉ có trong câu chữ cũng không nằm trong `related`
    direct_replacement: RelatedDoc | None = None
    candidates: list[DocumentInfo] = Field(default_factory=list)
    total: int = 0
    truncated: bool = False
    message: str


def get_related_documents(
    ctx: ToolContext, params: GetRelatedDocumentsInput
) -> GetRelatedDocumentsResult:
    """Đọc quan hệ theo mã nguồn và chiều cạnh, báo rõ văn bản chưa có trong kho."""
    with Session(ctx.require_engine()) as session:
        parsed = parse_ref(params.ref)
        if parsed.internal_id and ":" in parsed.internal_id:
            # id Điều/Khoản (passage_id) từ tool khác: quan hệ ở cấp văn bản nên quy về văn bản chứa nó,
            # như get_document và get_document_status (lượt 26/10: q3-12 gọi với `126319:3`, q4-05 với
            # `139264:98`, đều nhận "kho không có văn bản khớp")
            clause = session.get(Clause, parsed.internal_id)
            article = clause.article if clause else session.get(Article, parsed.internal_id)
            if article is None:
                return GetRelatedDocumentsResult(
                    found=False,
                    message=f"Không có Điều/Khoản id {parsed.internal_id}; truyền số hiệu văn bản.",
                )
            parsed = parse_ref(article.doc_id)
        resolution = resolve_document(ctx, session, params.ref, parsed)
        if resolution.document is None:
            return GetRelatedDocumentsResult(
                found=False,
                candidates=resolution.candidates,
                message=resolution.message,
            )

        related, total, truncated = related_docs(
            session,
            resolution.document.doc_id,
            codes=RELATION_CODES[params.relation],
            direction=params.direction,
            limit=params.limit,
        )
        doc = resolution.document
        direct = None
        if params.relation in ("replacement", "all") and doc.replaced_directly_by_doc_id:
            direct = _direct_replacement(session, doc.replaced_directly_by_doc_id)
        missing = sum(not item.in_corpus for item in related)
        message = f"{len(related)}/{total} văn bản liên quan"
        if direct is not None:
            name = direct.doc_num or direct.doc_id
            since = f", có hiệu lực từ {direct.eff_from}" if direct.eff_from else ""
            message = f"văn bản thay thế trực tiếp: {name}{since}; {message}"
        if truncated:
            message += ", đã cắt theo giới hạn"
        if missing:
            # Trace q3-06 (26/10 tối): mô hình lấy id văn bản ngoài kho gọi get_document rồi
            # check_source, tốn hai lượt mà chỉ biết lại điều tool này đã nói
            message += (
                f", {missing} chưa nạp vào kho (chỉ có tên và số hiệu khi nguồn ghi, cùng link nguồn; "
                "get_document không đọc được nội dung các văn bản này)"
            )
        return GetRelatedDocumentsResult(
            found=True,
            document=DocumentInfo.from_row(resolution.document),
            related=related,
            direct_replacement=direct,
            total=total,
            truncated=truncated,
            message=message,
        )


def _direct_replacement(session: Session, doc_id: str) -> RelatedDoc:
    """Văn bản thay trực tiếp, cùng dạng với một phần tử của `related` (chiều vào, mã 12)."""
    doc = session.get(Document, doc_id)
    external = None if doc else external_names(session, [doc_id]).get(doc_id)
    return RelatedDoc(
        doc_id=doc_id,
        reference_type=12,
        label="Văn bản thay thế trực tiếp",
        in_corpus=doc is not None,
        doc_num=doc.doc_num if doc else (external.doc_num if external else None),
        title=doc.title if doc else (external.name if external else None),
        doc_type=doc.doc_type if doc else None,
        eff_effect=doc.eff_effect if doc else None,
        eff_from=doc.eff_from.isoformat() if doc and doc.eff_from else None,
        source_url=doc.source_url
        if doc and doc.source_url
        else VBPL_DOCUMENT_URL.format(doc_id=doc_id),
        direction="in",
    )
