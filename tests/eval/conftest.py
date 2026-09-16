"""Dùng lại fixture Agent (LLM giả, tool giả) cho test runner đánh giá."""

from __future__ import annotations

from tests.agent.conftest import make_deps  # noqa: F401 - pytest tìm fixture theo tên
from tests.tools.conftest import (  # noqa: F401
    ctx,
    db_session_factory,
    fake_retriever,
    gateway,
)
