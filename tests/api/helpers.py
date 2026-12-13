"""Dựng app với graph agentic chạy LLM viết sẵn, retriever giả, SQLite trong bộ nhớ."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx
import openai
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import Engine, create_engine
from sqlalchemy.pool import StaticPool
from tests.agent.fakes import ScriptedChat, settings
from tests.agent.test_agent_graph import build

from lawrag.api.mailer import LogMailer, Mailer
from lawrag.api.main import create_app
from lawrag.api.manage import create_admin
from lawrag.api.ratelimit import NoLimit, RateLimiter
from lawrag.api.runtime import QdrantInfo, Runtime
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
    ip_limiter: RateLimiter | None = None,
    auth_limiter: RateLimiter | None = None,
    feedback_limiter: RateLimiter | None = None,
    guest_limiter: RateLimiter | None = None,
    qdrant: Callable[[], QdrantInfo | None] = lambda: QdrantInfo(points=42, status="green"),
    probes: dict[str, Callable[[], Any]] | None = None,
    settings_overrides: dict[str, Any] | None = None,
    mailer: Mailer | None = None,
    **overrides: Any,
) -> tuple[TestClient, Engine]:
    engine = memory_engine()
    # Graph do test tự dựng (graph_factory) có checkpointer riêng; runtime vẫn cần một checkpointer
    # trong bộ nhớ để kiểm thread và xóa hội thoại, không thì nó đi kết nối PostgreSQL thật
    checkpointer = InMemorySaver()
    if graph_factory is None:
        graph, _, _ = build(replies or [], engine=engine, **overrides)
        graph_factory = lambda: graph  # noqa: E731
        # Cùng checkpointer với graph để xóa hội thoại xóa đúng thread của nó
        checkpointer = graph.checkpointer
    # Xác minh email mặc định tắt trong test: đa số test đăng ký rồi dùng luôn tài khoản như trước.
    # test_email_auth bật lại qua settings_overrides và đọc mail từ LogMailer
    runtime = Runtime(
        settings(redis_url="", **{"auth_email_verification": False, **(settings_overrides or {})}),
        graph_factory=graph_factory,
        engine=engine,
        limiter=limiter or NoLimit(),
        ip_limiter=ip_limiter or NoLimit(),
        auth_limiter=auth_limiter or NoLimit(),
        feedback_limiter=feedback_limiter or NoLimit(),
        # Hạn mức khách (#159) mặc định tắt trong test; test_guest_quota truyền bộ đếm thật
        guest_limiter=guest_limiter or NoLimit(),
        checkpointer=checkpointer,
        qdrant=qdrant,
        # Mặc định không probe gì ra ngoài: test /ready tự truyền probe giả
        probes=probes if probes is not None else {},
        mailer=mailer or LogMailer(),
    )
    return TestClient(create_app(runtime)), engine


ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "mat-khau-quan-tri-1"


def admin_client(client: TestClient, engine: Engine, email: str = ADMIN_EMAIL) -> TestClient:
    """Trình duyệt mới đã đăng nhập bằng tài khoản admin (cấp bằng `create_admin` như lệnh trên máy)."""
    create_admin(engine, email, ADMIN_PASSWORD)
    admin = TestClient(client.app)
    r = admin.post("/auth/login", json={"email": email, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    return admin


def another_client(client: TestClient) -> TestClient:
    """Trình duyệt thứ hai (cookie riêng) cùng trỏ vào app của `client`."""
    return TestClient(client.app)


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
