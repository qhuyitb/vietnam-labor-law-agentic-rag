"""Lắp node thành `StateGraph`. Hiện có graph bản cơ sở (cấu hình so sánh số 3, đề cương 3.3, 3.5).

    retrieve_once → rerank → generate → finalize                      (verify=False)
    retrieve_once → rerank → generate → verify_citations ⇄ generate → finalize   (verify=True)

Với `verify=True`, nhánh "đạt" của `route_after_verify` (tên `self_critique` trong graph đầy đủ)
được ánh xạ sang `finalize`, vì bản cơ sở không có self_critique. Mô hình báo `has_basis=False`
thì đi thẳng tới `finalize`, không sinh lại.

Cấu hình 2 (RAG chỉ semantic, `retrieval="semantic"`): `retrieve_semantic_once → generate → finalize`,
dense một lần, không sparse, không rerank. Cấu hình 1 (`build_no_rag_graph`, Qwen3-14B không RAG):
`answer_no_rag` gọi LLM một lần không ngữ cảnh rồi kết thúc.

Graph agentic (`build_agent_graph`, cấu hình 4, đủ 11 node của đề cương 3.3):

    intake ─┬ refuse / clarify ─────────────────────────────────────→ finalize → record_escalation
            └ retrieve → agent_retrieve → filter_validity → rerank → grade_context
    grade_context ─┬ correct → generate
                   ├ còn vòng → expand_or_rewrite → agent_retrieve
                   ├ mơ hồ, hết vòng → ask_user ─┬ (HITL, resume) → agent_retrieve
                   │                            └ → finalize
                   │   (câu tính toán khi bật cờ calc_table: sang generate trước, nhánh B, deviation #78)
                   └ không dùng được, hết vòng → finalize
    generate ─┬ đang chờ hỏi lại mà bảng trường hợp không đạt (nhánh B, deviation #78) → ask_user
              └ → verify_citations ⇄ generate → self_critique ─┬ đạt → finalize
                                                               ├ chưa bám ngữ cảnh → generate
                                                               └ thiếu ngữ cảnh, còn vòng → expand_or_rewrite

`ask_user` dừng graph bằng `interrupt()` (cần checkpointer); `resume_question` gửi câu người dùng
trả lời để chạy tiếp. Chỗ khác chữ đề cương: deviation #44–#49.

Cấu hình 5a (`crag_enabled=False`, deviation #62) bỏ `grade_context`, `expand_or_rewrite` và
`ask_user`: `rerank → generate`, một vòng truy xuất; self_critique chỉ còn sinh lại hoặc kết thúc.
Cấu hình 5b (`self_critique_enabled=False`, bỏ Self-RAG) bỏ `self_critique`: kiểm trích dẫn đạt
thì kết thúc. Cấu hình 5c, 6 giữ nguyên graph, chỉ gỡ tool (`toolbox.disabled_tools`) và câu con
(`intake`).
"""

from __future__ import annotations

import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from functools import partial
from typing import Any, Literal

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.agent_retrieve import agent_retrieve
from lawrag.agent.nodes.answer_no_rag import answer_no_rag
from lawrag.agent.nodes.ask_user import ask_user, route_after_ask_user
from lawrag.agent.nodes.escalation import record_escalation
from lawrag.agent.nodes.expand_or_rewrite import expand_or_rewrite
from lawrag.agent.nodes.finalize import finalize
from lawrag.agent.nodes.generate import generate, route_after_generate
from lawrag.agent.nodes.grade_context import grade_context, route_after_grade
from lawrag.agent.nodes.intake import intake, route_after_intake
from lawrag.agent.nodes.rerank import rerank
from lawrag.agent.nodes.retrieve import retrieve_once, retrieve_semantic_once
from lawrag.agent.nodes.self_critique import route_after_critique, self_critique
from lawrag.agent.nodes.validity import filter_validity
from lawrag.agent.nodes.verify_citations import (
    NEXT_AFTER_PASS,
    NEXT_AFTER_REGENERATE,
    route_after_verify,
    verify_citations,
)
from lawrag.agent.state import State, new_state
from lawrag.config import Settings

