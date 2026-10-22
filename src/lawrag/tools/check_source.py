"""Kiểm tra số hiệu có trên vbpl.vn hay đã có trong kho nội bộ hay chưa."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from lawrag.storage.models import Document
from lawrag.tools.base import DocumentInfo, ToolContext
from lawrag.tools.refs import parse_ref
from lawrag.tools.resolve import resolve_document
from lawrag.vbpl.lookup import (
    LookupUnavailableError,
    SourceDocument,
    find_by_number,
    find_by_prefix,
    find_by_title,
)


class CheckSourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str = Field(
        min_length=2,
        description=(
            "Chỉ gọi sau khi get_document không thấy văn bản. Nhận số hiệu đầy đủ, số hiệu thiếu "
            "ký hiệu hoặc cụm tên; kết quả phân biệt đã có trong kho, có trên VBPL nhưng chưa nạp, "
            "không tìm thấy và nguồn tạm lỗi."
        ),
    )


class CheckSourceResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["in_corpus", "exists_not_loaded", "not_found", "unavailable"]
    ref: str
    document: DocumentInfo | None = None
    candidates: list[DocumentInfo] = Field(default_factory=list)
    matches: list[SourceDocument] = Field(default_factory=list)
    message: str


def check_source(ctx: ToolContext, params: CheckSourceInput) -> CheckSourceResult:
    """Chỉ gọi sau khi `get_document` không thấy văn bản trong kho.

    Trả `in_corpus`, `exists_not_loaded`, `not_found` hoặc `unavailable`; chỉ tra metadata và link,
    tuyệt đối không tải nội dung hay nạp văn bản.
    """
    parsed = parse_ref(params.ref)

    with Session(ctx.require_engine()) as session:
        if parsed.doc_num:
            # Số hiệu đầy đủ phải khớp chính xác; không dùng đường lùi số/năm của resolve_document.
            doc_ids = ctx.doc_ids_for(parsed.doc_num)
            docs = (
                list(session.scalars(select(Document).where(Document.doc_id.in_(doc_ids))))
                if doc_ids
                else []
            )
            if docs:
                documents = [DocumentInfo.from_row(doc) for doc in docs]
                if len(documents) == 1:
                    return CheckSourceResult(
                        status="in_corpus",
                        ref=params.ref,
                        document=documents[0],
                        message="văn bản đã có trong kho; dùng get_document để tra nội dung",
                    )
                return CheckSourceResult(
                    status="in_corpus",
                    ref=params.ref,
                    candidates=documents,
                    message=f"có {len(documents)} văn bản cùng số hiệu trong kho; cần chọn văn bản",
                )
        else:
            # Tên chỉ cần được văn bản khác nhắc tới thì không đủ để kết luận "đã có trong kho";
            # chỉ nhận tên trùng hoặc bắt đầu bằng ref, còn lại để gateway quyết định.
            resolved = resolve_document(
                ctx, session, params.ref, parsed, allow_title_substring=False
            )
            if resolved.document is not None:
                return CheckSourceResult(
                    status="in_corpus",
                    ref=params.ref,
                    document=DocumentInfo.from_row(resolved.document),
                    message="văn bản đã có trong kho; dùng get_document để tra nội dung",
                )
            if resolved.candidates:
                return CheckSourceResult(
                    status="in_corpus",
                    ref=params.ref,
                    candidates=resolved.candidates,
                    message=(
                        f"có {resolved.total_candidates} văn bản khớp trong kho; "
                        "chọn một văn bản rồi gọi lại"
                    ),
                )

    if ctx.gateway is None:
        return CheckSourceResult(
            status="unavailable",
            ref=params.ref,
            message="chưa cấu hình gateway VBPL nên không thể kiểm tra nguồn",
        )

    try:
        if parsed.doc_num is not None:
            matches = find_by_number(params.ref, client=ctx.gateway)
        elif parsed.partial_doc_num is not None:
            matches = find_by_prefix(params.ref, client=ctx.gateway)
        else:
            matches = find_by_title(params.ref, client=ctx.gateway)
    except LookupUnavailableError as exc:
        return CheckSourceResult(
            status="unavailable",
            ref=params.ref,
            message=f"chưa kiểm tra được vbpl.vn: {exc}",
        )

    if not matches:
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
        matches=matches,
        message=(
            f"tìm thấy {len(matches)} kết quả trên vbpl.vn nhưng chưa có trong kho; "
            "cần ghi vào hàng đợi leo thang (reason=missing_document); tool không tự ghi và "
            "không tải hoặc nạp văn bản"
        ),
    )
