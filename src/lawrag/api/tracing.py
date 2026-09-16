"""Ghi trace của một câu hỏi vào Langfuse tự host (server v2) bằng client cấp thấp của SDK v2.

Vì sao tự viết (deviations #16): server Langfuse v2 chỉ nhận SDK v2, mà bộ tích hợp LangChain của
SDK v2 import `langchain.callbacks` — module LangChain 1.x đã bỏ. Client cấp thấp
(`Langfuse().trace / span / generation`) của SDK v2 vẫn chạy, nên tracer này là một callback
`langchain_core` nhỏ chuyển sự kiện của graph sang ba loại đối tượng đó:

- mỗi lần chạy graph (hỏi hoặc resume) = một **trace**, `session_id` là `thread_id` để gom cả
  hội thoại, tên là câu hỏi;
- mỗi node của LangGraph (sự kiện chain có `metadata["langgraph_node"]`) = một **span**;
- mỗi lượt gọi chat model = một **generation** nằm dưới span của node gọi nó, kèm prompt, đầu ra
  (cả tool call), tên mô hình và token vào/ra;
- khi xong, trace được cập nhật `outcome`, số lượt tool, số vòng, và mỗi lượt tool trong
  `tool_trace` thành một **event** (tool chạy qua `run_tool` trực tiếp nên không có callback riêng).

Mọi lời gọi Langfuse đều bọc try/except: tracing hỏng không bao giờ được làm hỏng câu trả lời.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import BaseMessage

log = logging.getLogger(__name__)

MAX_TEXT = 4000


def _clip(text: Any, limit: int = MAX_TEXT) -> str:
    text = text if isinstance(text, str) else str(text)
    return text if len(text) <= limit else text[:limit] + " […]"


def _message_dict(message: BaseMessage) -> dict[str, Any]:
    out: dict[str, Any] = {"role": message.type, "content": _clip(message.content)}
    tool_calls = getattr(message, "tool_calls", None)
    if tool_calls:
        out["tool_calls"] = [{"name": c.get("name"), "args": c.get("args")} for c in tool_calls]
    return out


def _safe(fn):  # noqa: ANN001, ANN202 - decorator nội bộ
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except Exception:  # noqa: BLE001 - tracing không được làm hỏng luồng chính
            log.debug("Langfuse tracing lỗi ở %s", fn.__name__, exc_info=True)
            return None

    return wrapper


class LangfuseTracer(BaseCallbackHandler):
    """Callback cho một lần chạy graph. Tạo mới mỗi lần hỏi / resume, gọi `finish` khi xong."""

    raise_error = False

    def __init__(self, client: Any, *, thread_id: str, question: str = "") -> None:
        super().__init__()
        self.client = client
        self.trace_id = uuid.uuid4().hex
        self.trace = None
        self._parents: dict[UUID, UUID | None] = {}
        self._spans: dict[UUID, Any] = {}
        self._generations: dict[UUID, Any] = {}
        self._start(thread_id, question)

    # ---- trace -----------------------------------------------------------------

    @_safe
    def _start(self, thread_id: str, question: str) -> None:
        self.trace = self.client.trace(
            id=self.trace_id,
            name=_clip(question, 200) or "resume",
            session_id=thread_id,
            input={"question": question} if question else None,
        )

    def _parent_observation(self, run_id: UUID | None) -> Any:
        """Span gần nhất phía trên run này; không có thì gắn thẳng vào trace."""
        current = run_id
        while current is not None:
            if current in self._spans:
                return self._spans[current]
            current = self._parents.get(current)
        return self.trace

    # ---- node của graph ----------------------------------------------------------

    @_safe
    def on_chain_start(
        self,
        serialized: dict[str, Any] | None,
        inputs: Any,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        self._parents[run_id] = parent_run_id
        node = (metadata or {}).get("langgraph_node")
        name = kwargs.get("name")
        # Chỉ lấy run cấp node (tên run trùng tên node), bỏ các runnable con bên trong node
        if not node or name != node or self.trace is None:
            return
        parent = self._parent_observation(parent_run_id)
        self._spans[run_id] = parent.span(
            name=node,
            metadata={"step": (metadata or {}).get("langgraph_step")},
        )

    @_safe
    def on_chain_end(self, outputs: Any, *, run_id: UUID, **kwargs: Any) -> None:
        span = self._spans.pop(run_id, None)
        if span is None:
            return
        keys = sorted(outputs.keys()) if isinstance(outputs, dict) else None
        span.end(output={"updated": keys} if keys is not None else _clip(outputs, 500))

    @_safe
    def on_chain_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        span = self._spans.pop(run_id, None)
        if span is not None:
            span.end(level="ERROR", status_message=_clip(repr(error), 500))

    # ---- lượt gọi LLM -------------------------------------------------------------

    @_safe
    def on_chat_model_start(
        self,
        serialized: dict[str, Any] | None,
        messages: list[list[BaseMessage]],
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        self._parents[run_id] = parent_run_id
        if self.trace is None:
            return
        meta = metadata or {}
        model = meta.get("ls_model_name") or (serialized or {}).get("kwargs", {}).get("model_name")
        parent = self._parent_observation(parent_run_id)
        self._generations[run_id] = parent.generation(
            name=meta.get("langgraph_node") or "llm",
            model=model,
            input=[_message_dict(m) for m in (messages[0] if messages else [])],
            model_parameters={
                k: meta[k] for k in ("ls_temperature", "ls_max_tokens") if meta.get(k) is not None
            },
        )

    @_safe
    def on_llm_end(self, response: Any, *, run_id: UUID, **kwargs: Any) -> None:
        generation = self._generations.pop(run_id, None)
        if generation is None:
            return
        message = None
        try:
            message = response.generations[0][0].message
        except (AttributeError, IndexError):
            pass
        output: Any = _message_dict(message) if message is not None else None
        usage_meta = getattr(message, "usage_metadata", None) or {}
        usage = None
        if usage_meta:
            usage = {
                "input": int(usage_meta.get("input_tokens", 0) or 0),
                "output": int(usage_meta.get("output_tokens", 0) or 0),
                "unit": "TOKENS",
            }
        generation.end(output=output, usage=usage)

    @_safe
    def on_llm_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        generation = self._generations.pop(run_id, None)
        if generation is not None:
            generation.end(level="ERROR", status_message=_clip(repr(error), 500))

    # ---- kết thúc -----------------------------------------------------------------

    @_safe
    def finish(self, state: dict[str, Any], *, interrupted: str | None = None) -> None:
        """Ghi kết quả cuối vào trace, mỗi lượt tool thành một event, rồi đẩy dữ liệu lên server."""
        if self.trace is None:
            return
        for record in state.get("tool_trace", []) or []:
            self.trace.event(
                name=f"tool:{record.name}",
                input=record.args,
                output=record.summary,
                metadata={"cached": record.cached, "iteration": record.iteration},
            )
        self.trace.update(
            input={"question": state.get("question", "")},
            output={"answer": _clip(state.get("final_answer", "")), "interrupt": interrupted},
            metadata={
                "outcome": state.get("outcome"),
                "route_label": state.get("route_label"),
                "as_of": str(state["as_of"]) if state.get("as_of") else None,
                "tool_calls": state.get("tool_call_count", 0),
                "iterations": state.get("iteration", 0),
                "citations": len(state.get("citations", []) or []),
            },
            tags=[t for t in (state.get("outcome"), state.get("route_label")) if t],
        )
        self.client.flush()


def make_client(public_key: str, secret_key: str, host: str) -> Any:
    """Client Langfuse v2; import lười để module import được cả khi chưa cài SDK."""
    from langfuse import Langfuse

    return Langfuse(public_key=public_key, secret_key=secret_key, host=host)
