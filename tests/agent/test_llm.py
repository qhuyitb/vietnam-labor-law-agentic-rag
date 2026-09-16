"""Client LLM: cấu hình tắt thinking theo provider, structured output có thử lại."""

from __future__ import annotations

import pytest
from langchain_core.messages import HumanMessage
from pydantic import BaseModel
from tests.agent.fakes import FakeLLM

from lawrag.agent.llm import RETRY_HINT, invoke_structured, make_judge, make_llm, thinking_kwargs
from lawrag.config import Settings


class Route(BaseModel):
    label: str
    confidence: float


def test_tat_thinking_theo_tung_provider() -> None:
    assert thinking_kwargs("vllm", thinking=False) == {
        "chat_template_kwargs": {"enable_thinking": False}
    }
    assert thinking_kwargs("openrouter", thinking=False) == {"reasoning": {"enabled": False}}
    assert thinking_kwargs("vllm", thinking=True)["chat_template_kwargs"]["enable_thinking"]


def test_make_llm_doc_tham_so_tu_config_khong_goi_mang() -> None:
    settings = Settings(
        llm_base_url="http://example/v1",
        llm_model="Qwen/Qwen3-14B-AWQ",
        llm_api_key="k",
        llm_provider_kind="openrouter",
        llm_temperature=0.3,
        llm_seed=7,
        llm_max_tokens=512,
    )
    llm = make_llm(settings)
    assert llm.model_name == "Qwen/Qwen3-14B-AWQ"
    assert llm.temperature == 0.3 and llm.seed == 7 and llm.max_tokens == 512
    assert llm.extra_body == {"reasoning": {"enabled": False}}

    judge = make_judge(settings)
    assert judge.model_name == settings.judge_model and judge.temperature == 0.0
    assert judge.extra_body == {"chat_template_kwargs": {"enable_thinking": False}}


def test_structured_thu_lai_mot_lan_khi_json_hong() -> None:
    llm = FakeLLM(responses=["không phải json", '{"label": "legal", "confidence": 0.9}'])
    result = invoke_structured(llm, Route, [HumanMessage(content="phân loại")])
    assert result == Route(label="legal", confidence=0.9)
    # Lần hai phải kèm lời nhắc đúng schema
    assert llm.calls[1][-1].content == RETRY_HINT


def test_structured_nem_loi_sau_khi_het_luot_thu() -> None:
    llm = FakeLLM(responses=["hỏng", "vẫn hỏng"])
    with pytest.raises(ValueError, match="sau 2 lần"):
        invoke_structured(llm, Route, [HumanMessage(content="x")])


def test_structured_nhan_thang_doi_tuong_pydantic() -> None:
    llm = FakeLLM(responses=[Route(label="out_of_scope", confidence=1.0)])
    assert invoke_structured(llm, Route, [HumanMessage(content="x")]).label == "out_of_scope"
