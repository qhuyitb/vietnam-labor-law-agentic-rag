"""Smoke tests for configuration loading."""

from lawrag import __version__
from lawrag.config import Settings


def test_version_is_set() -> None:
    assert __version__


def test_settings_read_env(settings: Settings) -> None:
    assert settings.llm_base_url == "http://test-llm:8000/v1"
    assert settings.llm_model == "test-model"
    assert settings.hitl_enabled is False


def test_default_budgets_match_outline() -> None:
    s = Settings(_env_file=None)
    assert s.max_tool_calls_per_run == 4
    assert s.max_iterations == 3
    assert s.max_tool_calls_total == 12
