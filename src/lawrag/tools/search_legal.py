"""Tool tìm ứng viên hybrid pháp lý lao động để node rerank chấm một lần."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from lawrag.retrieval.filters import ToolFilters
from lawrag.tools.base import Passage, ToolContext


class SearchLegalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=2, description="Câu hỏi hoặc nội dung pháp lý cần tìm.")
    filters: ToolFilters = Field(
        default_factory=ToolFilters,
        description="Bộ lọc hiệu lực, loại văn bản, số hiệu và cấp chunk. Không chứa top_k.",
    )
    top_k: int = Field(default=10, ge=1, le=30, description="Số ứng viên hybrid tối đa cần trả về.")


class SearchLegalResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    expanded_query: str
    passages: list[Passage] = Field(default_factory=list)
    hidden_doc_nums: list[str] = Field(default_factory=list)
    message: str = ""


def search_legal(ctx: ToolContext, params: SearchLegalInput) -> SearchLegalResult:
    """Tìm ứng viên hybrid, mở rộng viết tắt lao động và cảnh báo số hiệu bị lọc hiệu lực."""
    retriever = ctx.require_retriever()
    result = retriever.hybrid_candidates(
        params.query, filters=params.filters.to_retrieval(), top_k=params.top_k
    )
    hits = result.hits
    hidden = result.hidden_doc_nums
    if hidden:
        message = (
            "Không có kết quả còn dùng được cho số hiệu được hỏi: "
            + ", ".join(hidden)
            + ". Hãy kiểm tra trạng thái bằng get_document_status trước khi viện dẫn."
        )
    elif not hits:
        message = "Không tìm thấy đoạn phù hợp; thử diễn đạt lại hoặc dùng keyword_search."
    else:
        message = ""
    return SearchLegalResult(
        query=params.query,
        expanded_query=result.expanded_query,
        passages=[Passage.from_hit(hit) for hit in hits],
        hidden_doc_nums=hidden,
        message=message,
    )
