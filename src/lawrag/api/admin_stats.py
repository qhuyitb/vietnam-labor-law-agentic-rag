"""Thống kê trang Tổng quan và số đếm trên sidebar quản trị.

Thống kê theo ngày lịch Việt Nam: `created_at` là `now()` của PostgreSQL, container không đặt TZ
nên là UTC (naive); cộng 7 giờ để ra ngày Việt Nam. Tính bằng Python trên các dòng đã lọc theo
khoảng để chạy được cả trên SQLite trong test.
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from lawrag.api.auth import require_admin
from lawrag.api.deps import runtime_of, utcnow
from lawrag.api.runtime import ServiceError, raise_mapped
from lawrag.storage.models import AnswerFeedback, Escalation, QueryLog, SiteFeedback

VN_OFFSET = timedelta(hours=7)
# Nhóm câu chưa trả lời được mà quản trị xử lý được (out_of_scope không tính)
ACTIONABLE_REASONS = ("missing_document", "retrieval_miss")

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


class PeriodTotals(BaseModel):
    questions: int = 0
    answered: int = 0
    clarify: int = 0
    refused: int = 0
    no_basis: int = 0
    error: int = 0
    p50_ms: int | None = None
    p95_ms: int | None = None
    up: int = 0
    down: int = 0


class DayStat(PeriodTotals):
    day: date  # ngày giờ Việt Nam


class AdminStats(BaseModel):
    days: int
    current: PeriodTotals
    previous: PeriodTotals
    by_day: list[DayStat]


class AdminCounts(BaseModel):
    unanswered_open: int
    unanswered_by_reason: dict[str, int]
    feedback_new_down: int
    site_feedback_new: int


def vn_day(ts: datetime) -> date:
    """Ngày lịch Việt Nam của một thời điểm UTC naive."""
    return (ts + VN_OFFSET).date()


def percentile(values: list[int], p: float) -> int | None:
    """Phân vị nearest-rank: phần tử thứ ceil(p·n) (1-based) sau khi sắp tăng; rỗng thì None."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(math.ceil(p * len(ordered)), 1) - 1]


def _totals(rows: list[tuple[str | None, str | None, int]], up: int, down: int) -> dict:
    """Gộp các dòng (outcome, error, latency_ms) thành số đếm của một khoảng."""
    out = {"questions": len(rows), "up": up, "down": down}
    for key in ("answered", "clarify", "refused", "no_basis"):
        out[key] = sum(1 for o, _, _ in rows if o == key)
    out["error"] = sum(1 for o, e, _ in rows if o is None and e is not None)
    # Dòng lỗi (không có outcome) không có độ trễ đáng tin nên bị loại khỏi phân vị
    latencies = [ms for o, _, ms in rows if o is not None]
    out["p50_ms"] = percentile(latencies, 0.5)
    out["p95_ms"] = percentile(latencies, 0.95)
    return out


def _start_utc(day: date) -> datetime:
    """00:00 giờ Việt Nam của `day`, quy ra UTC naive."""
    return datetime(day.year, day.month, day.day) - VN_OFFSET


@router.get("/stats", response_model=AdminStats)
def stats(request: Request, days: int = Query(7)) -> AdminStats:
    # Không dùng Literal[7, 30]: giá trị query đến dạng chuỗi nên `?days=30` bị 422 oan
    if days not in (7, 30):
        raise HTTPException(status_code=422, detail="days phải là 7 hoặc 30")
    today = vn_day(utcnow())
    first = today - timedelta(days=days - 1)
    prev_first = first - timedelta(days=days)
    lo, hi = _start_utc(prev_first), _start_utc(today + timedelta(days=1))
    try:
        with Session(runtime_of(request).engine) as db:
            logs = db.execute(
                select(
                    QueryLog.created_at, QueryLog.outcome, QueryLog.error, QueryLog.latency_ms
                ).where(QueryLog.created_at >= lo, QueryLog.created_at < hi)
            ).all()
            ratings = db.execute(
                select(AnswerFeedback.updated_at, AnswerFeedback.rating).where(
                    AnswerFeedback.updated_at >= lo, AnswerFeedback.updated_at < hi
                )
            ).all()
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)

    rows_by_day: dict[date, list] = defaultdict(list)
    for ts, outcome, error, latency in logs:
        rows_by_day[vn_day(ts)].append((outcome, error, latency or 0))
    votes: dict[date, dict[str, int]] = defaultdict(lambda: {"up": 0, "down": 0})
    for ts, rating in ratings:
        if rating in ("up", "down"):
            votes[vn_day(ts)][rating] += 1

    def period(start: date) -> PeriodTotals:
        span = [start + timedelta(days=i) for i in range(days)]
        rows = [r for d in span for r in rows_by_day.get(d, [])]
        up = sum(votes[d]["up"] for d in span if d in votes)
        down = sum(votes[d]["down"] for d in span if d in votes)
        return PeriodTotals(**_totals(rows, up, down))

    by_day = []
    for i in range(days):
        d = first + timedelta(days=i)
        v = votes.get(d, {"up": 0, "down": 0})
        by_day.append(DayStat(day=d, **_totals(rows_by_day.get(d, []), v["up"], v["down"])))
    return AdminStats(days=days, current=period(first), previous=period(prev_first), by_day=by_day)


@router.get("/counts", response_model=AdminCounts)
def counts(request: Request) -> AdminCounts:
    try:
        with Session(runtime_of(request).engine) as db:
            by_reason = dict(
                db.execute(
                    select(Escalation.reason, func.count())
                    .where(Escalation.resolved.is_(False))
                    .group_by(Escalation.reason)
                ).all()
            )
            down = db.scalar(
                select(func.count())
                .select_from(AnswerFeedback)
                .where(AnswerFeedback.rating == "down", AnswerFeedback.status == "new")
            )
            site = db.scalar(
                select(func.count()).select_from(SiteFeedback).where(SiteFeedback.status == "new")
            )
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)
    return AdminCounts(
        unanswered_open=sum(by_reason.get(r, 0) for r in ACTIONABLE_REASONS),
        unanswered_by_reason={k: int(v) for k, v in by_reason.items()},
        feedback_new_down=down or 0,
        site_feedback_new=site or 0,
    )
