"""Tool `check_source`: văn bản người dùng nhắc có tồn tại trên vbpl.vn không, và kho đã nạp chưa.

**Chỉ gọi khi `get_document` không thấy.** Đây là tool duy nhất chạm mạng lúc chạy, và nó chỉ hỏi
`POST /doc/all` với từ khóa rồi trả về link; **không tải, không nạp** văn bản (CLAUDE.md, quyết
định đã chốt). Bốn kết quả:

- `in_corpus`: kho có, không gọi mạng — Agent nên gọi lại `get_document`;
- `exists_not_loaded`: vbpl.vn có nhưng kho chưa nạp, kèm link để trả lời và để ghi hàng đợi
  leo thang với lý do `missing_document`;
- `not_found`: không thấy trên vbpl.vn;
- `unavailable`: không có gateway hoặc gateway lỗi; câu trả lời phải nói rõ chưa kiểm được.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from lawrag.processing.chunker import VBPL_URL
from lawrag.processing.definitions import normalize_term
from lawrag.retrieval.keyword import DOC_NUM_RE
from lawrag.tools.base import ToolContext
from lawrag.tools.documents import DocumentInfo, resolve_document
from lawrag.vbpl.client import GatewayError

MAX_MATCHES = 5
PAGE_SIZE = 20


class CheckSourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str = Field(min_length=2, description="số hiệu hoặc tên văn bản người dùng nhắc tới")


class SourceMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    title: str
    doc_num: str | None = None
    url: str


class CheckSourceResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["in_corpus", "exists_not_loaded", "not_found", "unavailable"]
    ref: str
    document: DocumentInfo | None = None
    matches: list[SourceMatch] = Field(default_factory=list)
    message: str


def _matches(items: list[dict], ref: str) -> list[SourceMatch]:
    """Lọc kết quả gateway: có số hiệu thì phải chứa đúng số hiệu, không thì tên chứa chuỗi."""
    wanted_num = DOC_NUM_RE.search(ref.upper())
    needle = normalize_term(ref)
    out: list[SourceMatch] = []
    for item in items:
        doc_id = str(item.get("id") or "")
        title = str(item.get("title") or "")
        doc_num = item.get("docNum")
        haystack = normalize_term(f"{title} {doc_num or ''}")
        if wanted_num:
            if normalize_term(wanted_num.group(1)) not in haystack:
                continue
        elif needle not in haystack:
            continue
        if doc_id:
            out.append(
                SourceMatch(
                    doc_id=doc_id, title=title, doc_num=doc_num, url=VBPL_URL.format(doc_id=doc_id)
                )
            )
        if len(out) >= MAX_MATCHES:
            break
    return out


def check_source(ctx: ToolContext, inp: CheckSourceInput) -> CheckSourceResult:
    # 1. Kho có thì không hỏi mạng
    if ctx.session_factory is not None:
        with ctx.session() as session:
            doc, _ = resolve_document(session, inp.ref)
            if doc is not None:
                return CheckSourceResult(
                    status="in_corpus",
                    ref=inp.ref,
                    document=DocumentInfo.from_row(doc),
                    message="văn bản đã có trong kho; gọi get_document",
                )

    # 2. Hỏi vbpl.vn
    if ctx.gateway is None:
        return CheckSourceResult(
            status="unavailable", ref=inp.ref, message="không có kết nối tới vbpl.vn để kiểm tra"
        )
    try:
        listing = ctx.gateway.list_documents(keyword=inp.ref, page_size=PAGE_SIZE)
    except GatewayError as exc:
        return CheckSourceResult(
            status="unavailable", ref=inp.ref, message=f"vbpl.vn không trả lời: {exc}"
        )

    matches = _matches(list(listing.get("items") or []), inp.ref)
    if not matches:
        return CheckSourceResult(
            status="not_found",
            ref=inp.ref,
            message=f"không thấy văn bản khớp {inp.ref!r} trên vbpl.vn",
        )
    return CheckSourceResult(
        status="exists_not_loaded",
        ref=inp.ref,
        matches=matches,
        message="văn bản tồn tại trên vbpl.vn nhưng kho chưa nạp; trả lời kèm link và ghi hàng đợi leo thang",
    )
