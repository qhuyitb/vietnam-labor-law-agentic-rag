"""Client LLM dùng chung cho mọi node: OpenAI-compatible, structured output, tắt thinking mode.

Một mô hình Qwen3-14B ở mọi môi trường, chỉ khác nơi chạy (đề cương mục 4.5): dev gọi provider
host sẵn, eval/demo gọi vLLM tự host. Code không đổi, chỉ đổi `LLM_BASE_URL` / `LLM_MODEL` /
`LLM_API_KEY` / `LLM_PROVIDER_KIND` trong `.env`. Hai thứ được gói ở đây để node không phải biết
mình đang nói chuyện với ai:

- **Tắt thinking mode** cho các node phân loại và sinh structured output, vì Qwen3 mặc định
  suy nghĩ dài dòng và phần `<think>` làm hỏng JSON. vLLM nhận
  `chat_template_kwargs.enable_thinking=false`, OpenRouter nhận `reasoning.enabled=false`;
  cả hai đi qua `extra_body`.
- **Structured output theo pydantic schema** qua `response_format` kiểu `json_schema`, là thứ
  vLLM hỗ trợ khi bật structured outputs. `invoke_structured` thử lại một lần khi JSON không hợp
  lệ, nhắc mô hình đúng schema, rồi mới ném lỗi.

Temperature, seed, max_tokens, timeout cố định trong `config.py`, không đặt ở node.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage
from langchain_core.runnables import Runnable
from pydantic import BaseModel, ValidationError

from lawrag.config import Settings

RETRY_HINT = (
    "Câu trả lời trước không đúng định dạng JSON theo schema. Trả lời lại, chỉ gồm một đối tượng "
    "JSON hợp lệ đúng schema, không thêm chữ nào khác."
)


def thinking_kwargs(provider_kind: str, *, thinking: bool) -> dict[str, Any]:
    """Phần `extra_body` để bật/tắt thinking mode cho từng loại provider."""
    if provider_kind == "openrouter":
        return {"reasoning": {"enabled": thinking}}
    # vLLM và mọi server dùng chat template của Qwen3
    return {"chat_template_kwargs": {"enable_thinking": thinking}}


def make_llm(settings: Settings, *, thinking: bool = False) -> BaseChatModel:
    """Client cho Qwen3-14B. Mặc định tắt thinking, node nào cần suy luận dài thì bật riêng."""
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=settings.llm_model,
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        temperature=settings.llm_temperature,
        seed=settings.llm_seed,
        max_tokens=settings.llm_max_tokens,
        timeout=settings.llm_timeout_s,
        max_retries=2,
        extra_body=thinking_kwargs(settings.llm_provider_kind, thinking=thinking),
    )


def make_judge(settings: Settings) -> BaseChatModel:
    """Client cho LLM-as-judge (Qwen3-32B tự host bằng vLLM). Chỉ dùng ở `eval/`."""
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=settings.judge_model,
        base_url=settings.judge_base_url,
        api_key=settings.judge_api_key,
        temperature=0.0,
        seed=settings.llm_seed,
        max_tokens=settings.llm_max_tokens,
        timeout=settings.llm_timeout_s,
        max_retries=2,
        extra_body=thinking_kwargs("vllm", thinking=False),
    )


def structured[SchemaT: BaseModel](
    llm: BaseChatModel, schema: type[SchemaT]
) -> Runnable[Any, SchemaT]:
    """Runnable trả thẳng đối tượng pydantic. Tách ra để mô hình giả trong test thay được."""
    return llm.with_structured_output(schema, method="json_schema")


def invoke_structured[SchemaT: BaseModel](
    llm: BaseChatModel,
    schema: type[SchemaT],
    messages: Sequence[BaseMessage],
    *,
    retries: int = 1,
) -> SchemaT:
    """Gọi LLM lấy structured output; JSON hỏng thì nhắc lại tối đa `retries` lần rồi ném lỗi."""
    runnable = structured(llm, schema)
    history = list(messages)
    last_error: Exception | None = None
    for _ in range(retries + 1):
        try:
            result = runnable.invoke(history)
        except (ValidationError, ValueError) as exc:
            last_error = exc
            history = [*history, HumanMessage(content=RETRY_HINT)]
            continue
        if result is None:
            last_error = ValueError("LLM trả về rỗng thay vì JSON")
            history = [*history, HumanMessage(content=RETRY_HINT)]
            continue
        return result
    raise ValueError(f"không lấy được structured output sau {retries + 1} lần") from last_error
