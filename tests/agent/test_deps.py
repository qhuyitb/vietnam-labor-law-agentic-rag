"""AgentDeps và các phần cấu hình dùng chung của graph."""

from __future__ import annotations

import sys

from tests.agent.fakes import settings

from lawrag.agent.deps import approx_tokens, tokenizer_counter
from lawrag.agent.llm import load_prompt
from lawrag.agent.state import new_state


def test_approx_tokens_uoc_luong_ba_ky_tu_mot_token() -> None:
    assert approx_tokens("a" * 300) == 100
    assert approx_tokens("") == 1


def test_tokenizer_khong_nap_duoc_thi_lui_ve_uoc_luong(monkeypatch) -> None:
    # None trong sys.modules làm `from transformers import ...` ném ImportError, không cần cài thật
    monkeypatch.setitem(sys.modules, "transformers", None)
    count = tokenizer_counter("Qwen/Qwen3-14B-AWQ")
    assert count("a" * 30) == 10


def test_new_state_co_has_basis_rong() -> None:
    assert new_state("câu hỏi")["has_basis"] is None


def test_settings_co_ngan_sach_token_mac_dinh() -> None:
    assert settings().generate_context_budget_tokens == 10_000


def test_load_prompt_tach_system_va_user() -> None:
    system, user = load_prompt("article_metadata")
    assert system.startswith("Bạn là công cụ tạo metadata")
    assert "{source}" in user
