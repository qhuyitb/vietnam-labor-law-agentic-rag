"""Nhật ký thao tác quản trị (bảng `admin_actions`): ghi và đọc.

Ghi trong cùng phiên cơ sở dữ liệu với thao tác, trước khi commit: thao tác và dòng nhật ký cùng thành
công hoặc cùng không. Chỉ ghi khi trạng thái thật sự đổi (khóa tài khoản đang khóa thì không ghi).
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from lawrag.api.auth import require_admin
from lawrag.api.deps import runtime_of, utcnow
from lawrag.api.runtime import raise_mapped
from lawrag.storage.models import AdminAction, User

TargetType = Literal["user", "document", "escalation"]

# Lệnh chạy trên máy (manage.py) không có tài khoản quản trị nào đứng sau
CLI = "lệnh trên máy"


def log_action(
    db: Session,
    admin_id: int | None,
    action: str,
    target_type: str,
    target_id: str | int,
    *,
    label: str | None = None,
    detail: str | None = None,
) -> None:
    """Thêm một dòng nhật ký vào phiên `db` (người gọi commit)."""
    db.add(
        AdminAction(
            admin_id=admin_id,
            action=action,
            target_type=target_type,
            target_id=str(target_id),
            target_label=(label or "")[:300] or None,
            detail=detail or None,
            created_at=utcnow(),
        )
    )


router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


class AdminActionOut(BaseModel):
    id: int
    created_at: datetime
    # None: lệnh chạy trên máy, hoặc tài khoản quản trị đã bị xóa
    admin_email: str | None
    action: str
    target_type: str
    target_id: str
    target_label: str | None
    detail: str | None


class AdminActionPage(BaseModel):
    items: list[AdminActionOut]
    total: int
    page: int
    page_size: int


@router.get("/actions", response_model=AdminActionPage)
def list_actions(
    request: Request,
    target_type: TargetType | None = None,
    target_id: str | None = Query(None, max_length=64),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> AdminActionPage:
    """Nhật ký thao tác quản trị, mới nhất trước; lọc theo loại đối tượng hoặc một đối tượng."""
    stmt = select(AdminAction, User.email).outerjoin(User, User.id == AdminAction.admin_id)
    if target_type:
        stmt = stmt.where(AdminAction.target_type == target_type)
    if target_id:
        stmt = stmt.where(AdminAction.target_id == target_id)
    try:
        with Session(runtime_of(request).engine) as db:
            total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
            rows = db.execute(
                stmt.order_by(AdminAction.created_at.desc(), AdminAction.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
            items = [
                AdminActionOut(
                    id=a.id,
                    created_at=a.created_at,
                    admin_email=email,
                    action=a.action,
                    target_type=a.target_type,
                    target_id=a.target_id,
                    target_label=a.target_label,
                    detail=a.detail,
                )
                for a, email in rows
            ]
    except Exception as exc:
        raise_mapped(exc)
    return AdminActionPage(items=items, total=total, page=page, page_size=page_size)
