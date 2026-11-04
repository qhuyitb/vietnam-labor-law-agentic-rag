"""Endpoint cho trang quản trị: hàng đợi leo thang và trạng thái kho.

Demo mở ra Internet qua Cloudflare Tunnel (#27) nên mọi endpoint ở đây cần header
`Authorization: Bearer <ADMIN_PASSWORD>`; `ADMIN_PASSWORD` để trống là khóa hẳn trang quản trị.
"""

from __future__ import annotations

import csv
import io
import json
import secrets
from datetime import date, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from lawrag.agent.state import EscalationReason
from lawrag.api.runtime import Runtime, ServiceError, raise_mapped
from lawrag.storage.models import Article, Document, Escalation, Snapshot

# Trần số dòng một lần xuất CSV
CSV_MAX_ROWS = 10_000
# Ô bắt đầu bằng các ký tự này bị Excel hiểu là công thức; câu hỏi do người dùng gõ nên phải vô hiệu
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def runtime_of(request: Request) -> Runtime:
    return request.app.state.runtime


def require_admin(request: Request, authorization: str | None = Header(default=None)) -> None:
    expected = runtime_of(request).settings.admin_password.get_secret_value()
    if not expected:
        raise ServiceError(503, "chưa đặt ADMIN_PASSWORD trong .env, trang quản trị đang khóa")
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not secrets.compare_digest(
        token.encode("utf-8"), expected.encode("utf-8")
    ):
        raise ServiceError(401, "sai hoặc thiếu mật khẩu quản trị")


router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


class EscalationOut(BaseModel):
    id: int
    created_at: datetime
    reason: str
    resolved: bool
    question: str
    missing_doc_ref: str | None
    query_log_id: int | None
    retrieved_context: list[dict[str, Any]]
    tool_trace: list[dict[str, Any]]


class EscalationPage(BaseModel):
    items: list[EscalationOut]
    total: int
    page: int
    page_size: int


class CorpusStatus(BaseModel):
    """Khối trạng thái kho ở đầu trang quản trị. `chunks` là None khi không đếm được Qdrant."""

    snapshot_date: date | None
    documents: int
    articles: int
    chunks: int | None
    validity_conflicts: int


def _json_list(text: str | None) -> list[dict[str, Any]]:
    try:
        value = json.loads(text or "[]")
    except json.JSONDecodeError:
        return []
    return value if isinstance(value, list) else []


def _out(row: Escalation) -> EscalationOut:
    return EscalationOut(
        id=row.id,
        created_at=row.created_at,
        reason=row.reason,
        resolved=row.resolved,
        question=row.question,
        missing_doc_ref=row.missing_doc_ref,
        query_log_id=row.query_log_id,
        retrieved_context=_json_list(row.retrieved_context),
        tool_trace=_json_list(row.tool_trace),
    )


def _cell(value: Any) -> str:
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_PREFIXES) else text


def escalations_csv(rows: list[Escalation]) -> str:
    """CSV của hàng đợi; có BOM để Excel đọc đúng tiếng Việt."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    columns = (
        "id",
        "created_at",
        "reason",
        "resolved",
        "question",
        "missing_doc_ref",
        "query_log_id",
        "retrieved_context",
        "tool_trace",
    )
    writer.writerow(columns)
    for row in rows:
        writer.writerow([_cell(getattr(row, c)) for c in columns])
    return "﻿" + buffer.getvalue()


@router.get("/escalations", response_model=EscalationPage)
def list_escalations(
    request: Request,
    reason: EscalationReason | None = None,
    resolved: bool | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    fmt: Literal["json", "csv"] = Query("json", alias="format"),
) -> EscalationPage | Response:
    """Hàng đợi leo thang, mới nhất trước. `format=csv` xuất mọi dòng khớp bộ lọc (bỏ phân trang,
    tối đa `CSV_MAX_ROWS`)."""
    stmt = select(Escalation)
    if reason is not None:
        stmt = stmt.where(Escalation.reason == reason)
    if resolved is not None:
        stmt = stmt.where(Escalation.resolved == resolved)
    ordered = stmt.order_by(Escalation.created_at.desc(), Escalation.id.desc())
    try:
        with Session(runtime_of(request).engine) as db:
            if fmt == "csv":
                rows = list(db.scalars(ordered.limit(CSV_MAX_ROWS)))
                return Response(
                    escalations_csv(rows),
                    media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="escalations.csv"'},
                )
            total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
            rows = list(db.scalars(ordered.offset((page - 1) * page_size).limit(page_size)))
    except Exception as exc:
        raise_mapped(exc)
    return EscalationPage(
        items=[_out(r) for r in rows], total=total, page=page, page_size=page_size
    )


@router.get("/corpus-status", response_model=CorpusStatus)
def corpus_status(request: Request) -> CorpusStatus:
    """Ngày snapshot mới nhất, số văn bản, số Điều, số chunk trong Qdrant, số văn bản có cờ
    mâu thuẫn hiệu lực."""
    runtime = runtime_of(request)
    try:
        with Session(runtime.engine) as db:
            snapshot = db.scalar(select(func.max(Snapshot.snapshot_date)))
            documents = db.scalar(select(func.count()).select_from(Document)) or 0
            articles = db.scalar(select(func.count()).select_from(Article)) or 0
            conflicts = (
                db.scalar(
                    select(func.count()).select_from(Document).where(Document.validity_conflict)
                )
                or 0
            )
    except Exception as exc:
        raise_mapped(exc)
    return CorpusStatus(
        snapshot_date=snapshot,
        documents=documents,
        articles=articles,
        chunks=runtime.count_chunks(),
        validity_conflicts=conflicts,
    )
