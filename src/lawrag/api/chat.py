"""Endpoint hỏi đáp: `/invoke`, `/stream` (Server-Sent Events), `/resume` (HITL).

Mỗi phiên một `session_id`, dùng làm `thread_id` của checkpointer. Khách (không có cookie đăng nhập)
hỏi được như trước; người đăng nhập thì hội thoại thuộc về tài khoản, có lịch sử (`messages`) và rate
limit đếm theo tài khoản. Câu chạy xong ghi một dòng `query_logs`; câu không trả lời được thì node
`record_escalation` của graph đã ghi `escalations`.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, Request
from langgraph.types import Command
from sse_starlette import EventSourceResponse

from lawrag.agent.graph import resume_question, run_config, run_question
from lawrag.agent.state import new_state
from lawrag.api.auth import AuthUser, current_user
from lawrag.api.conversations import (
    claim_session,
    is_run_failure,
    record_failed_turn,
    record_turn,
)
from lawrag.api.deps import client_ip, runtime_of
from lawrag.api.events import step_payload
from lawrag.api.metrics import observe_answer, observe_failure
from lawrag.api.querylog import (
    UsageCounter,
    fail_pending_query_log,
    finish_pending_query_log,
    link_escalation,
    write_failed_query_log,
    write_query_log,
)
from lawrag.api.runtime import Runtime, ServiceError, error_code, raise_mapped, service_error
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


def check_rate(runtime: Runtime, request: Request, user: AuthUser | None) -> None:
    """Đếm một câu hỏi; vượt hạn mức thì 429 (#22).

    Hai bộ đếm: mỗi tài khoản (`rate_limit_questions`) và tổng mọi câu hỏi từ một IP, của khách lẫn
    tài khoản (`rate_limit_per_ip`, rộng hơn vì cả phòng cùng wifi hay sau proxy chung một IP công
    khai). Tài khoản phải qua cả hai; khách chỉ có bộ đếm theo IP. Không đếm theo `session_id`: id đó
    do khách tự gửi, mỗi câu một id ngẫu nhiên là mỗi câu một bộ đếm mới, không bao giờ bị chặn."""
    ip = client_ip(request, trust_proxy=runtime.settings.api_trust_proxy_headers)
    decision = runtime.limiter.hit(f"u:{user.id}") if user else None
    # Tài khoản đã hết lượt thì không trừ thêm vào bộ đếm chung của IP
    if decision is None or decision.allowed:
        decision = runtime.ip_limiter.hit(f"ip:{ip}")
    if not decision.allowed:
        raise ServiceError(
            429,
            f"hỏi quá nhiều, thử lại sau {decision.retry_after_s} giây",
            retry_after_s=decision.retry_after_s,
        )


def _finish(
    runtime: Runtime,
    user: AuthUser | None,
    session_id: str,
    text: str,
    state: dict[str, Any],
    start: float,
    usage: UsageCounter,
    *,
    resumed: bool = False,
) -> Answer:
    """Dựng `Answer`, ghi `query_logs` và lịch sử hội thoại của tài khoản. `text` là câu hỏi, hoặc câu
    bổ sung khi `resumed`. Câu dừng ở hỏi lại cũng ghi ngay (`awaiting`); `/resume` xong thì cập nhật
    chính dòng đó thay vì ghi dòng mới (review #129 B2)."""
    seconds = time.perf_counter() - start
    latency_ms = int(seconds * 1000)
    answer = answer_from_state(session_id, state, latency_ms=latency_ms)
    observe_answer(resumed=resumed, outcome=answer.outcome, seconds=seconds)
    asked = answer.clarify_question if answer.awaiting_reply else None
    common = {
        "latency_ms": latency_ms,
        "usage": usage,
        "answer": answer.model_dump_json(),
        "clarify_question": asked,
    }
    if resumed:
        log_id = finish_pending_query_log(runtime.engine, session_id, state, reply=text, **common)
    else:
        log_id = write_query_log(runtime.engine, session_id, state, **common)
    link_escalation(runtime.engine, state, log_id)
    if not answer.awaiting_reply:
        # Mã để đánh giá câu trả lời (POST /feedback/answers); None khi không ghi được nhật ký. Câu
        # đang chờ bổ sung chưa có câu trả lời nên chưa đánh giá được.
        answer = answer.model_copy(update={"answer_id": log_id})
    record_turn(runtime.engine, user, session_id, text, answer)
    return answer


def _log_failure(
    runtime: Runtime,
    session_id: str,
    text: str,
    exc: BaseException,
    start: float,
    usage: UsageCounter,
    *,
    resumed: bool = False,
) -> None:
    """Câu chạy lỗi: ghi một dòng `query_logs` có mã lỗi (review #129 B3). Lượt bổ sung (`resumed`)
    lỗi thì cập nhật dòng đang chờ của phiên, không ghi câu bổ sung thành một câu hỏi mới."""
    observe_failure(resumed=resumed)
    error = error_code(exc)
    latency_ms = int((time.perf_counter() - start) * 1000)
    if resumed and fail_pending_query_log(
        runtime.engine, session_id, text, error=error, latency_ms=latency_ms, usage=usage
    ):
        return
    write_failed_query_log(
        runtime.engine, session_id, text, error=error, latency_ms=latency_ms, usage=usage
    )


@router.post("/invoke", response_model=Answer)
def invoke(body: AskRequest, request: Request) -> Answer:
    """Hỏi một câu, chờ câu trả lời đầy đủ."""
    runtime = runtime_of(request)
    user = current_user(request)
    check_rate(runtime, request, user)
    session_id = body.session_id or new_session_id()
    claim_session(runtime, session_id, user, create=True)
    usage = UsageCounter()
    start = time.perf_counter()
    try:
        graph = runtime.graph()
        state = run_question(
            graph,
            body.question,
            thread_id=session_id,
            callbacks=[*runtime.trace_callbacks, usage],
            tags=["api"],
            session_id=session_id,
        )
    except Exception as exc:
        record_failed_turn(runtime.engine, user, session_id, body.question)
        _log_failure(runtime, session_id, body.question, exc, start, usage)
        raise_mapped(exc)
    return _finish(runtime, user, session_id, body.question, state, start, usage)


@router.post("/resume", response_model=Answer)
def resume(body: ResumeRequest, request: Request) -> Answer:
    """Gửi câu trả lời cho câu hỏi lại của một phiên đang dừng ở `ask_user`, chạy tiếp graph."""
    runtime = runtime_of(request)
    user = current_user(request)
    # Không trừ hạn mức: chỉ chạy khi phiên đang dừng chờ bổ sung, lượt hỏi gây ra lần dừng đã tính
    claim_session(runtime, body.session_id, user, create=False)
    usage = UsageCounter()
    start = time.perf_counter()
    try:
        graph = runtime.graph()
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
        # 409 (phiên không chờ) là từ chối yêu cầu, không phải câu bổ sung chạy hỏng: không ghi
        if is_run_failure(exc):
            record_failed_turn(runtime.engine, user, body.session_id, body.reply)
            _log_failure(runtime, body.session_id, body.reply, exc, start, usage, resumed=True)
        raise_mapped(exc)
    return _finish(runtime, user, body.session_id, body.reply, state, start, usage, resumed=True)


def _sse(event: str, data: str) -> dict[str, str]:
    return {"event": event, "data": data}


def _run_events(
    runtime: Runtime,
    user: AuthUser | None,
    session_id: str,
    text: str,
    graph: Any,
    run_input: Any,
    *,
    resumed: bool,
    tags: list[str],
) -> Iterator[dict[str, str]]:
    """Chạy graph và phát SSE: `step` sau mỗi node, cuối cùng `result` (dạng `Answer`) hoặc `error`
    (dạng `ErrorOut`). Dùng chung cho `/stream` (câu hỏi mới) và `/resume/stream` (`Command(resume=…)`
    chạy tiếp từ chỗ dừng). Câu chạy lỗi vẫn ghi lượt hỏi và `query_logs` như bản không stream."""
    usage = UsageCounter()
    start = time.perf_counter()
    config = run_config(
        thread_id=session_id,
        callbacks=[*runtime.trace_callbacks, usage],
        tags=tags,
        session_id=session_id,
    )
    try:
        interrupts: Any = ()
        for chunk in graph.stream(run_input, config, stream_mode="updates"):
            for node, update in chunk.items():
                if node == "__interrupt__":
                    interrupts = update
                    continue
                payload = step_payload(node, update)
                if payload is not None:
                    yield _sse("step", json.dumps(payload, ensure_ascii=False, default=str))
        state = {**graph.get_state(config).values, "__interrupt__": interrupts}
        answer = _finish(runtime, user, session_id, text, state, start, usage, resumed=resumed)
    except Exception as exc:
        record_failed_turn(runtime.engine, user, session_id, text)
        _log_failure(runtime, session_id, text, exc, start, usage, resumed=resumed)
        mapped = service_error(exc)
        if mapped is None:
            log.exception("lỗi khi chạy graph trên luồng SSE")
        error = ErrorOut(
            status=mapped.status if mapped else 500,
            detail=mapped.detail if mapped else f"lỗi nội bộ: {type(exc).__name__}",
        )
        yield _sse("error", error.model_dump_json())
        return
    yield _sse("result", answer.model_dump_json())


@router.post("/stream")
def stream(body: AskRequest, request: Request) -> EventSourceResponse:
    """Như `/invoke` nhưng trả Server-Sent Events: `step` sau mỗi node, cuối cùng `result` (dạng
    `Answer`) hoặc `error` (dạng `ErrorOut`). Lỗi trước khi chạy (401, 404, 429, 503 khi chưa dựng
    được graph) trả thẳng mã HTTP như `/invoke`."""
    runtime = runtime_of(request)
    user = current_user(request)
    check_rate(runtime, request, user)
    session_id = body.session_id or new_session_id()
    claim_session(runtime, session_id, user, create=True)
    try:
        graph = runtime.graph()
    except Exception as exc:
        record_failed_turn(runtime.engine, user, session_id, body.question)
        _log_failure(runtime, session_id, body.question, exc, time.perf_counter(), UsageCounter())
        raise
    events = _run_events(
        runtime,
        user,
        session_id,
        body.question,
        graph,
        new_state(body.question),
        resumed=False,
        tags=["api", "stream"],
    )
    return EventSourceResponse(events, ping=SSE_PING_S)


@router.post("/resume/stream")
def resume_stream(body: ResumeRequest, request: Request) -> EventSourceResponse:
    """Như `/resume` nhưng trả Server-Sent Events như `/stream` (review #129 B8): sau khi bổ sung,
    graph chạy lại cả vòng truy xuất nên người dùng cần thấy từng bước, và qua Cloudflare Quick Tunnel
    một request không trả byte nào khoảng 100 giây bị cắt (524); ping 15 giây giữ kết nối. Phiên không
    chờ bổ sung thì trả thẳng 409 trước khi mở luồng."""
    runtime = runtime_of(request)
    user = current_user(request)
    # Không trừ hạn mức, như /resume
    claim_session(runtime, body.session_id, user, create=False)
    try:
        graph = runtime.graph()
        snapshot = graph.get_state(run_config(thread_id=body.session_id))
    except Exception as exc:
        record_failed_turn(runtime.engine, user, body.session_id, body.reply)
        _log_failure(
            runtime,
            body.session_id,
            body.reply,
            exc,
            time.perf_counter(),
            UsageCounter(),
            resumed=True,
        )
        raise_mapped(exc)
    if not snapshot.interrupts:
        raise ServiceError(
            409, "phiên không chờ câu trả lời; gửi câu hỏi mới vào /invoke hoặc /stream"
        )
    events = _run_events(
        runtime,
        user,
        body.session_id,
        body.reply,
        graph,
        Command(resume=body.reply),
        resumed=True,
        tags=["api", "stream", "resume"],
    )
    return EventSourceResponse(events, ping=SSE_PING_S)
