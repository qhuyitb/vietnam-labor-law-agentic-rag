"""Quản lý người dùng (AD03): xem danh sách tài khoản, khóa và mở khóa.

Khóa một tài khoản thì xóa ngay mọi phiên đăng nhập của nó (người đó bị đăng xuất khỏi mọi thiết bị)
và đăng nhập lại nhận 403. Hội thoại của tài khoản bị khóa vẫn giữ, mở khóa là dùng tiếp được.
Không khóa được chính mình hay tài khoản admin khác: thu hồi quyền admin làm trên máy bằng
`lawrag.api.manage`, để không ai khóa được hết quản trị viên qua giao diện.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, not_, or_, select
from sqlalchemy.orm import Session

from lawrag.api.audit import log_action
from lawrag.api.auth import ROLE_ADMIN, AdminUser, is_pending, require_admin
from lawrag.api.deps import LIKE_ESCAPE, like_pattern, runtime_of, utcnow
from lawrag.api.runtime import ServiceError, raise_mapped
from lawrag.storage.models import AuthToken, User
from lawrag.storage.models import Session as Conversation

router = APIRouter(prefix="/admin/users", tags=["admin"], dependencies=[Depends(require_admin)])


class UserAdminOut(BaseModel):
    id: int
    email: str
    display_name: str
    role: str
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None
    locked_at: datetime | None
    lock_reason: str | None
    # Số hội thoại trong lịch sử của tài khoản (có ít nhất một câu hỏi, kể cả câu hỏi bị lỗi)
    conversations: int


class UserPage(BaseModel):
    items: list[UserAdminOut]
    total: int
    page: int
    page_size: int


class LockRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)


def _conversation_counts(db: Session, user_ids: list[int]) -> dict[int, int]:
    if not user_ids:
        return {}
    rows = db.execute(
        select(Conversation.user_id, func.count())
        .where(Conversation.user_id.in_(user_ids), Conversation.title.is_not(None))
        .group_by(Conversation.user_id)
    )
    return {user_id: count for user_id, count in rows}


def _out(user: User, conversations: int) -> UserAdminOut:
    return UserAdminOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
        locked_at=user.locked_at,
        lock_reason=user.lock_reason,
        conversations=conversations,
    )


@router.get("", response_model=UserPage)
def list_users(
    request: Request,
    q: str | None = Query(None, max_length=254, description="tìm trong email hoặc tên hiển thị"),
    status: Literal["all", "active", "locked"] = "all",
    role: Literal["user", "admin"] | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> UserPage:
    """Danh sách tài khoản, mới tạo nhất trước; lọc theo chữ, trạng thái khóa, vai trò. Không kể đăng
    ký tạm chưa xác minh email (`auth.is_pending`)."""
    stmt = select(User).where(not_(is_pending()))
    if q and q.strip():
        needle = like_pattern(q)
        stmt = stmt.where(
            or_(
                func.lower(User.email).like(needle, escape=LIKE_ESCAPE),
                func.lower(User.display_name).like(needle, escape=LIKE_ESCAPE),
            )
        )
    if status != "all":
        stmt = stmt.where(User.is_active.is_(status == "active"))
    if role:
        stmt = stmt.where(User.role == role)
    try:
        with Session(runtime_of(request).engine) as db:
            total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
            users = list(
                db.scalars(
                    stmt.order_by(User.created_at.desc(), User.id.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            )
            counts = _conversation_counts(db, [u.id for u in users])
            items = [_out(u, counts.get(u.id, 0)) for u in users]
    except Exception as exc:
        raise_mapped(exc)
    return UserPage(items=items, total=total, page=page, page_size=page_size)


def _target(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise ServiceError(404, "không tìm thấy tài khoản")
    return user


@router.post("/{user_id}/lock", response_model=UserAdminOut)
def lock_user(
    user_id: int, request: Request, admin: AdminUser, body: LockRequest | None = None
) -> UserAdminOut:
    """Khóa tài khoản: đăng xuất khỏi mọi thiết bị, không đăng nhập lại được. Đã khóa rồi thì giữ
    nguyên thời điểm và lý do khóa cũ."""
    if user_id == admin.id:
        raise ServiceError(400, "không tự khóa tài khoản của mình")
    try:
        with Session(runtime_of(request).engine) as db:
            user = _target(db, user_id)
            if user.role == ROLE_ADMIN:
                raise ServiceError(
                    400,
                    "không khóa được tài khoản quản trị; thu hồi quyền admin bằng lệnh trên máy",
                )
            if user.is_active:
                user.is_active = False
                user.locked_at = utcnow()
                user.locked_by = admin.id
                reason = (body.reason or "").strip() if body else ""
                user.lock_reason = reason or None
                db.execute(delete(AuthToken).where(AuthToken.user_id == user.id))
                log_action(
                    db, admin.id, "user.lock", "user", user.id, label=user.email, detail=reason
                )
                db.commit()
            return _out(user, _conversation_counts(db, [user.id]).get(user.id, 0))
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)


@router.post("/{user_id}/unlock", response_model=UserAdminOut)
def unlock_user(user_id: int, request: Request, admin: AdminUser) -> UserAdminOut:
    """Mở khóa tài khoản; người dùng đăng nhập lại được bằng mật khẩu cũ. Thông tin lần khóa (lúc
    nào, lý do) chuyển vào nhật ký thao tác trước khi xóa khỏi tài khoản."""
    try:
        with Session(runtime_of(request).engine) as db:
            user = _target(db, user_id)
            if not user.is_active:
                locked = f"khóa lúc {user.locked_at:%d/%m/%Y %H:%M} UTC" if user.locked_at else ""
                if user.lock_reason:
                    locked = f"{locked}, lý do: {user.lock_reason}".lstrip(", ")
                log_action(
                    db, admin.id, "user.unlock", "user", user.id, label=user.email, detail=locked
                )
                user.is_active = True
                user.locked_at = None
                user.locked_by = None
                user.lock_reason = None
                db.commit()
            return _out(user, _conversation_counts(db, [user.id]).get(user.id, 0))
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)
