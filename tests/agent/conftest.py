"""Dùng lại ngữ cảnh tool của tests/tools (retriever giả, SQLite, gateway giả) cho test node."""

from __future__ import annotations

import pytest
from tests.agent.fakes import FakeLLM
from tests.tools.conftest import (  # noqa: F401 - pytest tìm fixture theo tên trong namespace
    ctx,
    db_session_factory,
    fake_retriever,
    gateway,
)

from lawrag.agent.deps import AgentDeps
from lawrag.config import Settings


@pytest.fixture
def make_deps(ctx):  # noqa: F811 - fixture import lại từ tests.tools
    """Dựng AgentDeps với LLM giả có sẵn danh sách câu trả lời."""

    def _make(responses: list, **overrides) -> AgentDeps:
        settings = overrides.pop("settings", None) or Settings(hitl_enabled=False)
        return AgentDeps(
            settings=settings,
            llm=FakeLLM(responses=responses),
            tools=ctx,
            reranker=overrides.pop("reranker", ctx.retriever.reranker),
            **overrides,
        )

    return _make
