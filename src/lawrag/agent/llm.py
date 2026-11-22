"""Client LLM dùng chung cho mọi node và cho LLM-as-judge.

Một mô hình Qwen3-14B ở mọi môi trường (đề cương mục 4.3, 4.5; deviation #38): dev, test, đánh
giá và demo đều gọi vLLM tự host, provider host sẵn chỉ là dự phòng khẩn cấp ngày demo. Node không
được biết mình đang nói chuyện với ai, nên mọi khác biệt giữa hai nơi chạy gói ở module này:

- **Tắt thinking mode.** Qwen3 mặc định suy luận dài trong khối `<think>`, vừa tốn token vừa làm
  hỏng JSON. vLLM tắt bằng `chat_template_kwargs.enable_thinking`, OpenRouter tắt bằng
  `reasoning.enabled`; chọn theo `LLM_PROVIDER_KIND`, gửi qua `extra_body`.
- **Tham số cố định.** Temperature, seed, max_tokens, timeout đọc từ `config.py`, không đặt ở
  node, để hai lần chạy cùng cấu hình cho kết quả so sánh được.
- **Structured output theo pydantic schema** bằng `response_format` kiểu `json_schema` (vLLM
  thực thi bằng guided decoding). JSON hỏng thì gửi lại cho mô hình chính câu trả lời hỏng kèm
  lỗi kiểm tra, tối đa `retries` lần, rồi mới báo lỗi.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from importlib.resources import files
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from openai import LengthFinishReasonError
from pydantic import BaseModel

from lawrag.config import Settings

ProviderKind = Literal["vllm", "openrouter", "anthropic"]

THINK_BLOCK_RE = re.compile(r"<think>.*?(</think>|$)", re.DOTALL)

FIX_JSON_PROMPT = (
    "Câu trả lời vừa rồi không khớp schema JSON đã cho. Lỗi: {error}\n"
    "Hãy trả lời lại bằng đúng một đối tượng JSON theo schema, không thêm chữ nào khác."
)


# Lời nhắc khi câu trả lời chạm trần `llm_max_tokens` (mô hình sinh lặp không dừng)
LENGTH_ERROR = (
    "câu trả lời vượt giới hạn token, có thể đang lặp; trả lời ngắn gọn, chỉ đối tượng JSON"
)


class StructuredOutputError(RuntimeError):
    """Hết lượt thử mà mô hình vẫn không trả JSON đúng schema."""

    def __init__(self, schema: type[BaseModel], attempts: int, last_raw: str, last_error: str):
        super().__init__(
            f"{schema.__name__}: không lấy được JSON hợp lệ sau {attempts} lần; lỗi cuối: {last_error}"
        )
        self.schema = schema
        self.attempts = attempts
        self.last_raw = last_raw
        self.last_error = last_error


def thinking_body(kind: ProviderKind, *, enabled: bool) -> dict[str, Any]:
    """Phần `extra_body` bật hoặc tắt thinking mode của Qwen3 cho từng loại nơi chạy."""
    if kind == "openrouter":
        return {"reasoning": {"enabled": enabled}}
    if kind == "anthropic":
        # Tắt/bật bằng tham số `thinking` của ChatAnthropic (`_anthropic_model`), không qua extra_body
        return {}
    # vLLM và mọi server dùng chat template gốc của Qwen3
    return {"chat_template_kwargs": {"enable_thinking": enabled}}


def chat_model(
    settings: Settings, *, thinking: bool = False, max_tokens: int | None = None
) -> BaseChatModel:
    """Client Qwen3-14B của hệ thống. Mặc định tắt thinking; node nào cần suy luận dài thì bật."""
    if settings.llm_provider_kind == "anthropic":
        return _anthropic_model(settings, thinking=thinking, max_tokens=max_tokens)
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=settings.llm_model,
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        temperature=settings.llm_temperature,
        seed=settings.llm_seed,
        max_tokens=max_tokens or settings.llm_max_tokens,
        timeout=settings.llm_timeout_s,
        max_retries=2,
        extra_body=thinking_body(settings.llm_provider_kind, enabled=thinking),
    )


def _anthropic_model(
    settings: Settings, *, thinking: bool, max_tokens: int | None
) -> BaseChatModel:
    """Client Claude qua SDK `anthropic` (langchain-anthropic), chỉ cho thí nghiệm so mô hình
    (deviation #70); đề cương cấm API thương mại trong số báo cáo.

    Khác client vLLM: không gửi temperature/seed (Claude Haiku 5.5 trả 400 với sampling khác mặc
    định, và không có seed), nên hai lượt cùng cấu hình không lặp lại được như vLLM; thinking tắt
    bằng `{"type": "disabled"}` (hợp lệ ở effort mặc định), bật thì `adaptive`. Structured output
    đi `output_config.format` (method `json_schema` của `invoke_structured`), tool calling qua
    `bind_tools` như cũ.
    """
    from langchain_anthropic import ChatAnthropic

    if not settings.anthropic_api_key:
        raise ValueError("LLM_PROVIDER_KIND=anthropic cần ANTHROPIC_API_KEY trong .env")
    return ChatAnthropic(
        model=settings.llm_model,
        api_key=settings.anthropic_api_key,
        max_tokens=max_tokens or settings.llm_max_tokens,
        timeout=settings.llm_timeout_s,
        max_retries=2,
        thinking={"type": "adaptive"} if thinking else {"type": "disabled"},
    )


def judge_model(settings: Settings) -> BaseChatModel:
    """Client Qwen3-32B làm LLM-as-judge. Luôn tự host bằng vLLM, temperature 0, tắt thinking."""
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
        extra_body=thinking_body("vllm", enabled=False),
    )


def strip_thinking(text: str) -> str:
    """Bỏ khối `<think>...</think>` còn sót khi nơi chạy không tôn trọng cờ tắt thinking."""
    return THINK_BLOCK_RE.sub("", text).strip()


def has_thinking(message: AIMessage) -> bool:
    """Câu trả lời có dấu vết suy luận không: khối `<think>` trong nội dung hoặc trường reasoning."""
    content = message.content if isinstance(message.content, str) else str(message.content)
    if "<think>" in content:
        return True
    extra = message.additional_kwargs or {}
    return bool(extra.get("reasoning_content") or extra.get("reasoning"))


def invoke_structured[T: BaseModel](
    llm: BaseChatModel,
    schema: type[T],
    messages: Sequence[BaseMessage],
    *,
    retries: int = 1,
) -> T:
    """Gọi LLM lấy một đối tượng `schema`.

    Lượt nào JSON không khớp schema thì nối vào hội thoại câu trả lời hỏng và lỗi kiểm tra, rồi
    hỏi lại; hết `retries` lượt sửa thì ném `StructuredOutputError`. Lỗi mạng không bắt ở đây,
    `ChatOpenAI` đã tự thử lại.

    Câu trả lời chạm trần token (`LengthFinishReasonError`, mô hình sinh lặp) cũng tính là một lượt
    hỏng: hỏi lại từ hội thoại gốc kèm lời nhắc trả lời ngắn, không nối phần sinh dở. Trước đây lỗi
    này ném thẳng ra ngoài, không đi đường dự phòng của node (buổi đo 01/11, q5-04 hỏng cả câu hỏi).
    """
    runnable = llm.with_structured_output(schema, method="json_schema", include_raw=True)
    history = list(messages)
    raw_text, error_text = "", ""
    for _ in range(retries + 1):
        try:
            result = runnable.invoke(history)
        except LengthFinishReasonError:
            raw_text, error_text = "", LENGTH_ERROR
            history = [
                *messages,
                HumanMessage(content=FIX_JSON_PROMPT.format(error=error_text)),
            ]
            continue
        parsed = result.get("parsed")
        if isinstance(parsed, schema):
            return parsed
        raw = result.get("raw")
        raw_text = (
            raw.content if isinstance(raw, AIMessage) and isinstance(raw.content, str) else ""
        )
        error = result.get("parsing_error")
        error_text = str(error) if error else "mô hình trả về rỗng"
        history = [
            *history,
            AIMessage(content=raw_text),
            HumanMessage(content=FIX_JSON_PROMPT.format(error=error_text[:500])),
        ]
    raise StructuredOutputError(schema, retries + 1, raw_text, error_text)


def load_prompt(name: str) -> tuple[str, str]:
    """Đọc `agent/prompts/<name>.md` gồm hai khối `## System prompt` và `## User prompt`."""
    text = files("lawrag.agent").joinpath(f"prompts/{name}.md").read_text(encoding="utf-8")
    system_marker, user_marker = "## System prompt\n", "\n## User prompt\n"
    start = text.index(system_marker) + len(system_marker)
    split = text.index(user_marker, start)
    return text[start:split].strip(), text[split + len(user_marker) :].strip()
