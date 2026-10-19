"""Tool tìm kiếm pháp luật lao động bằng hybrid retrieval và rerank."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from lawrag.processing.abbreviations import expand_query
from lawrag.retrieval.filters import RetrievalFilters
from lawrag.tools.base import Passage, ToolContext


class SearchLegalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=2, description="Câu hỏi hoặc nội dung pháp lý cần tìm.")
    filters: RetrievalFilters = Field(
        default_factory=RetrievalFilters,
        description="Bộ lọc hiệu lực, loại văn bản, số hiệu, lĩnh vực và cấp chunk.",
    )
    top_k: int = Field(default=8, ge=1, le=30, description="Số đoạn tối đa cần trả về.")


class SearchLegalResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    expanded_query: str
    passages: list[Passage] = Field(default_factory=list)
    hidden_doc_nums: list[str] = Field(default_factory=list)
    message: str = ""


def search_legal(ctx: ToolContext, params: SearchLegalInput) -> SearchLegalResult:
    """Tìm hybrid, mở rộng viết tắt lao động và cảnh báo số hiệu bị lọc hiệu lực."""
    retriever = ctx.require_retriever()
    expanded = expand_query(params.query)
    hits = retriever.search(expanded, filters=params.filters, keep=params.top_k)
    hidden = list(retriever.last_hidden_doc_nums)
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
        expanded_query=expanded,
        passages=[Passage.from_hit(hit) for hit in hits],
        hidden_doc_nums=hidden,
        message=message,
    )
