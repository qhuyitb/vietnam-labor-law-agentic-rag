"""Client HTTP gọi backend FastAPI. UI không tự gọi LLM hay truy xuất.

Tách thành lớp riêng để test giao diện thay bằng bản giả (`tests/ui`). `stream()` đọc
Server-Sent Events của `/stream` và trả từng sự kiện `(event, data)`; `answer` cuối cùng là toàn
bộ `AnswerResponse` dạng dict.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import httpx

DEFAULT_TIMEOUT = 300.0


def parse_sse(lines: Iterator[str]) -> Iterator[tuple[str, dict[str, Any]]]:
    """Ghép các dòng `event:` / `data:` thành sự kiện; dòng trống kết thúc một sự kiện."""
    event: str | None = None
    data: list[str] = []
    for line in lines:
        line = line.rstrip("\r\n")
        if not line:
            if event and data:
                try:
                    yield event, json.loads("".join(data))
                except json.JSONDecodeError:
                    pass
            event, data = None, []
            continue
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data.append(line[5:].strip())
    if event and data:
        try:
            yield event, json.loads("".join(data))
        except json.JSONDecodeError:
            pass


class BackendClient:
    def __init__(self, base_url: str, timeout: float = DEFAULT_TIMEOUT):
        self.base_url = base_url.rstrip("/")
        self._http = httpx.Client(base_url=self.base_url, timeout=timeout)

    def health(self) -> dict[str, Any]:
        return self._http.get("/health").json()

    def status(self) -> dict[str, Any]:
        return self._http.get("/status").json()

    def invoke(
        self, question: str, *, thread_id: str | None, chat_history: list[dict[str, str]]
    ) -> dict[str, Any]:
        r = self._http.post(
            "/invoke",
            json={"question": question, "thread_id": thread_id, "chat_history": chat_history},
        )
        r.raise_for_status()
        return r.json()

    def stream(
        self, question: str, *, thread_id: str | None, chat_history: list[dict[str, str]]
    ) -> Iterator[tuple[str, dict[str, Any]]]:
        with self._http.stream(
            "POST",
            "/stream",
            json={"question": question, "thread_id": thread_id, "chat_history": chat_history},
        ) as r:
            r.raise_for_status()
            yield from parse_sse(r.iter_lines())

    def resume(self, thread_id: str, answer: str) -> dict[str, Any]:
        r = self._http.post("/resume", json={"thread_id": thread_id, "answer": answer})
        r.raise_for_status()
        return r.json()

    def escalations(
        self, *, reason: str | None = None, resolved: bool | None = None, limit: int = 200
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"limit": limit}
        if reason:
            params["reason"] = reason
        if resolved is not None:
            params["resolved"] = str(resolved).lower()
        return self._http.get("/escalations", params=params).json()

    def resolve(self, escalation_id: int) -> dict[str, Any]:
        r = self._http.post(f"/escalations/{escalation_id}/resolve")
        r.raise_for_status()
        return r.json()
