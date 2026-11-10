"""Ghi `query_logs`: mỗi câu hỏi chạy xong một dòng, nguồn số liệu vận hành của đề cương mục 4.6.

Câu dừng ở `ask_user` chưa ghi; dòng được ghi khi `/resume` chạy xong câu đó. Vì API không giữ
state giữa hai request, `latency_ms` và token của dòng đó chỉ tính lượt `/resume`, còn số vòng truy
xuất và số lượt tool đọc từ state nên tính cả hai lượt. Ghi lỗi chỉ log cảnh báo, không làm mất câu
trả lời của người dùng.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from lawrag.agent.state import State
from lawrag.storage.models import QueryLog
from lawrag.storage.models import Session as SessionRow

log = logging.getLogger(__name__)


class UsageCounter(BaseCallbackHandler):
    """Callback đếm lượt gọi LLM và token của một request (usage do vLLM trả, có thì cộng)."""

    def __init__(self) -> None:
        self.llm_calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self._lock = threading.Lock()

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        prompt, completion = _usage(response)
        with self._lock:
            self.llm_calls += 1
            self.prompt_tokens += prompt
            self.completion_tokens += completion


def _usage(response: LLMResult) -> tuple[int, int]:
    prompt = completion = 0
    for generations in response.generations:
        for g in generations:
            meta = getattr(getattr(g, "message", None), "usage_metadata", None)
            if meta:
                prompt += meta.get("input_tokens", 0)
                completion += meta.get("output_tokens", 0)
    if prompt or completion:
        return prompt, completion
    usage = (response.llm_output or {}).get("token_usage") or {}
    return usage.get("prompt_tokens", 0) or 0, usage.get("completion_tokens", 0) or 0


def query_log_row(
    session_id: str,
    state: State,
    *,
    latency_ms: int,
    usage: UsageCounter,
    answer: str | None = None,
) -> QueryLog:
    """Một dòng `query_logs` từ state đã kết thúc. Số vòng truy xuất là số lần grade_context chấm
    (`grade_log` cộng dồn qua cả lần hỏi lại, còn `iteration` bị `ask_user` đặt lại về 0)."""
    return QueryLog(
        session_id=session_id,
        question=state["question"],
        standalone_question=state.get("standalone_question"),
        route_label=state.get("route_label"),
        outcome=state.get("outcome") or "",
        iterations=len(state.get("grade_log") or []),
        tool_calls=len(state.get("tool_trace") or []),
        llm_calls=usage.llm_calls,
        prompt_tokens=usage.prompt_tokens,
        completion_tokens=usage.completion_tokens,
        latency_ms=latency_ms,
        citation_count=len(state.get("citations") or []),
        answer=answer,
    )


def _ensure_session(engine: Engine, session_id: str) -> None:
    with Session(engine) as db:
        if db.get(SessionRow, session_id) is not None:
            return
        db.add(SessionRow(session_id=session_id))
        try:
            db.commit()
        except IntegrityError:  # bản sao khác vừa tạo cùng phiên
            db.rollback()


def write_query_log(
    engine: Engine | None,
    session_id: str,
    state: State,
    *,
    latency_ms: int,
    usage: UsageCounter,
    answer: str | None = None,
) -> int | None:
    """Ghi một dòng, trả `id`; không có engine hoặc ghi lỗi thì trả None. `answer` là JSON `Answer`
    đã trả cho người dùng."""
    if engine is None:
        return None
    try:
        _ensure_session(engine, session_id)
        with Session(engine) as db:
            row = query_log_row(
                session_id, state, latency_ms=latency_ms, usage=usage, answer=answer
            )
            db.add(row)
            db.commit()
            return row.id
    except Exception:  # lỗi ghi log không được làm hỏng câu trả lời
        log.warning("không ghi được query_logs", exc_info=True)
        return None
