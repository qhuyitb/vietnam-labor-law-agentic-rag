"""Quản trị đánh giá câu trả lời và góp ý chung: thống kê, danh sách, đánh dấu đã xử lý."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from lawrag.api.auth import AdminUser, require_admin
from lawrag.api.deps import runtime_of, utcnow
from lawrag.api.feedback import Rating, Reason, SiteKind, reasons_of
from lawrag.api.runtime import ServiceError, raise_mapped
from lawrag.api.schemas import Answer
from lawrag.storage.models import AnswerFeedback, QueryLog, SiteFeedback, User

router = APIRouter(prefix="/admin/feedback", tags=["admin"], dependencies=[Depends(require_admin)])

Status = Literal["new", "resolved"]
StatusFilter = Literal["all", "new", "resolved"]


class FeedbackStats(BaseModel):
    answers_total: int
    answers_up: int
    answers_down: int
    answers_new: int
    # Số đánh giá "chưa tốt" theo từng lý do (một đánh giá có thể nhiều lý do)
    down_reasons: dict[str, int]
    site_total: int
    site_new: int
    site_kinds: dict[str, int]


@router.get("/stats", response_model=FeedbackStats)
def feedback_stats(request: Request) -> FeedbackStats:
    try:
        with Session(runtime_of(request).engine) as db:
            ratings = dict(
                db.execute(
                    select(AnswerFeedback.rating, func.count()).group_by(AnswerFeedback.rating)
                ).all()
            )
            answers_new = db.scalar(
                select(func.count())
                .select_from(AnswerFeedback)
                .where(AnswerFeedback.status == "new")
            )
            down_reasons: dict[str, int] = {}
            for raw in db.scalars(
                select(AnswerFeedback.reasons).where(AnswerFeedback.rating == "down")
            ):
                for code in reasons_of(raw):
                    down_reasons[code] = down_reasons.get(code, 0) + 1
            kinds = dict(
                db.execute(
                    select(SiteFeedback.kind, func.count()).group_by(SiteFeedback.kind)
                ).all()
            )
            site_new = db.scalar(
                select(func.count()).select_from(SiteFeedback).where(SiteFeedback.status == "new")
            )
    except Exception as exc:
        raise_mapped(exc)
    return FeedbackStats(
        answers_total=sum(ratings.values()),
        answers_up=ratings.get("up", 0),
        answers_down=ratings.get("down", 0),
        answers_new=answers_new or 0,
        down_reasons=down_reasons,
        site_total=sum(kinds.values()),
        site_new=site_new or 0,
        site_kinds=kinds,
    )


class AnswerFeedbackAdminOut(BaseModel):
    id: int
    answer_id: int
    rating: str
    reasons: list[str]
    comment: str | None
    status: str
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    # None: khách, hoặc hội thoại đã bị xóa (đánh giá tách khỏi tài khoản)
    user_email: str | None
    question: str
    outcome: str
    # Câu trả lời người dùng đã thấy; None với nhật ký ghi trước khi có cột `answer`
    answer: Answer | None


class AnswerFeedbackPage(BaseModel):
    items: list[AnswerFeedbackAdminOut]
    total: int
    page: int
    page_size: int


def _answer_of(raw: str | None) -> Answer | None:
    if not raw:
        return None
    try:
        return Answer.model_validate_json(raw)
    except ValueError:
        return None


@router.get("/answers", response_model=AnswerFeedbackPage)
def list_answer_feedback(
    request: Request,
    rating: Rating | None = None,
    reason: Reason | None = None,
    status: StatusFilter = "all",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> AnswerFeedbackPage:
    """Đánh giá câu trả lời, mới sửa nhất trước, kèm câu hỏi và câu trả lời người dùng đã thấy."""
    stmt = (
        select(AnswerFeedback, QueryLog, User.email)
        .join(QueryLog, QueryLog.id == AnswerFeedback.query_log_id)
        .outerjoin(User, User.id == AnswerFeedback.user_id)
    )
    if rating:
        stmt = stmt.where(AnswerFeedback.rating == rating)
    if reason:
        # `reasons` là JSON danh sách mã; mã không chứa dấu nháy nên so chuỗi là đủ
        stmt = stmt.where(AnswerFeedback.reasons.like(f'%"{reason}"%'))
    if status != "all":
        stmt = stmt.where(AnswerFeedback.status == status)
    try:
        with Session(runtime_of(request).engine) as db:
            total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
            rows = db.execute(
                stmt.order_by(AnswerFeedback.updated_at.desc(), AnswerFeedback.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
            items = [
                AnswerFeedbackAdminOut(
                    id=f.id,
                    answer_id=f.query_log_id,
                    rating=f.rating,
                    reasons=reasons_of(f.reasons),
                    comment=f.comment,
                    status=f.status,
                    created_at=f.created_at,
                    updated_at=f.updated_at,
                    resolved_at=f.resolved_at,
                    user_email=email,
                    question=log.question,
                    outcome=log.outcome,
                    answer=_answer_of(log.answer),
                )
                for f, log, email in rows
            ]
    except Exception as exc:
        raise_mapped(exc)
    return AnswerFeedbackPage(items=items, total=total, page=page, page_size=page_size)


class StatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Status


def _set_status(row: AnswerFeedback | SiteFeedback, status: str, admin_id: int) -> None:
    row.status = status
    row.resolved_at = utcnow() if status == "resolved" else None
    row.resolved_by = admin_id if status == "resolved" else None


class StatusOut(BaseModel):
    id: int
    status: str
    resolved_at: datetime | None


@router.patch("/answers/{feedback_id}", response_model=StatusOut)
def set_answer_feedback_status(
    feedback_id: int, body: StatusRequest, request: Request, admin: AdminUser
) -> StatusOut:
    """Đánh dấu đã xử lý (hoặc mở lại) một đánh giá."""
    try:
        with Session(runtime_of(request).engine) as db:
            row = db.get(AnswerFeedback, feedback_id)
            if row is None:
                raise ServiceError(404, "không tìm thấy đánh giá")
            _set_status(row, body.status, admin.id)
            db.commit()
            return StatusOut(id=row.id, status=row.status, resolved_at=row.resolved_at)
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)


class SiteFeedbackAdminOut(BaseModel):
    id: int
    kind: str
    content: str
    # Email khách để lại, hoặc email tài khoản đã gửi
    email: str | None
    from_account: bool
    status: str
    created_at: datetime
    resolved_at: datetime | None


class SiteFeedbackPage(BaseModel):
    items: list[SiteFeedbackAdminOut]
    total: int
    page: int
    page_size: int


@router.get("/site", response_model=SiteFeedbackPage)
def list_site_feedback(
    request: Request,
    kind: SiteKind | None = None,
    status: StatusFilter = "all",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> SiteFeedbackPage:
    """Góp ý chung, mới nhất trước."""
    stmt = select(SiteFeedback, User.email).outerjoin(User, User.id == SiteFeedback.user_id)
    if kind:
        stmt = stmt.where(SiteFeedback.kind == kind)
    if status != "all":
        stmt = stmt.where(SiteFeedback.status == status)
    try:
        with Session(runtime_of(request).engine) as db:
            total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
            rows = db.execute(
                stmt.order_by(SiteFeedback.created_at.desc(), SiteFeedback.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
            items = [
                SiteFeedbackAdminOut(
                    id=f.id,
                    kind=f.kind,
                    content=f.content,
                    email=account_email or f.email,
                    from_account=f.user_id is not None,
                    status=f.status,
                    created_at=f.created_at,
                    resolved_at=f.resolved_at,
                )
                for f, account_email in rows
            ]
    except Exception as exc:
        raise_mapped(exc)
    return SiteFeedbackPage(items=items, total=total, page=page, page_size=page_size)


@router.patch("/site/{feedback_id}", response_model=StatusOut)
def set_site_feedback_status(
    feedback_id: int, body: StatusRequest, request: Request, admin: AdminUser
) -> StatusOut:
    try:
        with Session(runtime_of(request).engine) as db:
            row = db.get(SiteFeedback, feedback_id)
            if row is None:
                raise ServiceError(404, "không tìm thấy góp ý")
            _set_status(row, body.status, admin.id)
            db.commit()
            return StatusOut(id=row.id, status=row.status, resolved_at=row.resolved_at)
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)
