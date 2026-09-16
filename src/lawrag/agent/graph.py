"""Lắp 11 node thành `StateGraph` và compile. Cũng có graph baseline (cấu hình so sánh số 3).

Đường đi chính:

    intake ─┬─ refuse ──────────────────────────────────────────────────────► END
            ├─ clarify (HITL) ─► intake | retrieve | END
            └─ agent_retrieve ─► filter_validity ─► rerank ─► grade_context
                    ▲                                              │
                    │  expand_or_rewrite ◄─── ambiguous/unusable, còn vòng
                    │                                              │ sufficient
                    │                                    hết vòng: ambiguous → clarify (HITL)
                    │                                              unusable → finalize (no_basis)
                    │                                              ▼
                    │                 generate ─► verify_citations ─► self_critique ─► finalize ─► END
                    │                    ▲              │ trích dẫn sai, còn lượt   │
                    │                    └──────────────┘                          │ thiếu ý, còn vòng
                    └──────────────────────────────────────────────────────────────┘

Ngân sách ba mức: `agent_retrieve` giữ hai mức trong (mỗi lần chạy, tổng), graph giữ vòng ngoài
qua `iteration` và `max_iterations`. Chạm giới hạn thì ngữ cảnh hiện có đi tiếp sang
filter_validity → generate, và `truncated` được ghi thành cảnh báo.

Baseline (cấu hình 3 của đề cương): intake → một lượt `search_legal` → filter_validity → rerank →
generate → verify_citations → finalize; không ReAct, không chấm ngữ cảnh, không tự phê bình.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.critique import critique_updates, route_after_critique, self_critique
from lawrag.agent.nodes.expand import expand_or_rewrite
from lawrag.agent.nodes.finalize import chitchat, clarify, finalize, refuse, route_after_clarify
from lawrag.agent.nodes.generate import generate
from lawrag.agent.nodes.grade import grade_context
from lawrag.agent.nodes.intake import intake, route_after_intake
from lawrag.agent.nodes.rerank import rerank
from lawrag.agent.nodes.retrieve import agent_retrieve
from lawrag.agent.nodes.validity import filter_validity
from lawrag.agent.nodes.verify import route_after_verify, verify_citations
from lawrag.agent.state import State, ToolCallRecord, initial_state
from lawrag.retrieval.filters import RetrievalFilters
from lawrag.tools.base import Passage
from lawrag.tools.search_legal import SearchLegalInput, search_legal

Node = Callable[[State, AgentDeps], State]


def route_after_grade(state: State, deps: AgentDeps) -> str:
    """generate | expand | clarify | no_basis, theo mức chấm và ngân sách vòng ngoài."""
    level = state.get("retrieval_eval")
    if level == "sufficient":
        return "generate"
    settings = deps.settings
    can_loop = (
        state.get("iteration", 0) + 1 < settings.max_iterations
        and state.get("tool_call_count", 0) < settings.max_tool_calls_total
    )
    if can_loop:
        return "expand"
    if level == "ambiguous":
        # Hết vòng mà vẫn mơ hồ: hỏi người dùng nếu bật HITL, không thì trả lời với cảnh báo
        return "clarify" if settings.hitl_enabled else "generate"
    return "no_basis"


def _budget_note(state: State, deps: AgentDeps) -> State:
    """Ghi cảnh báo khi vòng truy xuất bị cắt vì ngân sách, để câu trả lời nói rõ."""
    if state.get("truncated"):
        return State(
            warnings=["Vòng truy xuất bị cắt vì chạm ngân sách gọi tool; căn cứ có thể chưa đủ."]
        )
    return State()


def _clarify_hint(state: State, deps: AgentDeps) -> State:
    """Sau khi người dùng trả lời câu hỏi lại ở cuối vòng: đưa chi tiết đó vào vòng truy xuất tiếp."""
    if state.get("clarification") and state.get("retrieval_eval"):
        return State(
            iteration=state.get("iteration", 0) + 1,
            retrieval_hint=f"Người dùng bổ sung: {state['clarification']}",
            standalone_question=f"{state['standalone_question']} (bổ sung: {state['clarification']})",
        )
    return State()


def _bind(node: Node, deps: AgentDeps) -> Callable[[State], State]:
    return partial(node, deps=deps)


def build_graph(deps: AgentDeps, *, checkpointer: BaseCheckpointSaver | None = None) -> Any:
    g = StateGraph(State)
    g.add_node("intake", _bind(intake, deps))
    g.add_node("refuse", _bind(refuse, deps))
    g.add_node("chitchat", _bind(chitchat, deps))
    g.add_node("clarify", _bind(clarify, deps))
    g.add_node("clarify_hint", _bind(_clarify_hint, deps))
    g.add_node("agent_retrieve", _bind(agent_retrieve, deps))
    g.add_node("budget_note", _bind(_budget_note, deps))
    g.add_node("filter_validity", _bind(filter_validity, deps))
    g.add_node("rerank", _bind(rerank, deps))
    g.add_node("grade_context", _bind(grade_context, deps))
    g.add_node("expand_or_rewrite", _bind(expand_or_rewrite, deps))
    g.add_node("generate", _bind(generate, deps))
    g.add_node("verify_citations", _bind(verify_citations, deps))
    g.add_node("self_critique", _bind(self_critique, deps))
    g.add_node("critique_updates", _bind(critique_updates, deps))
    g.add_node("finalize", _bind(finalize, deps))

    g.add_edge(START, "intake")
    g.add_conditional_edges(
        "intake",
        route_after_intake,
        {
            "refuse": "refuse",
            "chitchat": "chitchat",
            "clarify": "clarify",
            "retrieve": "agent_retrieve",
        },
    )
    g.add_edge("refuse", END)
    g.add_edge("chitchat", END)
    g.add_conditional_edges(
        "clarify",
        route_after_clarify,
        {"end": END, "intake": "intake", "retrieve": "clarify_hint"},
    )
    g.add_edge("clarify_hint", "agent_retrieve")
    g.add_edge("agent_retrieve", "budget_note")
    g.add_edge("budget_note", "filter_validity")
    g.add_edge("filter_validity", "rerank")
    g.add_edge("rerank", "grade_context")
    g.add_conditional_edges(
        "grade_context",
        partial(route_after_grade, deps=deps),
        {
            "generate": "generate",
            "expand": "expand_or_rewrite",
            "clarify": "clarify",
            "no_basis": "finalize",
        },
    )
    g.add_edge("expand_or_rewrite", "agent_retrieve")
    g.add_conditional_edges(
        "generate",
        lambda s: "finalize" if s.get("outcome") == "no_basis" else "verify",
        {"finalize": "finalize", "verify": "verify_citations"},
    )
    critique_target = "self_critique" if deps.settings.self_critique_enabled else "finalize"
    g.add_conditional_edges(
        "verify_citations",
        route_after_verify,
        {"generate": "generate", "critique": critique_target},
    )
    g.add_edge("self_critique", "critique_updates")
    g.add_conditional_edges(
        "critique_updates",
        partial(route_after_critique, deps=deps),
        {"generate": "generate", "retrieve": "agent_retrieve", "finalize": "finalize"},
    )
    g.add_edge("finalize", END)
    return g.compile(checkpointer=checkpointer)


# ---------------------------------------------------------------------------
# Baseline: truy xuất một lần, không ReAct (cấu hình so sánh số 3)
# ---------------------------------------------------------------------------


def baseline_retrieve(state: State, deps: AgentDeps) -> State:
    """Một lượt tìm với câu hỏi độc lập; không chọn tool, không lặp.

    `deps.baseline_mode` chọn nhánh: `hybrid` (search_legal, cấu hình 3), `semantic` (chỉ dense,
    cấu hình 2) hay `sparse` (chỉ từ khóa).
    """
    question = state.get("standalone_question") or state["question"]
    validity = "all" if state.get("needs_history") else "in_force"
    as_of = state.get("as_of")
    top_k = min(deps.settings.retrieval_top_k, 20)
    mode = deps.baseline_mode
    if mode == "hybrid":
        passages = search_legal(
            deps.tools,
            SearchLegalInput(query=question, validity=validity, as_of=as_of, top_k=top_k),
        ).passages
    else:
        retriever = deps.tools.require_retriever()
        filters = RetrievalFilters(validity=validity, domain=deps.settings.domain, as_of=as_of)
        search = retriever.semantic_only if mode == "semantic" else retriever.sparse_only
        passages = [Passage.from_hit(h) for h in search(question, filters=filters)[:top_k]]
    return State(
        retrieved=passages,
        tool_trace=[
            ToolCallRecord(
                name=f"baseline_{mode}",
                args={"query": question},
                summary=f"baseline {mode}: {len(passages)} đoạn",
                passages=len(passages),
            )
        ],
        tool_call_count=1,
    )


def build_baseline_graph(
    deps: AgentDeps, *, checkpointer: BaseCheckpointSaver | None = None
) -> Any:
    g = StateGraph(State)
    g.add_node("intake", _bind(intake, deps))
    g.add_node("refuse", _bind(refuse, deps))
    g.add_node("chitchat", _bind(chitchat, deps))
    g.add_node("clarify", _bind(clarify, deps))
    g.add_node("baseline_retrieve", _bind(baseline_retrieve, deps))
    g.add_node("filter_validity", _bind(filter_validity, deps))
    g.add_node("rerank", _bind(rerank, deps))
    g.add_node("generate", _bind(generate, deps))
    g.add_node("verify_citations", _bind(verify_citations, deps))
    g.add_node("finalize", _bind(finalize, deps))

    g.add_edge(START, "intake")
    g.add_conditional_edges(
        "intake",
        route_after_intake,
        {
            "refuse": "refuse",
            "chitchat": "chitchat",
            "clarify": "clarify",
            "retrieve": "baseline_retrieve",
        },
    )
    g.add_edge("refuse", END)
    g.add_edge("chitchat", END)
    g.add_conditional_edges(
        "clarify",
        route_after_clarify,
        {"end": END, "intake": "intake", "retrieve": "baseline_retrieve"},
    )
    g.add_edge("baseline_retrieve", "filter_validity")
    g.add_edge("filter_validity", "rerank")
    g.add_edge("rerank", "generate")
    g.add_conditional_edges(
        "generate",
        lambda s: "finalize" if s.get("outcome") == "no_basis" else "verify",
        {"finalize": "finalize", "verify": "verify_citations"},
    )
    g.add_conditional_edges(
        "verify_citations", route_after_verify, {"generate": "generate", "critique": "finalize"}
    )
    g.add_edge("finalize", END)
    return g.compile(checkpointer=checkpointer)


def run_question(
    graph: Any, question: str, *, thread_id: str = "default", chat_history: list | None = None
) -> State:
    """Tiện ích cho CLI và eval: chạy một câu hỏi tới cùng, trả state cuối."""
    config = {"configurable": {"thread_id": thread_id}}
    return graph.invoke(initial_state(question, chat_history), config=config)
