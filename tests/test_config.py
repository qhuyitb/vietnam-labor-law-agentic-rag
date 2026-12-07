"""Test khói cho việc nạp cấu hình."""

from lawrag import __version__
from lawrag.config import Settings


def test_version_is_set() -> None:
    assert __version__


def test_settings_read_env(settings: Settings) -> None:
    assert settings.llm_base_url == "http://test-llm:8000/v1"
    assert settings.llm_model == "test-model"
    assert settings.hitl_enabled is False


def test_env_override_wins_over_env(tmp_path, monkeypatch) -> None:
    """`make demo-fallback` ghi `.env.override`: biến trong đó thắng `.env`, biến khác giữ nguyên."""
    monkeypatch.chdir(tmp_path)
    for name in ("LLM_BASE_URL", "LLM_MODEL", "LLM_PROVIDER_KIND", "LLM_SEED"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / ".env").write_text(
        "LLM_BASE_URL=http://localhost:8000/v1\nLLM_MODEL=Qwen/Qwen3-14B-AWQ\nLLM_SEED=7\n",
        encoding="utf-8",
    )
    assert Settings().llm_model == "Qwen/Qwen3-14B-AWQ"  # chưa có override: đọc .env như cũ

    (tmp_path / ".env.override").write_text(
        "LLM_BASE_URL=https://openrouter.ai/api/v1\nLLM_MODEL=qwen/qwen3-14b\n"
        "LLM_PROVIDER_KIND=openrouter\n",
        encoding="utf-8",
    )
    s = Settings()
    assert s.llm_base_url == "https://openrouter.ai/api/v1"
    assert s.llm_model == "qwen/qwen3-14b"
    assert s.llm_provider_kind == "openrouter"
    assert s.llm_seed == 7  # biến chỉ có trong .env vẫn giữ


def test_default_budgets_match_outline() -> None:
    s = Settings(_env_file=None)
    assert s.max_tool_calls_per_run == 4
    assert s.max_iterations == 3
    assert s.max_tool_calls_total == 12


def test_snapshot_date_trong_thi_la_hom_nay_gio_viet_nam(monkeypatch) -> None:
    """Chạy make tay không cần sửa .env mỗi lần cập nhật kho; đặt ngày cụ thể thì vẫn khóa ngày đó."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date().isoformat()
    monkeypatch.delenv("SNAPSHOT_DATE", raising=False)
    assert Settings(_env_file=None).snapshot_date == today
    monkeypatch.setenv("SNAPSHOT_DATE", "")
    assert Settings(_env_file=None).snapshot_date == today
    monkeypatch.setenv("SNAPSHOT_DATE", "2026-10-01")
    assert Settings(_env_file=None).snapshot_date == "2026-10-01"
