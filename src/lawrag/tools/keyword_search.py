"""Tool sparse search cho số hiệu, số Điều và thuật ngữ cần khớp chính xác."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from lawrag.retrieval.filters import ToolFilters
from lawrag.tools.base import Passage, ToolContext


class KeywordSearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=2, description="Từ khóa, số hiệu hoặc số Điều cần tìm.")
    filters: ToolFilters = Field(
        default_factory=ToolFilters,
        description="Bộ lọc hiệu lực và phạm vi tìm kiếm. Không chứa top_k.",
    )
    top_k: int = Field(default=8, ge=1, le=30, description="Số đoạn tối đa cần trả về.")


class KeywordSearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    passages: list[Passage] = Field(default_factory=list)
    hidden_doc_nums: list[str] = Field(default_factory=list)
    message: str = ""


def keyword_search(ctx: ToolContext, params: KeywordSearchInput) -> KeywordSearchResult:
    """Tìm sparse không rerank; giữ nhận diện số hiệu và cảnh báo hiệu lực."""
    retriever = ctx.require_retriever()
    result = retriever.keyword_only(
        params.query, filters=params.filters.to_retrieval(), top_k=params.top_k
    )
    hits = result.hits
    hidden = result.hidden_doc_nums
    if hidden:
        message = (
            "Số hiệu được hỏi không có đoạn còn dùng được trong kết quả: "
            + ", ".join(hidden)
            + ". Hãy kiểm tra trạng thái bằng get_document_status trước khi viện dẫn."
        )
    elif not hits:
        message = "Không có đoạn khớp từ khóa; thử search_legal."
    else:
        message = ""
    return KeywordSearchResult(
        query=params.query,
        passages=[Passage.from_hit(hit) for hit in hits],
        hidden_doc_nums=hidden,
        message=message,
    )
