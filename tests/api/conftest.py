"""Service cho test API: graph với LLM giả, SQLite có đủ 10 bảng, checkpointer in-memory."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from tests.agent.conftest import make_deps  # noqa: F401
from tests.tools.conftest import (  # noqa: F401 - fixture theo tên
    ctx,
    db_session_factory,
    fake_retriever,
    gateway,
)

from lawrag.api.main import create_app
from lawrag.api.service import AgentService, checkpoint_serde
from lawrag.config import Settings


@pytest.fixture
def make_service(make_deps, db_session_factory):  # noqa: F811
    def _make(responses: list, **overrides) -> AgentService:
        settings = overrides.pop("settings", None) or Settings(hitl_enabled=False)
        deps = make_deps(responses, settings=settings, **overrides)
        return AgentService(
            settings=settings,
            deps=deps,
            checkpointer=InMemorySaver(serde=checkpoint_serde()),
            session_factory=db_session_factory,
        )

    return _make


@pytest.fixture
def make_client(make_service):
    def _make(responses: list, **overrides) -> tuple[TestClient, AgentService]:
        service = make_service(responses, **overrides)
        client = TestClient(create_app(service))
        client.__enter__()
        return client, service

    return _make
