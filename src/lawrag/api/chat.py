"""Endpoint hỏi đáp: `/invoke`, `/stream` (Server-Sent Events), `/resume` (HITL).

Mỗi phiên một `session_id`, dùng làm `thread_id` của checkpointer. Câu chạy xong ghi một dòng
`query_logs`; câu không trả lời được thì node `record_escalation` của graph đã ghi `escalations`.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, Request
from sse_starlette import EventSourceResponse

from lawrag.agent.graph import resume_question, run_config, run_question
from lawrag.agent.state import new_state
from lawrag.api.events import step_payload
from lawrag.api.querylog import UsageCounter, write_query_log
from lawrag.api.runtime import Runtime, ServiceError, raise_mapped, service_error
from lawrag.api.schemas import (
    Answer,
    AskRequest,
    ErrorOut,
    ResumeRequest,
    answer_from_state,
    new_session_id,
)

log = logging.getLogger(__name__)

# Giây giữa hai sự kiện ping trên /stream, để tunnel và proxy không cắt kết nối khi một bước chạy lâu
SSE_PING_S = 15

router = APIRouter(tags=["chat"])


def runtime_of(request: Request) -> Runtime:
    return request.app.state.runtime


def client_ip(request: Request, *, trust_proxy: bool) -> str:
    """IP người hỏi; sau Cloudflare Tunnel thì IP kết nối là của cloudflared nên đọc header."""
    if trust_proxy:
        forwarded = (
            request.headers.get("cf-connecting-ip")
            or request.headers.get("x-forwarded-for", "").split(",")[0]
        )
        if forwarded.strip():
            return forwarded.strip()
    return request.client.host if request.client else "unknown"


def check_rate(runtime: Runtime, request: Request, session_id: str | None) -> None:
    """Đếm một câu hỏi theo `session_id`, không có thì theo IP; vượt thì 429 (#22)."""
    if session_id:
        key = f"s:{session_id}"
    else:
        key = f"ip:{client_ip(request, trust_proxy=runtime.settings.api_trust_proxy_headers)}"
    decision = runtime.limiter.hit(key)
    if not decision.allowed:
        raise ServiceError(
            429,
            f"hỏi quá nhiều, thử lại sau {decision.retry_after_s} giây",
            retry_after_s=decision.retry_after_s,
        )


def _finish(
    runtime: Runtime, session_id: str, state: dict[str, Any], start: float, usage: UsageCounter
) -> Answer:
    latency_ms = int((time.perf_counter() - start) * 1000)
    answer = answer_from_state(session_id, state, latency_ms=latency_ms)
    if not answer.awaiting_reply:
        write_query_log(runtime.engine, session_id, state, latency_ms=latency_ms, usage=usage)
    return answer


@router.post("/invoke", response_model=Answer)
def invoke(body: AskRequest, request: Request) -> Answer:
    """Hỏi một câu, chờ câu trả lời đầy đủ."""
    runtime = runtime_of(request)
    check_rate(runtime, request, body.session_id)
    session_id = body.session_id or new_session_id()
    graph = runtime.graph()
    usage = UsageCounter()
    start = time.perf_counter()
    try:
        state = run_question(
            graph,
            body.question,
            thread_id=session_id,
            callbacks=[*runtime.trace_callbacks, usage],
            tags=["api"],
            session_id=session_id,
        )
    except Exception as exc:
        raise_mapped(exc)
    return _finish(runtime, session_id, state, start, usage)


@router.post("/resume", response_model=Answer)
def resume(body: ResumeRequest, request: Request) -> Answer:
    """Gửi câu trả lời cho câu hỏi lại của một phiên đang dừng ở `ask_user`, chạy tiếp graph."""
    runtime = runtime_of(request)
    check_rate(runtime, request, body.session_id)
    graph = runtime.graph()
    usage = UsageCounter()
    start = time.perf_counter()
    try:
        snapshot = graph.get_state(run_config(thread_id=body.session_id))
        if not snapshot.interrupts:
            raise ServiceError(
                409, "phiên không chờ câu trả lời; gửi câu hỏi mới vào /invoke hoặc /stream"
            )
        state = resume_question(
            graph,
            body.reply,
            thread_id=body.session_id,
            callbacks=[*runtime.trace_callbacks, usage],
        )
    except Exception as exc:
        raise_mapped(exc)
    return _finish(runtime, body.session_id, state, start, usage)


def _sse(event: str, data: str) -> dict[str, str]:
    return {"event": event, "data": data}


@router.post("/stream")
def stream(body: AskRequest, request: Request) -> EventSourceResponse:
    """Như `/invoke` nhưng trả Server-Sent Events: `step` sau mỗi node, cuối cùng `result` (dạng
    `Answer`) hoặc `error` (dạng `ErrorOut`). Lỗi trước khi chạy (429, 503 khi chưa dựng được graph)
    trả thẳng mã HTTP như `/invoke`."""
    runtime = runtime_of(request)
    check_rate(runtime, request, body.session_id)
    session_id = body.session_id or new_session_id()
    graph = runtime.graph()

    def events() -> Iterator[dict[str, str]]:
        usage = UsageCounter()
        start = time.perf_counter()
        config = run_config(
            thread_id=session_id,
            callbacks=[*runtime.trace_callbacks, usage],
            tags=["api", "stream"],
            session_id=session_id,
        )
        try:
            interrupts: Any = ()
            for chunk in graph.stream(new_state(body.question), config, stream_mode="updates"):
                for node, update in chunk.items():
                    if node == "__interrupt__":
                        interrupts = update
                        continue
                    payload = step_payload(node, update)
                    if payload is not None:
                        yield _sse("step", json.dumps(payload, ensure_ascii=False, default=str))
            state = {**graph.get_state(config).values, "__interrupt__": interrupts}
            answer = _finish(runtime, session_id, state, start, usage)
        except Exception as exc:
            mapped = service_error(exc)
            if mapped is None:
                log.exception("lỗi khi chạy graph trên /stream")
            error = ErrorOut(
                status=mapped.status if mapped else 500,
                detail=mapped.detail if mapped else f"lỗi nội bộ: {type(exc).__name__}",
            )
            yield _sse("error", error.model_dump_json())
            return
        yield _sse("result", answer.model_dump_json())

    return EventSourceResponse(events(), ping=SSE_PING_S)