# Số bước tối đa của một lượt chạy graph. Mặc định 25 của LangGraph không đủ cho đường dài nhất (3
# vòng truy xuất, sinh lại, tự đánh giá, một lần hỏi lại người dùng); các vòng đều có bộ đếm riêng
# nên giới hạn này chỉ là lưới an toàn.
RECURSION_LIMIT = 120


def route_after_verify_baseline(state: State) -> str:
    """Sau verify_citations: mô hình đã báo không đủ căn cứ thì kết thúc, không sinh lại."""
    if state.get("has_basis") is False:
        return NEXT_AFTER_PASS
    return route_after_verify(state)


def build_baseline_graph(
    deps: AgentDeps,
    *,
    verify: bool = False,
    checkpointer: Any = None,
    retrieval: Literal["hybrid", "semantic"] = "hybrid",
) -> CompiledStateGraph:
    """Dựng graph bản cơ sở; `verify=True` thêm verify_citations và vòng sinh lại;
    `retrieval="semantic"` là cấu hình 2 (chỉ dense, bỏ rerank). Trả graph đã compile."""
    graph = StateGraph(State)
    graph.add_node("generate", partial(generate, deps=deps))
    graph.add_node("finalize", partial(finalize, verify=verify))
    if retrieval == "semantic":
        graph.add_node("retrieve_once", partial(retrieve_semantic_once, deps=deps))
        graph.add_edge("retrieve_once", "generate")
    else:
        graph.add_node("retrieve_once", partial(retrieve_once, deps=deps))
        graph.add_node("rerank", partial(rerank, deps=deps))
        graph.add_edge("retrieve_once", "rerank")
        graph.add_edge("rerank", "generate")
    graph.add_edge(START, "retrieve_once")
    if verify:
        graph.add_node("verify_citations", verify_citations)
        graph.add_edge("generate", "verify_citations")
        graph.add_conditional_edges(
            "verify_citations",
            route_after_verify_baseline,
            {NEXT_AFTER_REGENERATE: "generate", NEXT_AFTER_PASS: "finalize"},
        )
    else:
        graph.add_edge("generate", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile(checkpointer=checkpointer)


def build_no_rag_graph(deps: AgentDeps, *, checkpointer: Any = None) -> CompiledStateGraph:
    """Graph cấu hình 1 (Qwen3-14B không RAG): một node `answer_no_rag`. Trả graph đã compile."""
    graph = StateGraph(State)
    graph.add_node("answer_no_rag", partial(answer_no_rag, deps=deps))
    graph.add_edge(START, "answer_no_rag")
    graph.add_edge("answer_no_rag", END)
    return graph.compile(checkpointer=checkpointer)


def build_agent_graph(deps: AgentDeps, *, checkpointer: Any = None) -> CompiledStateGraph:
    """Graph agentic (cấu hình 4): intake → ReAct → lọc hiệu lực → rerank → chấm ngữ cảnh, vòng sửa
    kiểu CRAG, sinh, kiểm trích dẫn, tự đánh giá, kết thúc và ghi hàng đợi leo thang."""
    settings = deps.settings
    graph = StateGraph(State)
    graph.add_node("intake", partial(intake, deps=deps))
    graph.add_node("agent_retrieve", partial(agent_retrieve, deps=deps))
    graph.add_node("filter_validity", partial(filter_validity, deps=deps))
    graph.add_node("rerank", partial(rerank, deps=deps, source="validated"))
    crag = settings.crag_enabled
    if crag:
        graph.add_node("grade_context", partial(grade_context, deps=deps))
        graph.add_node("expand_or_rewrite", partial(expand_or_rewrite, deps=deps))
        graph.add_node("ask_user", partial(ask_user, deps=deps))
    # Bước bảng trường hợp (cờ calc_table_enabled, deviation #78) chỉ có ở graph agent
    graph.add_node("generate", partial(generate, deps=deps, use_calc_table=True))
    graph.add_node("verify_citations", verify_citations)
    critique = settings.self_critique_enabled
    if critique:
        graph.add_node("self_critique", partial(self_critique, deps=deps))
    graph.add_node("finalize", partial(finalize, verify=True))
    graph.add_node("record_escalation", partial(record_escalation, deps=deps))
    graph.add_edge(START, "intake")
    graph.add_conditional_edges(
        "intake",
        route_after_intake,
        {"retrieve": "agent_retrieve", "refuse": "finalize", "clarify": "finalize"},
    )
    graph.add_edge("agent_retrieve", "filter_validity")
    graph.add_edge("filter_validity", "rerank")
    if crag:
        graph.add_edge("rerank", "grade_context")
        graph.add_conditional_edges(
            "grade_context",
            partial(route_after_grade, settings=settings),
            ["generate", "expand_or_rewrite", "ask_user", "finalize"],
        )
        graph.add_edge("expand_or_rewrite", "agent_retrieve")
        graph.add_conditional_edges(
            "ask_user", route_after_ask_user, ["agent_retrieve", "finalize"]
        )
        # Nhánh B (deviation #78): generate thay cho hỏi lại mà bảng trường hợp không đạt thì hỏi lại
        graph.add_conditional_edges(
            "generate", route_after_generate, ["verify_citations", "ask_user"]
        )
    else:
        graph.add_edge("rerank", "generate")
        graph.add_edge("generate", "verify_citations")
    graph.add_conditional_edges(
        "verify_citations",
        route_after_verify_baseline,
        {
            NEXT_AFTER_REGENERATE: "generate",
            NEXT_AFTER_PASS: "self_critique" if critique else "finalize",
        },
    )
    if critique:
        graph.add_conditional_edges(
            "self_critique",
            partial(route_after_critique, settings=settings),
            ["generate", "expand_or_rewrite", "finalize"] if crag else ["generate", "finalize"],
        )
    graph.add_edge("finalize", "record_escalation")
    graph.add_edge("record_escalation", END)
    return graph.compile(checkpointer=checkpointer)


@contextmanager
def postgres_checkpointer(settings: Settings) -> Iterator[Any]:
    """PostgresSaver trên PostgreSQL của dự án (#20), đã tạo bảng checkpoint."""
    from langgraph.checkpoint.postgres import PostgresSaver

    dsn = settings.postgres_dsn.replace("postgresql+psycopg://", "postgresql://", 1)
    with PostgresSaver.from_conn_string(dsn) as saver:
        saver.setup()
        yield saver


def langfuse_callbacks(settings: Settings) -> list[Any]:
    """Callback trace lên Langfuse Cloud; thiếu khóa thì chạy không trace."""
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        print("chưa có khóa Langfuse trong .env: chạy không trace", file=sys.stderr)
        return []
    from langfuse import Langfuse
    from langfuse.langchain import CallbackHandler

    Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key,
        host=settings.langfuse_host,
    )
    return [CallbackHandler(public_key=settings.langfuse_public_key)]


