"""Kiểm tra một endpoint LLM có đủ khả năng cho Agent không (TODO GĐ 1, `make llm-check`).

Chạy bốn phép thử lên endpoint đang cấu hình trong `.env` (`LLM_BASE_URL`, `LLM_MODEL`,
`LLM_API_KEY`, `LLM_PROVIDER_KIND`):

1. `chat`: gọi được, có trả lời.
2. `thinking_off`: cờ tắt thinking có tác dụng, câu trả lời không còn khối `<think>`.
3. `structured`: trả đúng JSON theo pydantic schema qua `response_format` kiểu `json_schema`.
4. `tool_call`: gọi đúng tool với đúng tham số khi được đưa danh sách tool.

Dùng để chọn provider lúc dev, và để thử lại trên vLLM tự host trước buổi đánh giá. Kết quả in
ra màn hình; `--out` ghi thêm JSON để dán số liệu vào `docs/notes/llm-setup.md`.
"""

from __future__ import annotations

import argparse
import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from lawrag.agent.llm import StructuredOutputError, chat_model, has_thinking, invoke_structured
from lawrag.config import Settings, get_settings

LEGAL_QUESTION = "Người lao động làm thêm giờ vào ngày nghỉ hằng tuần được trả lương thế nào?"


class RouteProbe(BaseModel):
    """Schema thử, cùng dạng với đầu ra của node route."""

    label: Literal["legal", "ambiguous", "out_of_scope"] = Field(
        description="legal: câu hỏi pháp luật lao động; ambiguous: thiếu thông tin; "
        "out_of_scope: ngoài pháp luật lao động"
    )
    reason: str = Field(description="một câu giải thích ngắn")


class LookupDefinition(BaseModel):
    """Tra định nghĩa một thuật ngữ trong điều "Giải thích từ ngữ" của văn bản pháp luật."""

    term: str = Field(description="thuật ngữ cần tra, ví dụ: người lao động")


@dataclass
class CheckResult:
    name: str
    passed: bool
    seconds: float
    detail: str = ""
    tokens: dict[str, int] = field(default_factory=dict)


def _usage(message: AIMessage | None) -> dict[str, int]:
    usage = getattr(message, "usage_metadata", None) or {}
    return {k: int(usage[k]) for k in ("input_tokens", "output_tokens") if k in usage}


def _timed(name: str, fn: Callable[[], tuple[bool, str, AIMessage | None]]) -> CheckResult:
    start = time.perf_counter()
    try:
        passed, detail, message = fn()
    except Exception as exc:  # noqa: BLE001 - phép thử phải báo lỗi chứ không dừng cả lệnh
        return CheckResult(name, False, time.perf_counter() - start, f"{type(exc).__name__}: {exc}")
    return CheckResult(name, passed, time.perf_counter() - start, detail, _usage(message))


def run_checks(llm: BaseChatModel) -> list[CheckResult]:
    """Chạy bốn phép thử trên một chat model đã dựng sẵn (test truyền mô hình giả vào đây)."""
    shared: dict[str, AIMessage] = {}

    def chat() -> tuple[bool, str, AIMessage | None]:
        reply = llm.invoke([HumanMessage(content="Trả lời đúng một từ: OK")])
        assert isinstance(reply, AIMessage)
        shared["chat"] = reply
        text = reply.content if isinstance(reply.content, str) else str(reply.content)
        return bool(text.strip()), text.strip()[:80], reply

    def thinking_off() -> tuple[bool, str, AIMessage | None]:
        reply = shared.get("chat")
        if reply is None:
            return False, "phép thử chat không chạy được", None
        if has_thinking(reply):
            return False, "vẫn còn khối suy luận: cờ tắt thinking không có tác dụng", reply
        return True, "không có khối <think>", None

    def structured() -> tuple[bool, str, AIMessage | None]:
        messages = [
            SystemMessage(content="Phân loại câu hỏi của người dùng theo schema."),
            HumanMessage(content=LEGAL_QUESTION),
        ]
        try:
            probe = invoke_structured(llm, RouteProbe, messages, retries=0)
        except StructuredOutputError as exc:
            return False, str(exc), None
        return True, f"label={probe.label}", None

    def tool_call() -> tuple[bool, str, AIMessage | None]:
        reply = llm.bind_tools([LookupDefinition]).invoke(
            [
                SystemMessage(content="Dùng tool khi cần tra cứu. Không tự trả lời."),
                HumanMessage(content="Theo Bộ luật Lao động, thế nào là người lao động?"),
            ]
        )
        assert isinstance(reply, AIMessage)
        calls = reply.tool_calls or []
        if not calls:
            return False, "không gọi tool nào", reply
        call = calls[0]
        ok = call["name"] == "LookupDefinition" and bool(str(call["args"].get("term", "")).strip())
        return ok, f"{call['name']}({json.dumps(call['args'], ensure_ascii=False)})", reply

    return [
        _timed("chat", chat),
        _timed("thinking_off", thinking_off),
        _timed("structured", structured),
        _timed("tool_call", tool_call),
    ]


def format_report(settings: Settings, results: list[CheckResult]) -> str:
    lines = [
        f"endpoint: {settings.llm_base_url}",
        f"model:    {settings.llm_model} ({settings.llm_provider_kind})",
        "",
    ]
    for r in results:
        tokens = f" tokens {r.tokens}" if r.tokens else ""
        lines.append(
            f"[{'PASS' if r.passed else 'FAIL'}] {r.name:<13} {r.seconds:6.2f}s  {r.detail}{tokens}"
        )
    passed = sum(r.passed for r in results)
    lines += ["", f"{passed}/{len(results)} phép thử đạt"]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--out", type=Path, help="ghi thêm kết quả dạng JSON ra file này")
    args = parser.parse_args(argv)

    settings = get_settings()
    results = run_checks(chat_model(settings))
    print(format_report(settings, results))
    if args.out:
        payload = {
            "base_url": settings.llm_base_url,
            "model": settings.llm_model,
            "provider_kind": settings.llm_provider_kind,
            "checked_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "results": [asdict(r) for r in results],
        }
        args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
