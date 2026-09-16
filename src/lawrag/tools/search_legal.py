"""Tool `search_legal`: hybrid (dense + sparse, RRF) + rerank + lọc metadata. Mặc định cho phần lớn câu hỏi.

Trước khi tìm, truy vấn được nối thêm dạng đầy đủ của từ viết tắt lao động ("BHXH" -> "bảo hiểm
xã hội") bằng `processing/abbreviations.py`, vì embedding và sparse đều khớp tốt hơn trên chữ đầy
đủ mà văn bản luật dùng.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from lawrag.processing.abbreviations import expand_query
from lawrag.retrieval.filters import RetrievalFilters
from lawrag.tools.base import Passage, ToolContext


class SearchLegalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=2, description="câu hỏi hoặc cụm từ cần tìm, tiếng Việt")
    validity: Literal["in_force", "all"] = Field(
        default="in_force",
        description="in_force: chỉ điều khoản còn hiệu lực (mặc định); all: cả đã hết hiệu lực, "
        "dùng cho câu hỏi về thời điểm áp dụng trong quá khứ",
    )
    doc_types: list[str] | None = Field(
        default=None, description="giới hạn loại văn bản, ví dụ ['Luật', 'Nghị định']"
    )
    doc_nums: list[str] | None = Field(
        default=None, description="giới hạn trong các số hiệu, ví dụ ['45/2019/QH14']"
    )
    as_of: date | None = Field(
        default=None,
        description="ngày áp dụng (YYYY-MM-DD) khi câu hỏi hỏi quy định tại một thời điểm; đặt thì "
        "chỉ lấy văn bản có hiệu lực vào ngày đó, bỏ qua validity",
    )
    top_k: int = Field(default=8, ge=1, le=20, description="số đoạn trả về")


class SearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    expanded_query: str
    passages: list[Passage]
    message: str | None = None


def search_legal(ctx: ToolContext, inp: SearchLegalInput) -> SearchResult:
    retriever = ctx.require_retriever()
    expanded = expand_query(inp.query)
    filters = RetrievalFilters(
        validity=inp.validity,
        doc_types=inp.doc_types,
        doc_nums=inp.doc_nums,
        domain=ctx.settings.domain,
        as_of=inp.as_of,
    )
    hits = retriever.search(expanded, filters=filters)[: inp.top_k]
    passages = [Passage.from_hit(h) for h in hits]
    message = None
    if not passages:
        message = (
            "không tìm thấy đoạn nào khớp; thử đổi cách diễn đạt, bỏ bớt bộ lọc, hoặc dùng "
            "keyword_search nếu câu hỏi có số hiệu / thuật ngữ chính xác"
        )
    return SearchResult(
        query=inp.query, expanded_query=expanded, passages=passages, message=message
    )
