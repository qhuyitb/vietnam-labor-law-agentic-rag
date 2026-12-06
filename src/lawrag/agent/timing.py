"""Đo thời gian từng node của graph và từng lượt gọi LLM trong node, cho một câu hỏi.

`NodeTimer` là callback của LangChain: gắn vào `callbacks` của lượt chạy, không đổi graph,
state hay câu trả lời. Node được nhận ra qua sự kiện chain có tên trùng `langgraph_node` và tag
`graph:step:N` (chain lồng bên trong node như `with_structured_output` không tính). Lượt gọi LLM
gán cho node đang chạy theo metadata `langgraph_node`. Phần thời gian node không nằm trong LLM là
tool, embedding, rerank, truy vấn cơ sở dữ liệu và xử lý trong node.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterable
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult

FIELDS = ("calls", "s", "llm_calls", "llm_s", "prompt_tokens", "completion_tokens")
SECONDS = {"s", "llm_s"}


def _node_name(
    name: str | None, metadata: dict[str, Any] | None, tags: list[str] | None
) -> str | None:
    """Tên node nếu sự kiện chain là chính node của graph, không phải chain lồng bên trong."""
    node = (metadata or {}).get("langgraph_node")
    if node and name == node and any(t.startswith("graph:step:") for t in tags or []):
        return node
    return None


def _usage(response: LLMResult) -> tuple[int, int]:
    """Token vào/ra của một lượt gọi: đọc `usage_metadata` của message, không có thì `llm_output`."""
    prompt = completion = 0
    for generations in response.generations:
        for gen in generations:
            usage = getattr(getattr(gen, "message", None), "usage_metadata", None) or {}
            prompt += usage.get("input_tokens", 0)
            completion += usage.get("output_tokens", 0)
    if not (prompt or completion):
        usage = (response.llm_output or {}).get("token_usage") or {}
        prompt, completion = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
    return prompt or 0, completion or 0


class NodeTimer(BaseCallbackHandler):
    """Cộng dồn theo node: số lần chạy, giây, số lượt LLM, giây LLM, token vào/ra."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._nodes: dict[UUID, tuple[str, float]] = {}
        self._llms: dict[UUID, tuple[str, float]] = {}
        self.stats: dict[str, dict[str, float]] = {}

    def _add(self, node: str, **values: float) -> None:
        entry = self.stats.setdefault(node, dict.fromkeys(FIELDS, 0))
        for key, value in values.items():
            entry[key] += value

    def on_chain_start(
        self,
        serialized: dict[str, Any] | None,
        inputs: Any,
        *,
        run_id: UUID,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        node = _node_name(kwargs.get("name"), metadata, tags)
        if node:
            with self._lock:
                self._nodes[run_id] = (node, time.perf_counter())

    def _end_node(self, run_id: UUID) -> None:
        with self._lock:
            started = self._nodes.pop(run_id, None)
            if started:
                self._add(started[0], calls=1, s=time.perf_counter() - started[1])

    def on_chain_end(self, outputs: Any, *, run_id: UUID, **kwargs: Any) -> None:
        self._end_node(run_id)

    def on_chain_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        # Cả `interrupt()` của ask_user đi đường này: vẫn tính thời gian node đã chạy
        self._end_node(run_id)

    def _start_llm(self, run_id: UUID, metadata: dict[str, Any] | None) -> None:
        with self._lock:
            node = (metadata or {}).get("langgraph_node") or "-"
            self._llms[run_id] = (node, time.perf_counter())

    def on_chat_model_start(
        self,
        serialized: dict[str, Any] | None,
        messages: Any,
        *,
        run_id: UUID,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        self._start_llm(run_id, metadata)

    def on_llm_start(
        self,
        serialized: dict[str, Any] | None,
        prompts: list[str],
        *,
        run_id: UUID,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        self._start_llm(run_id, metadata)

    def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        prompt, completion = _usage(response)
        with self._lock:
            started = self._llms.pop(run_id, None)
            if started:
                self._add(
                    started[0],
                    llm_calls=1,
                    llm_s=time.perf_counter() - started[1],
                    prompt_tokens=prompt,
                    completion_tokens=completion,
                )

    def on_llm_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        with self._lock:
            started = self._llms.pop(run_id, None)
            if started:
                self._add(started[0], llm_calls=1, llm_s=time.perf_counter() - started[1])

    def summary(self) -> dict[str, dict[str, float]]:
        """Bảng theo node để ghi vào dòng jsonl; giây làm tròn 3 chữ số."""
        with self._lock:
            return {
                node: {k: round(v, 3) if k in SECONDS else int(v) for k, v in entry.items()}
                for node, entry in self.stats.items()
            }


def aggregate(timings: Iterable[dict[str, dict[str, float]]]) -> dict[str, dict[str, float]]:
    """Cộng bảng theo node của nhiều câu; thêm `questions` = số câu có chạy node đó."""
    total: dict[str, dict[str, float]] = {}
    for timing in timings:
        for node, entry in timing.items():
            acc = total.setdefault(node, {**dict.fromkeys(FIELDS, 0), "questions": 0})
            acc["questions"] += 1
            for key in FIELDS:
                acc[key] += entry.get(key, 0)
    return total
