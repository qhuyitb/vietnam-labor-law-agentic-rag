"""Endpoint cho trang quản trị: hàng đợi leo thang và trạng thái dữ liệu (AD06).

Mọi endpoint `/admin/*` (ở đây, `admin_users.py`, `admin_documents.py`) cần đăng nhập bằng tài khoản
có vai trò admin (cookie phiên như người dùng thường, AD01): chưa đăng nhập thì 401, tài khoản
thường thì 403. Demo mở ra Internet qua Cloudflare Tunnel (#27) nên không có lối vào nào khác.
"""

from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from lawrag.agent.state import EscalationReason
from lawrag.api.admin_stats import ACTIONABLE_REASONS
from lawrag.api.audit import log_action
from lawrag.api.auth import AdminUser, require_admin
from lawrag.api.deps import runtime_of, utcnow
from lawrag.api.runtime import ServiceError, raise_mapped
from lawrag.storage.models import Article, Clause, DisabledDocument, Document, Escalation, Snapshot

# Trần số dòng một lần xuất CSV
CSV_MAX_ROWS = 10_000
# Ô bắt đầu bằng các ký tự này bị Excel hiểu là công thức; câu hỏi do người dùng gõ nên phải vô hiệu
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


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
    # Số lần câu hỏi này (cùng lý do) thất bại khi còn chưa xử lý, và lần gần nhất
    occurrences: int
    last_seen_at: datetime | None
    resolved_at: datetime | None
    resolution_note: str | None


class EscalationPage(BaseModel):
    items: list[EscalationOut]
    total: int
    page: int
    page_size: int


class CorpusStatus(BaseModel):
    """Trạng thái dữ liệu (AD06): kho PostgreSQL, chỉ mục Qdrant và các cảnh báo cần người xem.

    `chunks` và `index_status` là None khi không đọc được Qdrant. `last_loaded_at` là lần cuối
    `make load-db` ghi bảng `documents` (giờ UTC).
    """

    snapshot_date: date | None
    documents: int
    articles: int
    clauses: int
    chunks: int | None
    validity_conflicts: int
    disabled_documents: int
    last_loaded_at: datetime | None
    index_status: str | None
    index_id: str | None
    llm_provider_kind: str
    collection: str
    open_escalations: int
    warnings: list[str]


def status_warnings(*, documents: int, chunks: int | None, index_status: str | None) -> list[str]:
    """Những điều quản trị viên cần làm gì đó, kèm lệnh nên chạy."""
    out = []
    if documents == 0:
        out.append("PostgreSQL chưa có văn bản nào; chạy make load-db")
    if chunks is None:
        out.append("không đọc được chỉ mục Qdrant; kiểm tra make up và QDRANT_URL")
    elif chunks == 0:
        out.append("chỉ mục Qdrant chưa có chunk nào; chạy make index-pull hoặc make index")
    if index_status not in (None, "green"):
        out.append(
            f"chỉ mục Qdrant đang ở trạng thái {index_status} (đang tối ưu hoặc có lỗi); "
            "câu trả lời có thể thiếu đoạn mới nạp"
        )
    return out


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
        occurrences=row.occurrences or 1,
        last_seen_at=row.last_seen_at or row.created_at,
        resolved_at=row.resolved_at,
        resolution_note=row.resolution_note,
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
        "occurrences",
        "last_seen_at",
        "resolved_at",
        "resolution_note",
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


# Thứ tự hàng đợi. Mặc định theo lần gặp gần nhất: câu trùng vừa thất bại lại (đã gộp, tăng
# `occurrences`) phải nổi lên đầu chứ không nằm ở vị trí ngày tạo. Dòng cũ chưa có `last_seen_at` thì
# lấy `created_at`. `id` giảm dần để hai dòng cùng thời điểm vẫn có thứ tự cố định.
EscalationSort = Literal["last_seen", "occurrences", "created"]


def escalation_order(sort: EscalationSort) -> tuple[Any, ...]:
    last_seen = func.coalesce(Escalation.last_seen_at, Escalation.created_at)
    if sort == "occurrences":
        return (Escalation.occurrences.desc(), last_seen.desc(), Escalation.id.desc())
    if sort == "created":
        return (Escalation.created_at.desc(), Escalation.id.desc())
    return (last_seen.desc(), Escalation.id.desc())


