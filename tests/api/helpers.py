"""Dựng app với graph agentic chạy LLM viết sẵn, retriever giả, SQLite trong bộ nhớ."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx
import openai
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.pool import StaticPool
from tests.agent.fakes import ScriptedChat, settings
from tests.agent.test_agent_graph import build

from lawrag.api.main import create_app
from lawrag.api.ratelimit import NoLimit, RateLimiter
from lawrag.api.runtime import Runtime
from lawrag.storage.models import Base


def memory_engine() -> Engine:
    """SQLite trong bộ nhớ dùng chung giữa các thread của TestClient."""
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    return engine


def make_client(
    replies: list[Any] | None = None,
    *,
    graph_factory: Callable[[], Any] | None = None,
    limiter: RateLimiter | None = None,
    count_chunks: Callable[[], int | None] = lambda: 42,
    admin_password: str = "",
    **overrides: Any,
) -> tuple[TestClient, Engine]:
    engine = memory_engine()
    if graph_factory is None:
        graph, _, _ = build(replies or [], engine=engine, **overrides)
        graph_factory = lambda: graph  # noqa: E731
    runtime = Runtime(
        settings(admin_password=admin_password, redis_url=""),
        graph_factory=graph_factory,
        engine=engine,
        limiter=limiter or NoLimit(),
        count_chunks=count_chunks,
    )
    return TestClient(create_app(runtime)), engine


class DownChat(ScriptedChat):
    """Chat model như khi GPU tắt: mọi lượt gọi đều lỗi kết nối."""

    def _next(self, messages):  # noqa: ANN001
        raise openai.APIConnectionError(request=httpx.Request("POST", "http://gpu:8000/v1"))


def sse_events(text: str) -> list[tuple[str, str]]:
    """Tách thân Server-Sent Events thành cặp (event, data), bỏ ping."""
    events = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        fields: dict[str, str] = {}
        for line in block.split("\n"):
            name, _, value = line.partition(":")
            if name in ("event", "data"):
                fields[name] = value.removeprefix(" ")
        if "event" in fields and fields["event"] != "ping":
            events.append((fields["event"], fields.get("data", "")))
    return events
