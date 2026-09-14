"""Shared pytest fixtures."""

import pytest

from lawrag.config import Settings


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Settings built from explicit env values, independent of any local .env file."""
    monkeypatch.setenv("LLM_BASE_URL", "http://test-llm:8000/v1")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("HITL_ENABLED", "false")
    return Settings(_env_file=None)
