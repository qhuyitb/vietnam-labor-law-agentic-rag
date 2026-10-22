"""Tool theo các cạnh quan hệ văn bản đã nạp, không tự suy diễn quan hệ mới."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from lawrag.tools.base import DocumentInfo, ToolContext
from lawrag.tools.refs import parse_ref
from lawrag.tools.resolve import RelatedDoc, related_docs, resolve_document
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
        missing = sum(not item.in_corpus for item in related)
        message = f"{len(related)}/{total} văn bản liên quan"
        if truncated:
            message += ", đã cắt theo giới hạn"
        if missing:
            message += f", {missing} chưa nạp vào kho (chỉ có id và link nguồn)"
        return GetRelatedDocumentsResult(
            found=True,
            document=DocumentInfo.from_row(resolution.document),
            related=related,
            total=total,
            truncated=truncated,
            message=message,
        )
