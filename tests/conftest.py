"""Fixture dùng chung cho pytest."""

import pytest

from lawrag.config import Settings


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Cấu hình dựng từ biến môi trường chỉ định, không phụ thuộc file .env trên máy."""
    monkeypatch.setenv("LLM_BASE_URL", "http://test-llm:8000/v1")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("HITL_ENABLED", "false")
    return Settings(_env_file=None)
