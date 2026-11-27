"""Ghi `query_logs`: mỗi câu hỏi một dòng, nguồn số liệu vận hành của đề cương mục 4.6.

- Câu chạy xong: một dòng với `outcome`.
- Câu dừng ở `ask_user` (HITL): ghi ngay khi dừng (`outcome="clarify"`, `awaiting`), `/resume` xong thì
  cập nhật chính dòng đó (kết quả cuối, `reply`, cộng dồn thời gian và token của các lượt). Người dùng
  bỏ đi thì dòng còn `awaiting`, đếm được (review #129 B2).
- Câu chạy lỗi: một dòng `outcome` trống, mã lỗi ở `error` (review #129 B3).

Ghi lỗi chỉ log cảnh báo, không làm mất câu trả lời của người dùng.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Mapping
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from lawrag.agent.nodes.escalation import question_key
from lawrag.agent.state import State
from lawrag.storage.models import Escalation, QueryLog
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
        outcome=state.get("outcome") or None,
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
    clarify_question: str | None = None,
) -> int | None:
    """Ghi một dòng, trả `id`; không có engine hoặc ghi lỗi thì trả None. `answer` là JSON `Answer`
    đã trả cho người dùng. Có `clarify_question` là câu đang dừng ở hỏi lại chờ bổ sung."""
    if engine is None:
        return None
    try:
        _ensure_session(engine, session_id)
        with Session(engine) as db:
            row = query_log_row(
                session_id, state, latency_ms=latency_ms, usage=usage, answer=answer
            )
            if clarify_question is not None:
                row.outcome, row.awaiting, row.clarify_question = "clarify", True, clarify_question
            db.add(row)
            db.commit()
            return row.id
    except Exception:  # lỗi ghi log không được làm hỏng câu trả lời
        log.warning("không ghi được query_logs", exc_info=True)
        return None


def finish_pending_query_log(
    engine: Engine | None,
    session_id: str,
    state: State,
    *,
    reply: str,
    latency_ms: int,
    usage: UsageCounter,
    answer: str | None = None,
    clarify_question: str | None = None,
) -> int | None:
    """`/resume` chạy xong: cập nhật dòng đang chờ mới nhất của phiên thay vì ghi dòng mới, để mỗi
    câu hỏi vẫn là một dòng. Số vòng và số lượt tool đọc từ state (đã cộng dồn qua các lượt), thời
    gian và token cộng thêm lượt này. Lại dừng hỏi lại lần nữa (`clarify_question`) thì dòng vẫn
    chờ. Không thấy dòng đang chờ (ghi lúc dừng bị lỗi) thì ghi dòng mới."""
    if engine is None:
        return None
    try:
        with Session(engine) as db:
            row = db.scalar(
                select(QueryLog)
                .where(QueryLog.session_id == session_id, QueryLog.awaiting.is_(True))
                .order_by(QueryLog.id.desc())
                .limit(1)
            )
            if row is not None:
                run = query_log_row(
                    session_id, state, latency_ms=latency_ms, usage=usage, answer=answer
                )
                row.reply = f"{row.reply}\n{reply}" if row.reply else reply
                row.standalone_question = run.standalone_question or row.standalone_question
                row.iterations, row.tool_calls = run.iterations, run.tool_calls
                row.llm_calls += run.llm_calls
                row.prompt_tokens += run.prompt_tokens
                row.completion_tokens += run.completion_tokens
                row.latency_ms += run.latency_ms
                row.citation_count, row.answer = run.citation_count, answer
                if clarify_question is None:
                    row.outcome, row.awaiting = run.outcome, False
                else:
                    row.outcome, row.clarify_question = "clarify", clarify_question
                db.commit()
                return row.id
    except Exception:
        log.warning("không cập nhật được query_logs của câu đang chờ", exc_info=True)
        return None
    row_id = write_query_log(
        engine,
        session_id,
        state,
        latency_ms=latency_ms,
        usage=usage,
        answer=answer,
        clarify_question=clarify_question,
    )
    if row_id is not None:
        _set_reply(engine, row_id, reply)
    return row_id


def fail_pending_query_log(
    engine: Engine | None,
    session_id: str,
    reply: str,
    *,
    error: str,
    latency_ms: int,
    usage: UsageCounter,
) -> bool:
    """Lượt bổ sung (`/resume`) chạy lỗi: cập nhật dòng đang chờ của phiên (`error`, `reply`,
    `awaiting=false`, cộng thời gian và token) thay vì ghi một "câu hỏi" mới có nội dung là câu bổ sung
    (review #129, vòng 2). Câu hỏi gốc không còn bị tính là người dùng bỏ đi, và tổng số câu hỏi không
    lệch. `outcome` về NULL như mọi dòng có `error` (B3), nên bảng bốn outcome tự loại câu lỗi; câu
    từng dừng hỏi lại vẫn nhận ra nhờ `clarify_question`.

    Trả False khi không có dòng đang chờ hoặc không ghi được: người gọi ghi dòng lỗi mới."""
    if engine is None:
        return False
    try:
        with Session(engine) as db:
            row = db.scalar(
                select(QueryLog)
                .where(QueryLog.session_id == session_id, QueryLog.awaiting.is_(True))
                .order_by(QueryLog.id.desc())
                .limit(1)
            )
            if row is None:
                return False
            row.reply = f"{row.reply}\n{reply}" if row.reply else reply
            row.error, row.awaiting, row.outcome = error, False, None
            row.llm_calls += usage.llm_calls
            row.prompt_tokens += usage.prompt_tokens
            row.completion_tokens += usage.completion_tokens
            row.latency_ms += latency_ms
            db.commit()
            return True
    except Exception:
        log.warning("không cập nhật được query_logs của lượt bổ sung lỗi", exc_info=True)
        return False


def _set_reply(engine: Engine, row_id: int, reply: str) -> None:
    try:
        with Session(engine) as db:
            row = db.get(QueryLog, row_id)
            if row is not None:
                row.reply = reply
                db.commit()
    except Exception:
        log.warning("không ghi được câu bổ sung vào query_logs", exc_info=True)


def write_failed_query_log(
    engine: Engine | None,
    session_id: str,
    question: str,
    *,
    error: str,
    latency_ms: int,
    usage: UsageCounter,
) -> None:
    """Câu chạy lỗi (LLM tắt, quá thời gian, graph hỏng): vẫn một dòng, `outcome` trống, mã lỗi ở
    `error`, kèm thời gian và token đã tốn, để tính được tỷ lệ lỗi và độ sẵn sàng (review #129 B3)."""
    if engine is None:
        return
    try:
        _ensure_session(engine, session_id)
        with Session(engine) as db:
            db.add(
                QueryLog(
                    session_id=session_id,
                    question=question,
                    outcome=None,
                    error=error,
                    llm_calls=usage.llm_calls,
                    prompt_tokens=usage.prompt_tokens,
                    completion_tokens=usage.completion_tokens,
                    latency_ms=latency_ms,
                )
            )
            db.commit()
    except Exception:
        log.warning("không ghi được query_logs của câu chạy lỗi", exc_info=True)


def link_escalation(engine: Engine | None, state: Mapping[str, Any], log_id: int | None) -> None:
    """Nối dòng `escalations` chưa xử lý của câu này với lượt hỏi (`query_logs.id`) vừa ghi.

    Agent ghi hàng đợi trước khi API có `log_id` nên nối ở đây, sau khi ghi nhật ký. Câu trùng được
    gộp thành một dòng nên `query_log_id` luôn trỏ lượt gần nhất. Lỗi chỉ log cảnh báo."""
    reason = state.get("escalation_reason")
    if engine is None or not reason or log_id is None:
        return
    key = question_key(state.get("standalone_question") or state["question"])
    try:
        with Session(engine) as db:
            row = db.scalar(
                select(Escalation)
                .where(
                    Escalation.question_key == key,
                    Escalation.reason == reason,
                    Escalation.resolved.is_(False),
                )
                .order_by(Escalation.id.desc())
                .limit(1)
            )
            if row is not None:
                row.query_log_id = log_id
                db.commit()
    except Exception:
        log.warning("không nối được hàng đợi leo thang với query_logs", exc_info=True)
