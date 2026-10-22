"""Lắp node thành `StateGraph`. Hiện có graph bản cơ sở (cấu hình so sánh số 3, đề cương 3.3, 3.5).

    retrieve_once → rerank → generate → finalize                      (verify=False)
    retrieve_once → rerank → generate → verify_citations ⇄ generate → finalize   (verify=True)

Với `verify=True`, nhánh "đạt" của `route_after_verify` (tên `self_critique` trong graph đầy đủ)
được ánh xạ sang `finalize`, vì bản cơ sở không có self_critique.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from functools import partial
from typing import Any

from langgraph.graph import END, START, StateGraph

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.finalize import finalize
from lawrag.agent.nodes.generate import generate
from lawrag.agent.nodes.rerank import rerank
from lawrag.agent.nodes.retrieve import retrieve_once
from lawrag.agent.nodes.verify_citations import (
    NEXT_AFTER_PASS,
    NEXT_AFTER_REGENERATE,
    route_after_verify,
    verify_citations,
)
from lawrag.agent.state import State, new_state
from lawrag.config import Settings


def build_baseline_graph(deps: AgentDeps, *, verify: bool = False, checkpointer: Any = None):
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
            route_after_verify,
            {NEXT_AFTER_REGENERATE: "generate", NEXT_AFTER_PASS: "finalize"},
        )
    else:
        graph.add_edge("generate", "finalize")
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
) -> State:
    config = {
        "configurable": {"thread_id": thread_id},
        "callbacks": list(callbacks),
        "metadata": {"langfuse_session_id": thread_id, "langfuse_tags": list(tags)},
    }
    return graph.invoke(new_state(question), config)
