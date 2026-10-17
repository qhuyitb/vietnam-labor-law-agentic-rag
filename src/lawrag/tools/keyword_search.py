"""Tool sparse `keyword_search`, ưu tiên khớp thuật ngữ, số hiệu và số Điều chính xác."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from lawrag.retrieval.filters import RetrievalFilters
from lawrag.tools.base import Passage, ToolContext


class KeywordSearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, description="Thuật ngữ, số hiệu hoặc số Điều cần tìm.")
    top_k: int = Field(default=8, ge=1, le=30, description="Số đoạn tối đa trả về.")
    filters: RetrievalFilters = Field(
        default_factory=RetrievalFilters,
        description="Bộ lọc hiệu lực và phạm vi.",
    )


class KeywordSearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    passages: list[Passage] = Field(default_factory=list)
    hidden_doc_nums: list[str] = Field(default_factory=list)
    message: str = ""


def keyword_search(ctx: ToolContext, params: KeywordSearchInput) -> KeywordSearchResult:
    """Tìm sparse thuần; kết quả không qua dense search hoặc reranker."""
    retriever = ctx.require_retriever()
    hits = retriever.keyword_only(params.query, filters=params.filters, top_k=params.top_k)
    hidden = list(retriever.last_hidden_doc_nums)
    message = ""
    if hidden:
        message = (
            "Số hiệu được hỏi không có đoạn còn dùng được trong kết quả: "
            + ", ".join(hidden)
            + ". Hãy kiểm tra trạng thái bằng get_document_status trước khi viện dẫn."
        )
    return KeywordSearchResult(
        query=params.query,
        passages=[Passage.from_hit(hit) for hit in hits],
        hidden_doc_nums=hidden,
        message=message,
    )
