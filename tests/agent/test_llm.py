"""Client LLM và lệnh kiểm tra endpoint: chạy offline bằng chat model giả, không gọi mạng."""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel, Field, PrivateAttr, ValidationError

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


class ScriptedChat(BaseChatModel):
    """Chat model trả lần lượt các AIMessage viết sẵn; ghi lại mọi hội thoại đã nhận."""

    replies: list[AIMessage] = Field(default_factory=list)
    seen: list[list[BaseMessage]] = Field(default_factory=list)
    _i: int = PrivateAttr(default=0)

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _next(self, messages: list[BaseMessage]) -> AIMessage:
        self.seen.append(list(messages))
        reply = self.replies[self._i]
        self._i += 1
        return reply

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:  # noqa: ANN001
        return ChatResult(generations=[ChatGeneration(message=self._next(messages))])

    def bind_tools(self, tools, **kwargs):  # noqa: ANN001 - tool call đã nằm sẵn trong AIMessage
        return self

    def with_structured_output(self, schema, **kwargs):  # noqa: ANN001
        # Mô phỏng include_raw=True của ChatOpenAI: trả raw, parsed, parsing_error
        def run(messages: Any) -> dict[str, Any]:
            raw = self._next(messages)
            try:
                return {
                    "raw": raw,
                    "parsed": schema.model_validate_json(raw.content),
                    "parsing_error": None,
                }
            except ValidationError as exc:
                return {"raw": raw, "parsed": None, "parsing_error": exc}

        return RunnableLambda(run)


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
