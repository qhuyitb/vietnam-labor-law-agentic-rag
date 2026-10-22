"""Node `retrieve_once` của bản cơ sở: truy xuất hybrid một lần, chưa rerank.

Đi đúng đường của tool `search_legal` (`Retriever.candidates`: dense + sparse, RRF, bộ lọc hiệu lực
mặc định), ghi một `ToolCallRecord` để trace cùng dạng với graph agentic sau này.
Có thời điểm áp dụng (`as_of`) thì tìm cả văn bản hết hiệu lực để `filter_validity` lọc theo ngày.
"""

from __future__ import annotations

from typing import Any

from lawrag.agent.deps import AgentDeps
from lawrag.agent.state import State, ToolCallRecord
from lawrag.retrieval.filters import RetrievalFilters
from lawrag.tools.base import Passage


def query_of(state: State) -> str:
    """Câu đem đi truy xuất: câu độc lập nếu đã có (contextualize), không thì câu gốc."""
    return (state.get("standalone_question") or state["question"]).strip()


def retrieve_once(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Truy xuất hybrid một lần cho câu hỏi hiện tại; trả về đoạn chưa rerank, dấu vết và cảnh báo."""
    query = query_of(state)
    as_of = state.get("as_of")
    filters = RetrievalFilters(validity="all") if as_of is not None else None
    result = deps.retriever.candidates(query, filters=filters)
    passages = [Passage.from_hit(hit) for hit in result.hits]
    warnings: list[str] = []
    if result.hidden_doc_nums:
        warnings.append(
            "văn bản được hỏi bị bộ lọc hiệu lực ẩn: " + ", ".join(result.hidden_doc_nums)
        )
    if not passages:
        warnings.append("không tìm thấy đoạn nào cho câu hỏi")
    args: dict[str, Any] = {"query": query}
    if as_of is not None:
        args["as_of"] = as_of.isoformat()
    record = ToolCallRecord(
        name="search_legal",
        args=args,
        iteration=state.get("iteration", 0),
        passages=len(passages),
        summary=f"{len(passages)} ứng viên hybrid",
    )
    return {
        "retrieved": passages,
        "tool_trace": [record],
        "tool_call_count": state.get("tool_call_count", 0) + 1,
        "warnings": warnings,
    }
