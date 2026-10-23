"""Lắp node thành `StateGraph`. Hiện có graph bản cơ sở (cấu hình so sánh số 3, đề cương 3.3, 3.5).

    retrieve_once → rerank → generate → finalize                      (verify=False)
    retrieve_once → rerank → generate → verify_citations ⇄ generate → finalize   (verify=True)

Với `verify=True`, nhánh "đạt" của `route_after_verify` (tên `self_critique` trong graph đầy đủ)
được ánh xạ sang `finalize`, vì bản cơ sở không có self_critique. Mô hình báo `has_basis=False`
thì đi thẳng tới `finalize`, không sinh lại.

Graph agentic (`build_agent_graph`, đang dựng dần theo đề cương):

    intake ─┬ refuse / clarify → finalize
            └ retrieve → retrieve_queries → filter_validity → rerank → generate
                                            → verify_citations ⇄ generate → finalize
"""

from __future__ import annotations

import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from functools import partial
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.finalize import finalize
from lawrag.agent.nodes.generate import generate
from lawrag.agent.nodes.intake import intake, route_after_intake
from lawrag.agent.nodes.rerank import rerank
from lawrag.agent.nodes.retrieve import retrieve_once, retrieve_queries
from lawrag.agent.nodes.validity import filter_validity
from lawrag.agent.nodes.verify_citations import (
    NEXT_AFTER_PASS,
    NEXT_AFTER_REGENERATE,
    route_after_verify,
    verify_citations,
)
from lawrag.agent.state import State, new_state
from lawrag.config import Settings


def route_after_verify_baseline(state: State) -> str:
    """Sau verify_citations: mô hình đã báo không đủ căn cứ thì kết thúc, không sinh lại."""
    if state.get("has_basis") is False:
        return NEXT_AFTER_PASS
    return route_after_verify(state)


def build_baseline_graph(
    deps: AgentDeps, *, verify: bool = False, checkpointer: Any = None
) -> CompiledStateGraph:
    """Dựng graph bản cơ sở; `verify=True` thêm verify_citations và vòng sinh lại. Trả graph đã compile."""
    graph = StateGraph(State)
    graph.add_node("retrieve_once", partial(retrieve_once, deps=deps))
    graph.add_node("rerank", partial(rerank, deps=deps))
    graph.add_node("generate", partial(generate, deps=deps))
    graph.add_node("finalize", partial(finalize, verify=verify))
    graph.add_edge(START, "retrieve_once")
    graph.add_edge("retrieve_once", "rerank")
    graph.add_edge("rerank", "generate")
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


def build_agent_graph(deps: AgentDeps, *, checkpointer: Any = None) -> CompiledStateGraph:
    """Graph agentic (cấu hình 4 đang dựng dần): intake một lượt LLM rẽ ba nhánh; nhánh truy
    xuất qua câu hỏi con, filter_validity, rerank, verify_citations luôn bật."""
    graph = StateGraph(State)
    graph.add_node("intake", partial(intake, deps=deps))
    graph.add_node("retrieve_queries", partial(retrieve_queries, deps=deps))
    graph.add_node("filter_validity", partial(filter_validity, deps=deps))
    graph.add_node("rerank", partial(rerank, deps=deps, source="validated"))
    graph.add_node("generate", partial(generate, deps=deps))
    graph.add_node("verify_citations", verify_citations)
    graph.add_node("finalize", partial(finalize, verify=True))
    graph.add_edge(START, "intake")
    graph.add_conditional_edges(
        "intake",
        route_after_intake,
        {"retrieve": "retrieve_queries", "refuse": "finalize", "clarify": "finalize"},
    )
    graph.add_edge("retrieve_queries", "filter_validity")
    graph.add_edge("filter_validity", "rerank")
    graph.add_edge("rerank", "generate")
    graph.add_edge("generate", "verify_citations")
    graph.add_conditional_edges(
        "verify_citations",
        route_after_verify_baseline,
        {NEXT_AFTER_REGENERATE: "generate", NEXT_AFTER_PASS: "finalize"},
    )
    graph.add_edge("finalize", END)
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


def run_question(
    graph: Any,
    question: str,
    *,
    thread_id: str,
    callbacks: Sequence[Any] = (),
    tags: Sequence[str] = (),
    session_id: str | None = None,
) -> State:
    """Chạy graph cho một câu hỏi; `session_id` (mặc định là `thread_id`) gom các câu vào một
    session Langfuse."""
    config = {
        "configurable": {"thread_id": thread_id},
        "callbacks": list(callbacks),
        "metadata": {"langfuse_session_id": session_id or thread_id, "langfuse_tags": list(tags)},
    }
    return graph.invoke(new_state(question), config)
