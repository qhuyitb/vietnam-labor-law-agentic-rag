"""Lịch sử câu hỏi cho quản trị: danh sách có lọc và chi tiết một câu.

Người hỏi chỉ hiện "Khách" hoặc "Tài khoản #<id>", không trả email. Ngày lọc là ngày lịch Việt Nam,
bao gồm cả hai đầu (dùng lại `_start_utc` của `admin_stats`).
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from lawrag.agent.nodes.escalation import question_key
from lawrag.api.admin_stats import _start_utc
from lawrag.api.auth import require_admin
from lawrag.api.deps import LIKE_ESCAPE, like_pattern, runtime_of
from lawrag.api.feedback import reasons_of
from lawrag.api.runtime import ServiceError, raise_mapped
from lawrag.storage.models import AnswerFeedback, Escalation, QueryLog
from lawrag.storage.models import Session as ChatSession

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])

Outcome = Literal["answered", "clarify", "refused", "no_basis", "error"]
DELETED_SESSION = "Không rõ (hội thoại đã xóa)"


class QueryRow(BaseModel):
    id: int
    created_at: datetime
    question: str
    outcome: str | None
    error: str | None
    latency_ms: int
    citation_count: int
    rating: Literal["up", "down"] | None  # đánh giá của câu này (tối đa một)
    asker: str  # "Khách" | "Tài khoản #<user_id>"


class QueryPage(BaseModel):
    items: list[QueryRow]
    total: int
    page: int
    page_size: int


class FeedbackBrief(BaseModel):
    rating: str
    reasons: list[str]
    comment: str | None
    created_at: datetime
    status: str


class QueryDetail(QueryRow):
    standalone_question: str | None
    route_label: str | None
    iterations: int
    tool_calls: int
    llm_calls: int
    prompt_tokens: int
    completion_tokens: int
    answer: dict[str, Any] | None  # JSON `Answer` đã trả; None nếu trống
    answer_unreadable: bool  # True khi `answer` có nhưng không parse được
    clarify_question: str | None
    reply: str | None
    feedback: FeedbackBrief | None
    escalation_id: int | None
    escalation_reason: str | None


def _asker(session_id: str | None, user_id: int | None) -> str:
    if session_id is None:
        return DELETED_SESSION
    return f"Tài khoản #{user_id}" if user_id is not None else "Khách"


def _row(log: QueryLog, rating: str | None, user_id: int | None) -> dict[str, Any]:
    return {
        "id": log.id,
        "created_at": log.created_at,
        "question": log.question,
        "outcome": log.outcome,
        "error": log.error,
        "latency_ms": log.latency_ms or 0,
        "citation_count": log.citation_count or 0,
        "rating": rating if rating in ("up", "down") else None,
        "asker": _asker(log.session_id, user_id),
    }


@router.get("/queries", response_model=QueryPage)
def list_queries(
    request: Request,
    date_from: date | None = None,
    date_to: date | None = None,
    outcome: Outcome | None = None,
    rating: Literal["up", "down"] | None = None,
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> QueryPage:
    """Câu hỏi mới nhất trước; lọc theo ngày giờ Việt Nam, kết quả, đánh giá, chuỗi con của câu hỏi."""
    where = []
    if date_from:
        where.append(QueryLog.created_at >= _start_utc(date_from))
    if date_to:
        where.append(QueryLog.created_at < _start_utc(date_to + timedelta(days=1)))
    if outcome == "error":
        where.append(QueryLog.outcome.is_(None))
        where.append(QueryLog.error.is_not(None))
    elif outcome:
        where.append(QueryLog.outcome == outcome)
    if rating:
        where.append(AnswerFeedback.rating == rating)
    if q and q.strip():
        where.append(func.lower(QueryLog.question).like(like_pattern(q), escape=LIKE_ESCAPE))
    base = (
        select(QueryLog, AnswerFeedback.rating, ChatSession.user_id)
        .outerjoin(AnswerFeedback, AnswerFeedback.query_log_id == QueryLog.id)
        .outerjoin(ChatSession, ChatSession.session_id == QueryLog.session_id)
        .where(*where)
    )
    try:
        with Session(runtime_of(request).engine) as db:
            total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
            rows = db.execute(
                base.order_by(QueryLog.created_at.desc(), QueryLog.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)
    items = [QueryRow(**_row(log, r, uid)) for log, r, uid in rows]
    return QueryPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/queries/{query_id}", response_model=QueryDetail)
def query_detail(request: Request, query_id: int) -> QueryDetail:
    try:
        with Session(runtime_of(request).engine) as db:
            log = db.get(QueryLog, query_id)
            if log is None:
                raise HTTPException(status_code=404, detail="không có câu hỏi này")
            fb = db.scalar(
                select(AnswerFeedback)
                .where(AnswerFeedback.query_log_id == query_id)
                .order_by(AnswerFeedback.id.desc())
            )
            sess = db.get(ChatSession, log.session_id) if log.session_id else None
            esc = db.scalar(
                select(Escalation)
                .where(Escalation.query_log_id == query_id)
                .order_by(Escalation.id.desc())
            )
            if esc is None and log.outcome in ("no_basis", "refused"):
                # Dòng cũ chưa có query_log_id: tìm theo khóa câu hỏi
                key = question_key(log.standalone_question or log.question)
                esc = db.scalar(
                    select(Escalation)
                    .where(Escalation.question_key == key)
                    .order_by(Escalation.id.desc())
                )
            answer, unreadable = None, False
            if log.answer:
                try:
                    parsed = json.loads(log.answer)
                except ValueError:
                    parsed = None
                if isinstance(parsed, dict):
                    answer = parsed
                else:
                    unreadable = True
            feedback = (
                FeedbackBrief(
                    rating=fb.rating,
                    reasons=reasons_of(fb.reasons),
                    comment=fb.comment,
                    created_at=fb.created_at,
                    status=fb.status,
                )
                if fb
                else None
            )
            return QueryDetail(
                **_row(log, fb.rating if fb else None, sess.user_id if sess else None),
                standalone_question=log.standalone_question,
                route_label=log.route_label,
                iterations=log.iterations or 0,
                tool_calls=log.tool_calls or 0,
                llm_calls=log.llm_calls or 0,
                prompt_tokens=log.prompt_tokens or 0,
                completion_tokens=log.completion_tokens or 0,
                answer=answer,
                answer_unreadable=unreadable,
                clarify_question=log.clarify_question,
                reply=log.reply,
                feedback=feedback,
                escalation_id=esc.id if esc else None,
                escalation_reason=esc.reason if esc else None,
            )
    except (ServiceError, HTTPException):
        raise
    except Exception as exc:
        raise_mapped(exc)
