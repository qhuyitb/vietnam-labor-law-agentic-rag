"""Đánh giá câu trả lời và góp ý chung của người dùng.

Đánh giá gắn với một câu trả lời đã xong (một dòng `query_logs`, `Answer.answer_id`). Khách cũng
đánh giá được: quyền dựa vào `session_id`, đúng như khi hỏi tiếp, nên chỉ người cầm phiên đánh giá
được câu trả lời của phiên đó. Hội thoại của tài khoản thì chỉ chủ tài khoản đánh giá được. Không
thỏa thì 404 (không lộ là câu trả lời có tồn tại).
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from lawrag.api import emails
from lawrag.api.auth import _EMAIL, AuthUser, current_user, normalize_email
from lawrag.api.deps import client_ip, runtime_of, utcnow
from lawrag.api.mailer import deliver
from lawrag.api.runtime import Runtime, ServiceError, raise_mapped
from lawrag.storage.models import AnswerFeedback, QueryLog, SiteFeedback
from lawrag.storage.models import Session as Conversation

router = APIRouter(prefix="/feedback", tags=["feedback"])

Rating = Literal["up", "down"]
# Lý do khi đánh giá "chưa tốt"
Reason = Literal["wrong_info", "wrong_citation", "outdated", "incomplete", "unclear", "other"]
SiteKind = Literal["bug", "feature", "missing_document", "other"]

COMMENT_MAX_CHARS = 1000
SITE_CONTENT_MAX_CHARS = 2000


def check_feedback_rate(runtime: Runtime, request: Request, user: AuthUser | None) -> None:
    """Đếm theo tài khoản nếu đã đăng nhập, không thì theo IP; vượt thì 429."""
    if user:
        key = f"fb:u:{user.id}"
    else:
        key = f"fb:ip:{client_ip(request, trust_proxy=runtime.settings.api_trust_proxy_headers)}"
    decision = runtime.feedback_limiter.hit(key)
    if not decision.allowed:
        raise ServiceError(
            429,
            f"gửi quá nhiều, thử lại sau {decision.retry_after_s} giây",
            retry_after_s=decision.retry_after_s,
        )


def _clean_comment(value: str | None) -> str | None:
    text = (value or "").strip()
    return text or None


class AnswerFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer_id: int
    session_id: str = Field(min_length=1, max_length=64)
    rating: Rating
    reasons: list[Reason] = Field(default_factory=list, max_length=6)
    comment: str | None = Field(default=None, max_length=COMMENT_MAX_CHARS)


class AnswerFeedbackOut(BaseModel):
    answer_id: int
    rating: Rating
    reasons: list[str]
    comment: str | None
    updated_at: datetime


def feedback_out(row: AnswerFeedback) -> AnswerFeedbackOut:
    return AnswerFeedbackOut(
        answer_id=row.query_log_id,
        rating=row.rating,  # type: ignore[arg-type]
        reasons=reasons_of(row.reasons),
        comment=row.comment,
        updated_at=row.updated_at,
    )


def reasons_of(raw: str | None) -> list[str]:
    try:
        value = json.loads(raw or "[]")
    except ValueError:
        return []
    return [str(x) for x in value] if isinstance(value, list) else []


def _owned_log(db: Session, answer_id: int, session_id: str, user: AuthUser | None) -> QueryLog:
    """Dòng nhật ký của câu trả lời nếu người gửi có quyền với phiên của nó, không thì 404.

    Xóa hội thoại tách nhật ký khỏi phiên (`session_id` NULL), nên câu trả lời của hội thoại đã xóa
    không đánh giá được nữa."""
    log = db.get(QueryLog, answer_id)
    if log is None or log.session_id is None or log.session_id != session_id:
        raise ServiceError(404, "không tìm thấy câu trả lời")
    conv = db.get(Conversation, session_id)
    owner = conv.user_id if conv else None
    if owner is not None and (user is None or user.id != owner):
        raise ServiceError(404, "không tìm thấy câu trả lời")
    return log


@router.post("/answers", response_model=AnswerFeedbackOut)
def rate_answer(body: AnswerFeedbackRequest, request: Request) -> AnswerFeedbackOut:
    """Đánh giá một câu trả lời; gửi lại thì sửa đánh giá cũ (và đưa về trạng thái chưa xử lý).
    Đánh giá "hữu ích" không giữ lý do."""
    runtime = runtime_of(request)
    user = current_user(request)
    check_feedback_rate(runtime, request, user)
    reasons = sorted(set(body.reasons)) if body.rating == "down" else []
    try:
        with Session(runtime.engine) as db:
            _owned_log(db, body.answer_id, body.session_id, user)
            row = db.scalar(
                select(AnswerFeedback).where(AnswerFeedback.query_log_id == body.answer_id)
            )
            now = utcnow()
            if row is None:
                row = AnswerFeedback(query_log_id=body.answer_id, created_at=now)
                db.add(row)
            row.user_id = user.id if user else None
            row.rating = body.rating
            row.reasons = json.dumps(reasons)
            row.comment = _clean_comment(body.comment)
            row.status = "new"
            row.resolved_at = None
            row.resolved_by = None
            row.updated_at = now
            db.commit()
            return feedback_out(row)
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)


@router.delete("/answers/{answer_id}", status_code=204)
def unrate_answer(
    answer_id: int,
    request: Request,
    session_id: str = Query(min_length=1, max_length=64),
) -> Response:
    """Bỏ đánh giá (bấm lại nút đang chọn). Chưa có đánh giá thì cũng 204."""
    runtime = runtime_of(request)
    user = current_user(request)
    check_feedback_rate(runtime, request, user)
    try:
        with Session(runtime.engine) as db:
            _owned_log(db, answer_id, session_id, user)
            row = db.scalar(select(AnswerFeedback).where(AnswerFeedback.query_log_id == answer_id))
            if row is not None:
                db.delete(row)
                db.commit()
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)
    return Response(status_code=204)


class SiteFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: SiteKind
    content: str = Field(min_length=1, max_length=SITE_CONTENT_MAX_CHARS)
    email: str | None = Field(default=None, max_length=254)

    @field_validator("content")
    @classmethod
    def _content(cls, value: str) -> str:
        text = value.strip()
        if len(text) < 5:
            raise ValueError("nội dung góp ý quá ngắn")
        return text

    @field_validator("email")
    @classmethod
    def _email(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        email = normalize_email(value)
        if not _EMAIL.match(email):
            raise ValueError("email không hợp lệ")
        return email


class SiteFeedbackOut(BaseModel):
    id: int
    created_at: datetime


@router.post("/site", response_model=SiteFeedbackOut, status_code=201)
def send_site_feedback(
    body: SiteFeedbackRequest, request: Request, background: BackgroundTasks
) -> SiteFeedbackOut:
    """Góp ý chung về hệ thống. Tài khoản thì không cần điền email (dùng email tài khoản).

    Tài khoản đã xác minh email nhận một mail tự động xác nhận đã nhận góp ý. Khách không nhận mail
    dù có điền email: email khách gõ chưa được xác minh, gửi mail tới đó thì ai cũng dùng được form
    này để bắn mail của hệ thống tới địa chỉ bất kỳ."""
    runtime = runtime_of(request)
    user = current_user(request)
    check_feedback_rate(runtime, request, user)
    try:
        with Session(runtime.engine) as db:
            row = SiteFeedback(
                user_id=user.id if user else None,
                email=None if user else body.email,
                kind=body.kind,
                content=body.content,
                status="new",
                created_at=utcnow(),
            )
            db.add(row)
            db.commit()
            out = SiteFeedbackOut(id=row.id, created_at=row.created_at)
    except Exception as exc:
        raise_mapped(exc)
    if user is not None and user.email_verified:
        mail = emails.feedback_received(user.email, user.display_name, body.kind, body.content)
        background.add_task(deliver, runtime.mailer, mail)
    return out
