"""Endpoint hỏi đáp: `/invoke`, `/stream` (Server-Sent Events), `/resume` (HITL).

Mỗi phiên một `session_id`, dùng làm `thread_id` của checkpointer. Khách (không có cookie đăng nhập)
hỏi được như trước; người đăng nhập thì hội thoại thuộc về tài khoản, có lịch sử (`messages`) và rate
limit đếm theo tài khoản. Câu chạy xong ghi một dòng `query_logs`; câu không trả lời được thì node
`record_escalation` của graph đã ghi `escalations`.
"""

from __future__ import annotations

import json
import logging
import re
import secrets
import time
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, Request, Response
from langgraph.types import Command
from sqlalchemy import select
from sqlalchemy.orm import Session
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
from lawrag.storage.models import QueryLog

log = logging.getLogger(__name__)

# Giây giữa hai sự kiện ping trên /stream, để tunnel và proxy không cắt kết nối khi một bước chạy lâu
SSE_PING_S = 15

router = APIRouter(tags=["chat"])

# Cookie khách hợp lệ: đúng dạng `secrets.token_urlsafe(24)` (32 ký tự); sai dạng thì cấp cookie mới
GUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{32}$")
GUEST_QUOTA_HEADER = "X-Guest-Quota-Remaining"


@dataclass
class GuestQuota:
    """Kết quả đếm hạn mức khách của một câu hỏi (#159). `key` là khóa đã trừ lượt, để hoàn khi lượt
    đó lỗi; None khi không trừ (tài khoản, hạn mức tắt, câu trả lời cho câu hỏi lại)."""

    guest_id: str | None = None
    new_cookie: bool = False
    key: str | None = None
    remaining: int | None = None

    def refund(self, runtime: Runtime) -> None:
        if self.key is not None:
            runtime.guest_limiter.refund(self.key)
            self.key = None

    def apply(self, response: Response, runtime: Runtime) -> None:
        """Cấp cookie khách (lần đầu hoặc cookie cũ sai dạng) và header số lượt còn lại."""
        settings = runtime.settings
        if self.guest_id is not None and self.new_cookie:
            response.set_cookie(
                settings.guest_cookie_name,
                self.guest_id,
                max_age=settings.guest_quota_window_s,
                httponly=True,
                secure=settings.auth_cookie_secure,
                samesite="lax",
                path="/",
            )
        if self.remaining is not None:
            response.headers[GUEST_QUOTA_HEADER] = str(self.remaining)


def _guest_id(request: Request, runtime: Runtime) -> tuple[str, bool]:
    """Id khách từ cookie; thiếu hoặc sai dạng thì sinh id mới (cần đặt cookie)."""
    current = request.cookies.get(runtime.settings.guest_cookie_name) or ""
    if GUEST_ID_RE.match(current):
        return current, False
    return secrets.token_urlsafe(24), True


def answers_clarify(runtime: Runtime, session_id: str | None) -> bool:
    """Câu này trả lời một câu hỏi lại: lượt gần nhất của phiên kết thúc bằng `clarify` mà không dừng
    chờ (`awaiting_reply: false`). Lượt đó miễn hạn mức khách; mỗi lần hỏi lại miễn một câu, vì câu
    kế tiếp ghi dòng mới làm lượt gần nhất (#159). Phiên của khách không gắn với cookie (id do client
    sinh), nên ai biết `session_id` cũng dùng được: chấp nhận, vì muốn được miễn thì phải nhận về một
    câu hỏi lại."""
    if not session_id:
        return False
    with Session(runtime.engine) as db:
        last = db.scalars(
            select(QueryLog)
            .where(QueryLog.session_id == session_id)
            .order_by(QueryLog.id.desc())
            .limit(1)
        ).first()
    return last is not None and last.outcome == "clarify" and not last.awaiting


def check_rate(
    runtime: Runtime, request: Request, user: AuthUser | None, session_id: str | None = None
) -> GuestQuota:
    """Đếm một câu hỏi; vượt hạn mức thì 429 (#22).

    Ba bộ đếm: mỗi tài khoản (`rate_limit_questions`), tổng mọi câu hỏi từ một IP của khách lẫn tài
    khoản (`rate_limit_per_ip`, rộng hơn vì cả phòng cùng wifi hay sau proxy chung một IP công khai),
    và hạn mức khách theo cookie khách (`guest_quota_questions`, #159). Không đếm theo `session_id`:
    id đó do khách tự gửi, đổi id là có bộ đếm mới. Hết lượt ở bộ đếm riêng (tài khoản, khách) thì
    không trừ thêm vào bộ đếm IP; bị bộ đếm IP chặn thì hoàn lượt khách vừa trừ. Khách hết hạn mức
    nhận 429 mã `guest_quota` để giao diện mời đăng nhập, khác 429 "hỏi quá nhanh"."""
    ip = client_ip(request, trust_proxy=runtime.settings.api_trust_proxy_headers)
    quota = GuestQuota()
    decision = None
    if user is not None:
        decision = runtime.limiter.hit(f"u:{user.id}")
    else:
        quota.guest_id, quota.new_cookie = _guest_id(request, runtime)
        limit = runtime.settings.guest_quota_questions
        if limit > 0 and not answers_clarify(runtime, session_id):
            quota.key = f"g:{quota.guest_id}"
            guest = runtime.guest_limiter.hit(quota.key)
            quota.remaining = guest.remaining
            if not guest.allowed:
                raise ServiceError(
                    429,
                    f"Bạn đã dùng hết {limit} câu hỏi miễn phí trong 24 giờ. Đăng nhập để hỏi tiếp.",
                    retry_after_s=guest.retry_after_s,
                    code="guest_quota",
                )
    # Tài khoản đã hết lượt thì không trừ thêm vào bộ đếm chung của IP
    if decision is None or decision.allowed:
        decision = runtime.ip_limiter.hit(f"ip:{ip}")
        if not decision.allowed:
            quota.refund(runtime)
    if not decision.allowed:
        raise ServiceError(
            429,
            f"hỏi quá nhiều, thử lại sau {decision.retry_after_s} giây",
            retry_after_s=decision.retry_after_s,
        )
    return quota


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
def invoke(body: AskRequest, request: Request, response: Response) -> Answer:
    """Hỏi một câu, chờ câu trả lời đầy đủ."""
    runtime = runtime_of(request)
    user = current_user(request)
    quota = check_rate(runtime, request, user, body.session_id)
    session_id = body.session_id or new_session_id()
    try:
        claim_session(runtime, session_id, user, create=True)
    except Exception:
        quota.refund(runtime)
        raise
    quota.apply(response, runtime)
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
        # Lượt lỗi (LLM sập, 503, 504...) không tính vào hạn mức khách (#159)
        quota.refund(runtime)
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
    quota: GuestQuota | None = None,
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
        if quota is not None:
            quota.refund(runtime)  # lượt lỗi không tính vào hạn mức khách (#159)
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
    quota = check_rate(runtime, request, user, body.session_id)
    session_id = body.session_id or new_session_id()
    try:
        claim_session(runtime, session_id, user, create=True)
    except Exception:
        quota.refund(runtime)
        raise
    try:
        graph = runtime.graph()
    except Exception as exc:
        quota.refund(runtime)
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
        quota=quota,
    )
    response = EventSourceResponse(events, ping=SSE_PING_S)
    quota.apply(response, runtime)
    return response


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
