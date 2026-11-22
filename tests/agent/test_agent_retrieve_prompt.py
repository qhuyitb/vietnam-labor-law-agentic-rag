"""Prompt của agent_retrieve phải dẫn mô hình gọi tool bằng function calling."""

from __future__ import annotations

from lawrag.agent.llm import load_prompt

TOOLS = ("search_legal", "get_document", "get_related_documents", "calculate", "check_source")


def test_system_prompt_asks_for_function_calling():
    system, _ = load_prompt("agent_retrieve")

    assert "function calling" in system
    for tool in TOOLS:
        assert f"`{tool}`" in system


def test_system_prompt_has_no_text_action_examples():
    """Ví dụ dạng `Action: tool {json}` làm Qwen3 viết lệnh gọi thành chữ trong nội dung trả lời,
    `tool_calls` rỗng và node phải tự chạy search_legal (chạy thật 2026-10-23, 0/5 câu gọi tool)."""
    system, _ = load_prompt("agent_retrieve")

    text_actions = [
        line for line in system.splitlines() if line.strip().startswith(("Action:", "Thought:"))
    ]
    assert text_actions == []


def test_vi_du_calculate_khong_co_passage_id_that():
    """Buổi đo 07/11: mô hình chép y nguyên mã đoạn của ví dụ (139264:128:2) vào lời gọi calculate."""
    from lawrag.agent.llm import load_prompt

    system, _ = load_prompt("agent_retrieve")
    assert "139264:128:2" not in system
    assert "<passage_id của đoạn đó>" in system
