"""Tool hybrid `search_legal`: sparse + dense, RRF và rerank rồi trả các Passage có thể trích dẫn."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from lawrag.retrieval.filters import RetrievalFilters
from lawrag.tools.base import Passage, ToolContext


class SearchLegalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, description="Câu hỏi hoặc nội dung pháp lý cần tìm.")
    filters: RetrievalFilters = Field(
        default_factory=RetrievalFilters,
        description="Bộ lọc hiệu lực, loại văn bản, văn bản và lĩnh vực.",
    )
    top_k: int = Field(default=8, ge=1, le=30, description="Số đoạn tối đa trả về.")


class SearchLegalResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    passages: list[Passage] = Field(default_factory=list)
    hidden_doc_nums: list[str] = Field(default_factory=list)
    message: str = ""


def search_legal(ctx: ToolContext, params: SearchLegalInput) -> SearchLegalResult:
    """Tìm hybrid qua Retriever; chỉ trả đoạn đã qua bộ lọc và rerank."""
    retriever = ctx.require_retriever()
    hits = retriever.search(params.query, filters=params.filters, keep=params.top_k)
    hidden = list(retriever.last_hidden_doc_nums)
    message = ""
    if hidden:
        message = (
            "Không có kết quả còn dùng được cho số hiệu được hỏi: "
            + ", ".join(hidden)
            + ". Hãy kiểm tra bằng get_document_status trước khi viện dẫn."
        )
    return SearchLegalResult(
        query=params.query,
        passages=[Passage.from_hit(hit) for hit in hits],
        hidden_doc_nums=hidden,
        message=message,
    )