@router.get("/escalations", response_model=EscalationPage)
def list_escalations(
    request: Request,
    reason: EscalationReason | None = None,
    resolved: bool | None = None,
    actionable: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    sort: EscalationSort = "last_seen",
    fmt: Literal["json", "csv"] = Query("json", alias="format"),
) -> EscalationPage | Response:
    """Hàng đợi leo thang, gặp gần nhất trước (`sort=occurrences`: gặp nhiều nhất trước,
    `sort=created`: ghi nhận đầu tiên mới nhất trước). `format=csv` xuất mọi dòng khớp bộ lọc theo
    cùng thứ tự (bỏ phân trang, tối đa `CSV_MAX_ROWS`). `actionable=true` chỉ giữ nhóm xử lý được
    (`ACTIONABLE_REASONS`), bỏ `out_of_scope`."""
    stmt = select(Escalation)
    if actionable:
        stmt = stmt.where(Escalation.reason.in_(ACTIONABLE_REASONS))
    if reason is not None:
        stmt = stmt.where(Escalation.reason == reason)
    if resolved is not None:
        stmt = stmt.where(Escalation.resolved == resolved)
    ordered = stmt.order_by(*escalation_order(sort))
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


@router.get("/escalations/{escalation_id}", response_model=EscalationOut)
def get_escalation(escalation_id: int, request: Request) -> EscalationOut:
    """Một dòng hàng đợi theo id, để mở chi tiết dù dòng không nằm trong trang hay bộ lọc hiện tại."""
    try:
        with Session(runtime_of(request).engine) as db:
            row = db.get(Escalation, escalation_id)
            if row is None:
                raise ServiceError(404, "không tìm thấy câu hỏi trong hàng đợi")
            return _out(row)
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)


def _count(db: Session, model: Any, *where: Any) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where)) or 0


class ResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resolved: bool
    # Đã làm gì: bổ sung văn bản nào, sửa truy xuất ra sao...
    note: str | None = Field(default=None, max_length=1000)


@router.patch("/escalations/{escalation_id}", response_model=EscalationOut)
def resolve_escalation(
    escalation_id: int, body: ResolveRequest, request: Request, admin: AdminUser
) -> EscalationOut:
    """Đánh dấu câu leo thang đã xử lý (kèm ghi chú) hoặc mở lại. Mở lại thì xóa thông tin xử lý cũ
    khỏi dòng; nhật ký thao tác vẫn giữ."""
    note = (body.note or "").strip() or None
    try:
        with Session(runtime_of(request).engine) as db:
            row = db.get(Escalation, escalation_id)
            if row is None:
                raise ServiceError(404, "không tìm thấy câu hỏi trong hàng đợi")
            if body.resolved != row.resolved or (body.resolved and note != row.resolution_note):
                row.resolved = body.resolved
                row.resolved_at = utcnow() if body.resolved else None
                row.resolved_by = admin.id if body.resolved else None
                row.resolution_note = note if body.resolved else None
                log_action(
                    db,
                    admin.id,
                    "escalation.resolve" if body.resolved else "escalation.reopen",
                    "escalation",
                    row.id,
                    label=row.question[:300],
                    detail=note,
                )
                db.commit()
            return _out(row)
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)


@router.get("/corpus-status", response_model=CorpusStatus)
def corpus_status(request: Request) -> CorpusStatus:
    """Trạng thái dữ liệu (AD06): snapshot, số văn bản, Điều, Khoản, chunk trong Qdrant, trạng thái
    chỉ mục, lần nạp gần nhất, văn bản mâu thuẫn hiệu lực hay đang ngừng sử dụng, câu hỏi leo thang
    chưa xử lý, kèm cảnh báo."""
    runtime = runtime_of(request)
    try:
        with Session(runtime.engine) as db:
            snapshot = db.scalar(select(func.max(Snapshot.snapshot_date)))
            documents = _count(db, Document)
            articles = _count(db, Article)
            clauses = _count(db, Clause)
            conflicts = _count(db, Document, Document.validity_conflict.is_(True))
            disabled = _count(db, DisabledDocument)
            open_escalations = _count(db, Escalation, Escalation.resolved.is_(False))
            last_loaded = db.scalar(select(func.max(Document.updated_at)))
    except Exception as exc:
        raise_mapped(exc)
    qdrant = runtime.qdrant_info()
    chunks = qdrant.points if qdrant else None
    index_status = qdrant.status if qdrant else None
    return CorpusStatus(
        snapshot_date=snapshot,
        documents=documents,
        articles=articles,
        clauses=clauses,
        chunks=chunks,
        validity_conflicts=conflicts,
        disabled_documents=disabled,
        last_loaded_at=last_loaded,
        index_status=index_status,
        index_id=runtime.settings.index_id or None,
        llm_provider_kind=runtime.settings.llm_provider_kind,
        collection=runtime.settings.qdrant_collection,
        open_escalations=open_escalations,
        warnings=status_warnings(documents=documents, chunks=chunks, index_status=index_status),
    )
