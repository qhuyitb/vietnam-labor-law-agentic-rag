"""Node `self_critique`: chấm bám ngữ cảnh và đầy đủ; chưa bám thì sinh lại, thiếu thì truy xuất thêm.

Theo hướng Self-RAG nhưng gọn: một lượt LLM, hai cờ. Chưa bám ngữ cảnh → sinh lại đúng một lần với
ghi chú. Thiếu ý → quay lại `agent_retrieve` nếu còn vòng và còn ngân sách tool, không thì chấp
nhận và ghi cảnh báo. Tắt bằng `SELF_CRITIQUE_ENABLED=false` cho cấu hình ablation số 5.
"""

from __future__ import annotations

from lawrag.agent.deps import AgentDeps
from lawrag.agent.llm import invoke_structured
from lawrag.agent.nodes.verify import MAX_REGENERATIONS
from lawrag.agent.prompts import critique as prompt
from lawrag.agent.state import Critique, State


def self_critique(state: State, deps: AgentDeps) -> State:
    if not state.get("draft_answer") or not state.get("context"):
        return State(critique=None)
    question = state.get("standalone_question") or state["question"]
    result = invoke_structured(
        deps.llm,
        Critique,
        prompt.build_messages(question, state["context"], state["draft_answer"]),
    )
    return State(critique=result)


def route_after_critique(state: State, deps: AgentDeps) -> str:
    """generate: sinh lại; retrieve: truy xuất thêm; finalize: chấp nhận."""
    critique = state.get("critique")
    if critique is None:
        return "finalize"
    settings = deps.settings
    if not critique.grounded and state.get("regenerations", 0) < MAX_REGENERATIONS:
        return "generate"
    can_retrieve = (
        state.get("iteration", 0) + 1 < settings.max_iterations
        and state.get("tool_call_count", 0) < settings.max_tool_calls_total
    )
    if critique.grounded and not critique.complete and can_retrieve:
        return "retrieve"
    return "finalize"


def critique_updates(state: State, deps: AgentDeps) -> State:
    """Ghi gợi ý cho bước kế tiếp theo kết quả rẽ nhánh; gọi trong graph trước khi chuyển node."""
    critique = state.get("critique")
    if critique is None:
        return State()
    route = route_after_critique(state, deps)
    if route == "generate":
        return State(generation_hint=f"Tự kiểm thấy chưa bám ngữ cảnh: {critique.note}")
    if route == "retrieve":
        return State(
            iteration=state.get("iteration", 0) + 1,
            retrieval_hint=f"Câu trả lời còn thiếu ý: {critique.note}. Tìm thêm căn cứ cho ý đó.",
        )
    if not critique.grounded or not critique.complete:
        return State(warnings=[f"Tự kiểm: {critique.note}"])
    return State()
