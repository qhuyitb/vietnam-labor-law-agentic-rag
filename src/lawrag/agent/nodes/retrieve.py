"""Node `retrieve_once` của bản cơ sở: truy xuất hybrid một lần, chưa rerank.

Đi đúng đường của tool `search_legal` (`Retriever.candidates`: dense + sparse, RRF, bộ lọc hiệu lực
mặc định), ghi một `ToolCallRecord` để trace cùng dạng với graph agentic sau này.
Có thời điểm áp dụng (`as_of`) thì tìm cả văn bản hết hiệu lực nhưng chỉ văn bản có hiệu lực vào
ngày đó (`RetrievalFilters.as_of`, deviation #61). Graph agentic không dùng node
này mà dùng `agent_retrieve` (ReAct). `retrieve_semantic_once` là biến thể chỉ dense cho cấu hình
so sánh số 2.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from lawrag.agent.deps import AgentDeps
from lawrag.agent.state import State, ToolCallRecord
from lawrag.retrieval.filters import RetrievalFilters
from lawrag.tools.base import Passage


def query_of(state: State) -> str:
    """Câu đem đi truy xuất: câu độc lập nếu đã có (contextualize), không thì câu gốc."""
    return (state.get("standalone_question") or state["question"]).strip()


def _search(
    query: str, as_of: date | None, deps: AgentDeps, iteration: int
) -> tuple[list[Passage], ToolCallRecord, list[str]]:
    """Một lượt hybrid: đoạn chưa rerank, dấu vết, cảnh báo văn bản bị bộ lọc hiệu lực ẩn."""
    filters = RetrievalFilters(validity="all", as_of=as_of) if as_of is not None else None
    result = deps.retriever.candidates(query, filters=filters)
    passages = [Passage.from_hit(hit) for hit in result.hits]
    warnings: list[str] = []
    if result.hidden_doc_nums:
        warnings.append(
            "văn bản được hỏi bị bộ lọc hiệu lực ẩn: " + ", ".join(result.hidden_doc_nums)
        )
    args: dict[str, Any] = {"query": query}
    if as_of is not None:
        args["as_of"] = as_of.isoformat()
    record = ToolCallRecord(
        name="search_legal",
        args=args,
        iteration=iteration,
        passages=len(passages),
        passage_ids=[p.passage_id for p in passages],
        summary=f"{len(passages)} ứng viên hybrid",
    )
    return passages, record, warnings


def retrieve_once(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Truy xuất hybrid một lần cho câu hỏi hiện tại; trả về đoạn chưa rerank, dấu vết và cảnh báo."""
    passages, record, warnings = _search(
        query_of(state), state.get("as_of"), deps, state.get("iteration", 0)
    )
    if not passages:
        warnings.append("không tìm thấy đoạn nào cho câu hỏi")
    return {
        "retrieved": passages,
        "tool_trace": [record],
        "tool_call_count": state.get("tool_call_count", 0) + 1,
        "warnings": warnings,
    }


def retrieve_semantic_once(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Cấu hình so sánh số 2 (RAG chỉ semantic): tìm dense một lần, không sparse, không rerank.

    `Retriever.semantic_only` đã cắt còn `keep` (= `RERANK_KEEP`) đoạn theo điểm cosine, nên ghi thẳng
    vào `context` cho generate; graph này không có node rerank. Bộ lọc hiệu lực như `retrieve_once`."""
    query = query_of(state)
    as_of = state.get("as_of")
    filters = RetrievalFilters(validity="all", as_of=as_of) if as_of is not None else None
    passages = [
        Passage.from_hit(hit) for hit in deps.retriever.semantic_only(query, filters=filters)
    ]
    args: dict[str, Any] = {"query": query}
    if as_of is not None:
        args["as_of"] = as_of.isoformat()
    record = ToolCallRecord(
        name="semantic_search",
        args=args,
        iteration=state.get("iteration", 0),
        passages=len(passages),
        passage_ids=[p.passage_id for p in passages],
        summary=f"{len(passages)} đoạn dense",
    )
    return {
        "retrieved": passages,
        "context": passages,
        "tool_trace": [record],
        "tool_call_count": state.get("tool_call_count", 0) + 1,
        "warnings": [] if passages else ["không tìm thấy đoạn nào cho câu hỏi"],
    }
