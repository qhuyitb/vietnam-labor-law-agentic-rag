"""Kiểm tra số hiệu có trên vbpl.vn hay đã có trong kho nội bộ hay chưa."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from lawrag.tools.base import DocumentInfo, ToolContext
from lawrag.tools.refs import parse_ref
from lawrag.tools.resolve import resolve_document
from lawrag.vbpl.lookup import (
    LookupUnavailableError,
    SourceDocument,
    find_by_number,
    find_by_title,
)


class CheckSourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str = Field(
        min_length=2,
        description="Số hiệu đầy đủ hoặc tên văn bản cần kiểm tra trên vbpl.vn.",
    )


class CheckSourceResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["in_corpus", "exists_not_loaded", "not_found", "unavailable"]
    ref: str
    document: DocumentInfo | None = None
    source: SourceDocument | None = None
    message: str


def check_source(ctx: ToolContext, params: CheckSourceInput) -> CheckSourceResult:
    """Chỉ tra metadata nguồn; không tải nội dung và không nạp văn bản vào kho."""
    parsed = parse_ref(params.ref)

    if ctx.engine is not None:
        with Session(ctx.engine) as session:
            resolved = resolve_document(ctx, session, params.ref, parsed)
            if resolved.document is not None:
                return CheckSourceResult(
                    status="in_corpus",
                    ref=params.ref,
                    document=DocumentInfo.from_row(resolved.document),
                    message="văn bản đã có trong kho; dùng get_document để tra nội dung",
                )

    try:
        source = (
            find_by_number(params.ref, client=ctx.gateway)
            if parsed.doc_num is not None
            else find_by_title(params.ref, client=ctx.gateway)
        )
    except LookupUnavailableError as exc:
        return CheckSourceResult(
            status="unavailable",
            ref=params.ref,
            message=f"chưa kiểm tra được vbpl.vn: {exc}",
        )

    if source is None:
        return CheckSourceResult(
            status="not_found",
            ref=params.ref,
            message=(
                f"không tìm thấy {'số hiệu khớp chính xác' if parsed.doc_num else 'tên khớp'} "
                f"trên vbpl.vn: {params.ref}"
            ),
        )
    return CheckSourceResult(
        status="exists_not_loaded",
        ref=params.ref,
        source=source,
        message="văn bản tồn tại trên vbpl.vn nhưng chưa có trong kho; không tải hoặc nạp tự động",
    )