def flush_langfuse() -> None:
    """Đẩy nốt trace trước khi thoát; không có Langfuse thì bỏ qua."""
    try:
        from langfuse import get_client

        get_client().flush()
    except Exception:  # chưa khởi tạo client hoặc không cài
        pass


def run_config(
    *,
    thread_id: str,
    callbacks: Sequence[Any] = (),
    tags: Sequence[str] = (),
    session_id: str | None = None,
) -> dict[str, Any]:
    """Config một lượt chạy graph; `session_id` (mặc định là `thread_id`) gom các câu vào một
    session Langfuse."""
    return {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": RECURSION_LIMIT,
        "callbacks": list(callbacks),
        "metadata": {"langfuse_session_id": session_id or thread_id, "langfuse_tags": list(tags)},
    }


def run_question(
    graph: Any,
    question: str,
    *,
    thread_id: str,
    callbacks: Sequence[Any] = (),
    tags: Sequence[str] = (),
    session_id: str | None = None,
) -> State:
    """Chạy graph cho một câu hỏi trên thread `thread_id`."""
    config = run_config(thread_id=thread_id, callbacks=callbacks, tags=tags, session_id=session_id)
    return graph.invoke(new_state(question), config)


def resume_question(
    graph: Any,
    reply: str,
    *,
    thread_id: str,
    callbacks: Sequence[Any] = (),
) -> State:
    """Chạy tiếp graph đang dừng ở `ask_user` (HITL) với câu người dùng trả lời."""
    config = run_config(thread_id=thread_id, callbacks=callbacks)
    return graph.invoke(Command(resume=reply), config)
