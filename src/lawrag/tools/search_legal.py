"""Tool tìm ứng viên hybrid pháp lý lao động để node rerank chấm một lần.

Tìm có chỉ định văn bản (`doc_nums`, `doc_ids`, `doc_types`) mà ra 0 đoạn thì tìm lại một lần không
có phần chỉ định đó và nói rõ trong `message` (`relaxed_filters`), vì mô hình hay đoán số hiệu từ trí
nhớ; lượt tìm lại không tốn thêm ngân sách gọi tool.
"""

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
    relaxed_filters: list[str] = Field(default_factory=list)
    message: str = ""


def relaxed_message(dropped: list[str]) -> str:
    """Lời báo cho mô hình khi tool đã bỏ bộ lọc chỉ định văn bản để tìm lại."""
    return (
        f"Bộ lọc {', '.join(dropped)} không cho đoạn nào nên đã tìm lại không có các bộ lọc đó. "
        "Không đoán số hiệu: lấy số hiệu từ các đoạn dưới đây hoặc từ get_related_documents."
    )


def search_legal(ctx: ToolContext, params: SearchLegalInput) -> SearchLegalResult:
    """Tìm ứng viên hybrid, mở rộng viết tắt lao động và cảnh báo số hiệu bị lọc hiệu lực."""
    retriever = ctx.require_retriever()
    result = retriever.hybrid_candidates(
        params.query, filters=params.filters.to_retrieval(), top_k=params.top_k
    )
    hidden = list(result.hidden_doc_nums)
    dropped: list[str] = []
    if not result.hits:
        relaxed, dropped = params.filters.relaxed()
        if dropped:
            result = retriever.hybrid_candidates(
                params.query, filters=relaxed.to_retrieval(), top_k=params.top_k
            )
            hidden = list(dict.fromkeys([*hidden, *result.hidden_doc_nums]))
    hits = result.hits
    messages = [relaxed_message(dropped)] if dropped else []
    if hidden:
        messages.append(
            "Không có kết quả còn dùng được cho số hiệu được hỏi: "
            + ", ".join(hidden)
            + ". Hãy kiểm tra trạng thái bằng get_document_status trước khi viện dẫn."
        )
    elif not hits:
        messages.append("Không tìm thấy đoạn phù hợp; thử diễn đạt lại hoặc dùng keyword_search.")
    return SearchLegalResult(
        query=params.query,
        expanded_query=result.expanded_query,
        passages=[Passage.from_hit(hit) for hit in hits],
        hidden_doc_nums=hidden,
        relaxed_filters=dropped,
        message=" ".join(messages),
    )
