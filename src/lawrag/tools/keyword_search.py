"""Tool `keyword_search`: chỉ nhánh từ khóa (sparse BGE-M3), có nhận biết số hiệu và số Điều.

Dùng khi cần khớp chính xác: câu hỏi nhắc "Nghị định 145/2020/NĐ-CP" hay "Điều 98" thì số hiệu
thành bộ lọc cứng, số Điều được đẩy lên đầu (xem `retrieval/keyword.py`). Không rerank.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from lawrag.retrieval.filters import RetrievalFilters
from lawrag.tools.base import Passage, ToolContext
from lawrag.tools.search_legal import SearchResult


class KeywordSearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=2, description="từ khóa, số hiệu hoặc số Điều cần khớp chính xác")
    validity: Literal["in_force", "all"] = "in_force"
    as_of: date | None = Field(default=None, description="ngày áp dụng YYYY-MM-DD, nếu có")
    top_k: int = Field(default=8, ge=1, le=20)


def keyword_search(ctx: ToolContext, inp: KeywordSearchInput) -> SearchResult:
    retriever = ctx.require_retriever()
    filters = RetrievalFilters(validity=inp.validity, domain=ctx.settings.domain, as_of=inp.as_of)
    hits = retriever.sparse_only(inp.query, filters=filters)[: inp.top_k]
    passages = [Passage.from_hit(h) for h in hits]
    message = None if passages else "không có đoạn nào chứa từ khóa này; thử search_legal"
    return SearchResult(
        query=inp.query, expanded_query=inp.query, passages=passages, message=message
    )
