"""Client LLM và lệnh kiểm tra endpoint: chạy offline bằng chat model giả, không gọi mạng."""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel
from tests.agent.fakes import ScriptedChat

from lawrag.agent.llm import (
    StructuredOutputError,
    chat_model,
    has_thinking,
    invoke_structured,
    judge_model,
    strip_thinking,
    thinking_body,
)
from lawrag.agent.llm_check import format_report, run_checks
from lawrag.config import Settings


class Route(BaseModel):
    label: str
    confidence: float


def test_thinking_body_theo_noi_chay() -> None:
    assert thinking_body("vllm", enabled=False) == {
        "chat_template_kwargs": {"enable_thinking": False}
    }
    assert thinking_body("openrouter", enabled=False) == {"reasoning": {"enabled": False}}
    assert thinking_body("vllm", enabled=True)["chat_template_kwargs"]["enable_thinking"] is True


def test_chat_model_doc_tham_so_co_dinh_tu_config() -> None:
    settings = Settings(
        _env_file=None,
        llm_base_url="http://provider/v1",
        llm_model="qwen/qwen3-14b",
        llm_api_key="k",
        llm_provider_kind="openrouter",
        llm_temperature=0.2,
        llm_seed=7,
        llm_max_tokens=512,
    )
    llm = chat_model(settings)
    assert llm.model_name == "qwen/qwen3-14b"
    assert (llm.temperature, llm.seed, llm.max_tokens) == (0.2, 7, 512)
    assert llm.extra_body == {"reasoning": {"enabled": False}}
    assert chat_model(settings, thinking=True).extra_body == {"reasoning": {"enabled": True}}
    # Client thinking của agent_retrieve có trần token riêng (khối <think> dài)
    assert chat_model(settings, thinking=True, max_tokens=4096).max_tokens == 4096


def test_judge_luon_la_vllm_temperature_0(settings: Settings) -> None:
    judge = judge_model(settings)
    assert judge.model_name == settings.judge_model
    assert judge.temperature == 0.0
    assert judge.extra_body == {"chat_template_kwargs": {"enable_thinking": False}}


def test_strip_va_phat_hien_thinking() -> None:
    assert strip_thinking("<think>nháp\ndài</think>\nKết quả") == "Kết quả"
    assert strip_thinking("<think>bị cắt giữa chừng") == ""
    assert has_thinking(AIMessage(content="<think>x</think>OK"))
    assert has_thinking(AIMessage(content="OK", additional_kwargs={"reasoning_content": "..."}))
    assert not has_thinking(AIMessage(content="OK"))


def test_structured_dung_ngay_lan_dau() -> None:
    llm = ScriptedChat(replies=[AIMessage(content='{"label": "legal", "confidence": 0.9}')])
    assert invoke_structured(llm, Route, [HumanMessage(content="q")]) == Route(
        label="legal", confidence=0.9
    )


def test_structured_gui_lai_cau_hong_kem_loi_roi_sua_duoc() -> None:
    llm = ScriptedChat(
        replies=[
            AIMessage(content="không phải json"),
            AIMessage(content='{"label": "legal", "confidence": 1}'),
        ]
    )
    assert invoke_structured(llm, Route, [HumanMessage(content="q")]).label == "legal"
    second = llm.seen[1]
    assert second[-2].content == "không phải json"  # câu trả lời hỏng được nối lại
    assert "Lỗi:" in second[-1].content  # kèm lỗi kiểm tra để mô hình sửa


def test_structured_het_luot_thi_bao_loi_ro_rang() -> None:
    llm = ScriptedChat(replies=[AIMessage(content="hỏng"), AIMessage(content="vẫn hỏng")])
    with pytest.raises(StructuredOutputError) as info:
        invoke_structured(llm, Route, [HumanMessage(content="q")], retries=1)
    assert info.value.attempts == 2
    assert info.value.last_raw == "vẫn hỏng"


def _passing_replies() -> list[AIMessage]:
    return [
        AIMessage(content="OK"),
        AIMessage(content='{"label": "legal", "reason": "hỏi về tiền lương làm thêm giờ"}'),
        AIMessage(
            content="",
            tool_calls=[
                {"name": "LookupDefinition", "args": {"term": "người lao động"}, "id": "c1"}
            ],
        ),
    ]


def test_llm_check_dat_ca_bon_phep_thu(settings: Settings) -> None:
    results = run_checks(ScriptedChat(replies=_passing_replies()))
    assert [r.name for r in results] == ["chat", "thinking_off", "structured", "tool_call"]
    assert all(r.passed for r in results), [r.detail for r in results]
    assert "4/4 phép thử đạt" in format_report(settings, results)


def test_llm_check_bat_duoc_thinking_va_thieu_tool_call() -> None:
    replies = _passing_replies()
    replies[0] = AIMessage(content="<think>suy nghĩ</think>OK")
    replies[2] = AIMessage(content="Người lao động là người làm việc cho người sử dụng lao động...")
    results = {r.name: r for r in run_checks(ScriptedChat(replies=replies))}
    assert results["chat"].passed and results["structured"].passed
    assert not results["thinking_off"].passed
    assert not results["tool_call"].passed and "không gọi tool" in results["tool_call"].detail


class _LengthThenOk:
    """Runnable giả: lượt đầu ném LengthFinishReasonError (mô hình sinh tới trần token), lượt sau trả
    đúng schema. Buổi đo 01/11, q5-04: lỗi này không được bắt nên hỏng cả câu hỏi."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.seen = []

    def with_structured_output(self, *args, **kwargs):
        return self

    def invoke(self, messages):
        from openai import LengthFinishReasonError
        from openai.types import CompletionUsage

        self.seen.append(list(messages))
        outcome = self.outcomes.pop(0)
        if outcome == "length":
            usage = CompletionUsage(completion_tokens=2048, prompt_tokens=10, total_tokens=2058)
            raise LengthFinishReasonError(completion=type("C", (), {"usage": usage})())
        return {"parsed": outcome, "raw": AIMessage(content=""), "parsing_error": None}


def test_structured_vuot_tran_token_thi_thu_lai_roi_bao_loi_co_cau_truc() -> None:
    ok = Route(label="legal", confidence=1)
    llm = _LengthThenOk(["length", ok])
    assert invoke_structured(llm, Route, [HumanMessage(content="q")]) == ok
    assert "giới hạn token" in llm.seen[1][-1].content
    # Hết lượt thử thì ném StructuredOutputError để node dùng đường dự phòng, không hỏng cả câu hỏi
    with pytest.raises(StructuredOutputError):
        invoke_structured(_LengthThenOk(["length", "length"]), Route, [HumanMessage(content="q")])


def test_chat_model_anthropic_chi_cho_thi_nghiem() -> None:
    pytest.importorskip("langchain_anthropic")
    base = dict(_env_file=None, llm_provider_kind="anthropic", llm_model="claude-haiku-5-5")
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        chat_model(Settings(**base))
    llm = chat_model(Settings(**base, anthropic_api_key="k", llm_max_tokens=512))
    assert llm.model == "claude-haiku-5-5" and llm.max_tokens == 512
    # Không gửi temperature (Claude Haiku 5.5 trả 400 với sampling khác mặc định)
    assert llm.temperature is None
    assert llm.thinking == {"type": "disabled"}
    assert chat_model(Settings(**base, anthropic_api_key="k"), thinking=True).thinking == {
        "type": "adaptive"
    }
    assert thinking_body("anthropic", enabled=False) == {}
