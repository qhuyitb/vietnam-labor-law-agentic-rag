"""Tự xóa tài khoản (`DELETE /auth/me`, review #129 vòng 2).

Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15 cho người dùng quyền rút khỏi hệ thống. Bắt nhập lại mật
khẩu (cookie bị lấy thì không xóa thay được). Xóa: tài khoản, phiên đăng nhập, mọi hội thoại (qua
đúng `delete_conversation_data`, nên cả checkpoint). Giữ làm số liệu nhưng tách khỏi người dùng:
`query_logs` và `escalations` (hết hạn thì bị dọn chữ, xem `retention.py`), nội dung đánh giá và góp ý
(bỏ `user_id` và email). Nhật ký quản trị nhắc tới tài khoản này bị che email và lý do.

Các bước làm tường minh bằng code, không dựa `ON DELETE SET NULL` của khóa ngoại (SQLite khi test
không bắt buộc khóa ngoại, và hội thoại cần xóa checkpoint nên không thể để cơ sở dữ liệu tự lo).
Mỗi bước chạy lại được: lỗi giữa chừng thì tài khoản còn, người dùng bấm xóa lần nữa.

Quản trị viên không tự xóa qua API: xóa nhầm admin cuối là mất trang quản trị. Thu hồi quyền bằng
`python -m lawrag.api.manage revoke-admin` rồi mới xóa được.
"""

from __future__ import annotations

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from lawrag.api.audit import log_action
from lawrag.api.auth import (
    MAX_PASSWORD_CHARS,
    ROLE_ADMIN,
    CurrentUser,
    _check_rate,
    _clear_cookie,
)
from lawrag.api.conversations import delete_conversation_data
from lawrag.api.deps import runtime_of
from lawrag.api.passwords import verify_password
from lawrag.api.runtime import ServiceError, raise_mapped
from lawrag.storage.models import (
    AdminAction,
    AnswerFeedback,
    AuthToken,
    EmailToken,
    SiteFeedback,
    User,
)
from lawrag.storage.models import Session as Conversation

router = APIRouter(prefix="/auth", tags=["auth"])

# Thay cho email trong nhật ký quản trị của tài khoản đã xóa
DELETED_LABEL = "tài khoản đã xóa"


class DeleteAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1, max_length=MAX_PASSWORD_CHARS)


@router.delete("/me", status_code=204)
def delete_account(body: DeleteAccountRequest, request: Request, user: CurrentUser) -> Response:
    """Xóa tài khoản đang đăng nhập (bắt nhập lại mật khẩu) và dữ liệu gắn với nó."""
    runtime = runtime_of(request)
    _check_rate(runtime, request, "delete-account", str(user.id))
    try:
        with Session(runtime.engine) as db:
            row = db.get(User, user.id)
            if row is None:
                raise ServiceError(401, "cần đăng nhập")
            if not verify_password(body.password, row.password_hash):
                raise ServiceError(400, "mật khẩu không đúng")
            if row.role == ROLE_ADMIN:
                raise ServiceError(
                    409,
                    "tài khoản quản trị không tự xóa được; nhờ người giữ máy chủ thu hồi quyền "
                    "admin trước (python -m lawrag.api.manage revoke-admin)",
                )
            session_ids = list(
                db.scalars(select(Conversation.session_id).where(Conversation.user_id == user.id))
            )
        for session_id in session_ids:
            delete_conversation_data(runtime, session_id)
        with Session(runtime.engine) as db:
            db.execute(
                update(AnswerFeedback).where(AnswerFeedback.user_id == user.id).values(user_id=None)
            )
            # Góp ý của tài khoản mang email của chính tài khoản: giữ nội dung, bỏ người và email
            db.execute(
                update(SiteFeedback)
                .where(SiteFeedback.user_id == user.id)
                .values(user_id=None, email=None)
            )
            # Nhật ký quản trị ghi email và lý do khóa: giữ dòng (ai làm gì, khi nào), che phần này
            db.execute(
                update(AdminAction)
                .where(AdminAction.target_type == "user", AdminAction.target_id == str(user.id))
                .values(target_label=DELETED_LABEL, detail=None)
            )
            db.execute(delete(AuthToken).where(AuthToken.user_id == user.id))
            db.execute(delete(EmailToken).where(EmailToken.user_id == user.id))
            db.execute(delete(User).where(User.id == user.id))
            # Chỉ ghi id, không ghi email
            log_action(db, None, "user.delete_self", "user", user.id, detail="tự xóa tài khoản")
            db.commit()
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)
    response = Response(status_code=204)
    _clear_cookie(response, runtime.settings)
    return response
