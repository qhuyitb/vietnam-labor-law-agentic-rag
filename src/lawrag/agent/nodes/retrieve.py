"""Node `retrieve_once` của bản cơ sở và `retrieve_queries` của graph agentic: truy xuất hybrid, chưa rerank.

Đi đúng đường của tool `search_legal` (`Retriever.candidates`: dense + sparse, RRF, bộ lọc hiệu lực
mặc định), ghi một `ToolCallRecord` để trace cùng dạng với graph agentic sau này.
Có thời điểm áp dụng (`as_of`) thì tìm cả văn bản hết hiệu lực để `filter_validity` lọc theo ngày.
`retrieve_queries` truy xuất câu độc lập cùng từng câu hỏi con rồi gộp, khử trùng, và ghi
`passage_query` (đoạn nào do truy vấn nào tìm ra trước) để đo câu con có đóng góp vào ngữ cảnh không.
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
    filters = RetrievalFilters(validity="all") if as_of is not None else None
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


def retrieve_queries(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Graph agentic bước 2: truy xuất câu độc lập rồi từng câu hỏi con, gộp và khử trùng.

    Mỗi truy vấn là một lượt tool; dừng khi chạm `max_tool_calls_total` (luôn chạy câu độc lập).
    `passage_query` ghi chỉ số truy vấn đầu tiên tìm ra mỗi đoạn (0 = câu độc lập).
    Bước 3 thay vòng này bằng một lần chạy `agent_retrieve` cho mỗi câu con.
    """
    queries: list[str] = []
    for text in [query_of(state), *(state.get("sub_questions") or [])]:
        text = text.strip()
        if text and text.casefold() not in {q.casefold() for q in queries}:
            queries.append(text)
    used = state.get("tool_call_count", 0)
    queries = queries[: max(deps.settings.max_tool_calls_total - used, 1)]
    passages: list[Passage] = []
    first_query: dict[str, int] = {}
    records: list[ToolCallRecord] = []
    warnings: list[str] = []
    for index, query in enumerate(queries):
        found, record, notes = _search(query, state.get("as_of"), deps, state.get("iteration", 0))
        records.append(record)
        for p in found:
            if p.passage_id not in first_query:
                first_query[p.passage_id] = index
                passages.append(p)
        warnings.extend(w for w in notes if w not in warnings)
    if not passages:
        warnings.append("không tìm thấy đoạn nào cho câu hỏi")
    return {
        "retrieved": passages,
        "tool_trace": records,
        "tool_call_count": used + len(records),
        "warnings": warnings,
        "passage_query": first_query,
    }
