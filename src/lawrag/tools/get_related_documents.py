"""Tool `get_related_documents`: đọc các cạnh văn bản đã nạp, không suy diễn thêm quan hệ."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from lawrag.tools.base import DocumentInfo, ToolContext
from lawrag.tools.refs import parse_ref
from lawrag.tools.resolve import RelatedDoc, related_docs, resolve_document
from lawrag.vbpl.vocab import REFERENCE_TYPES


class GetRelatedDocumentsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str = Field(description="Số hiệu, tên văn bản hoặc doc_id đã nhận từ tool khác.")
    relation: int | None = Field(
        default=None, description="Mã referenceType đã kiểm chứng; bỏ trống để lấy mọi quan hệ."
    )
    direction: Literal["in", "out"] = Field(
        default="in",
        description="in: văn bản tác động lên văn bản được hỏi; out: văn bản được hỏi tác động lên văn bản khác.",
    )

    @field_validator("relation")
    @classmethod
    def known_relation(cls, value: int | None) -> int | None:
        if value is not None and value not in REFERENCE_TYPES:
            raise ValueError("relation phải là mã referenceType đã kiểm chứng trong vocab.py")
        return value


class GetRelatedDocumentsResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    found: bool
    message: str = ""
    document: DocumentInfo | None = None
    candidates: list[DocumentInfo] = Field(default_factory=list)
    related: list[RelatedDoc] = Field(default_factory=list)


def get_related_documents(
    ctx: ToolContext, params: GetRelatedDocumentsInput
) -> GetRelatedDocumentsResult:
    """Phân giải văn bản giống các tool tra cứu khác rồi trả các cạnh đã lưu."""
    with Session(ctx.require_engine()) as session:
        resolution = resolve_document(ctx, session, params.ref, parse_ref(params.ref))
        if resolution.document is None:
            return GetRelatedDocumentsResult(
                found=False, message=resolution.message, candidates=resolution.candidates
            )
        doc = resolution.document
        related = related_docs(
            session,
            doc.doc_id,
            codes={params.relation} if params.relation is not None else None,
            direction=params.direction,
        )
        return GetRelatedDocumentsResult(
            found=True,
            message=resolution.note,
            document=DocumentInfo.from_row(doc),
            related=related,
        )
