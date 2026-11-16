"""Tài khoản người dùng: đăng ký, đăng nhập, đăng xuất, hồ sơ, đổi mật khẩu.

Phiên đăng nhập là một token ngẫu nhiên nằm trong cookie httpOnly (JavaScript trên trang không đọc
được, nên lỗi XSS không lấy cắp được phiên). Bảng `auth_tokens` chỉ giữ SHA-256 của token: lộ cơ sở
dữ liệu cũng không đăng nhập thay được, và đăng xuất là xóa dòng nên hủy được ngay (JWT thì không).
Cookie đặt `SameSite=Lax` và mọi endpoint đổi dữ liệu nhận JSON, nên trang khác không gửi được
request cùng cookie. Khách (không có cookie) vẫn dùng được `/invoke`, `/stream`, `/resume`.

Quản trị viên là tài khoản có `role = "admin"`, chỉ được cấp bằng `make create-admin` (không tự đăng
ký được), đăng nhập và đăng xuất bằng chính các endpoint ở đây (AD01, AD02). Tài khoản bị quản trị
viên khóa (`is_active = False`, AD03) không đăng nhập được và mọi phiên đã bị xóa lúc khóa.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from lawrag.api.deps import client_ip, runtime_of, utcnow
from lawrag.api.passwords import dummy_hash, hash_password, verify_password
from lawrag.api.runtime import Runtime, ServiceError, raise_mapped
from lawrag.config import Settings
from lawrag.storage.models import AuthToken, User

ROLE_USER = "user"
ROLE_ADMIN = "admin"
MIN_PASSWORD_CHARS = 8
MAX_PASSWORD_CHARS = 128
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

router = APIRouter(prefix="/auth", tags=["auth"])


def normalize_email(value: str) -> str:
    return value.strip().lower()


@dataclass(frozen=True)
class AuthUser:
    """Người đang đăng nhập, tách khỏi phiên làm việc với cơ sở dữ liệu để dùng sau khi đóng nó."""

    id: int
    email: str
    display_name: str
    created_at: datetime
    token_id: int
    role: str = ROLE_USER

    @property
    def is_admin(self) -> bool:
        return self.role == ROLE_ADMIN


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=254)
    password: str = Field(min_length=MIN_PASSWORD_CHARS, max_length=MAX_PASSWORD_CHARS)
    display_name: str = Field(default="", max_length=120)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        email = normalize_email(value)
        if not _EMAIL.match(email):
            raise ValueError("email không hợp lệ")
        return email

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("mật khẩu không được chỉ gồm khoảng trắng")
        return value

    @field_validator("display_name")
    @classmethod
    def _name(cls, value: str) -> str:
        return value.strip()


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_CHARS)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return normalize_email(value)


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(max_length=120)

    @field_validator("display_name")
    @classmethod
    def _name(cls, value: str) -> str:
        return value.strip()


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=MAX_PASSWORD_CHARS)
    new_password: str = Field(min_length=MIN_PASSWORD_CHARS, max_length=MAX_PASSWORD_CHARS)

    @field_validator("new_password")
    @classmethod
    def _password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("mật khẩu không được chỉ gồm khoảng trắng")
        return value


class UserOut(BaseModel):
    id: int
    email: str
    display_name: str
    created_at: datetime
    # `admin` thì giao diện hiện lối vào trang quản trị
    role: str


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        created_at=user.created_at,
        role=user.role,
    )


def _set_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        settings.auth_cookie_name,
        token,
        max_age=settings.auth_token_ttl_days * 86400,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
        path="/",
    )


def _clear_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        settings.auth_cookie_name,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
        path="/",
    )


def _issue_token(db: Session, user_id: int, settings: Settings) -> str:
    """Tạo token phiên, lưu bản băm; dọn luôn token đã hết hạn của mọi người."""
    token = secrets.token_urlsafe(32)
    db.execute(delete(AuthToken).where(AuthToken.expires_at < utcnow()))
    db.add(
        AuthToken(
            user_id=user_id,
            token_hash=hash_token(token),
            expires_at=utcnow() + timedelta(days=settings.auth_token_ttl_days),
        )
    )
    return token


def _revoke_cookie_token(db: Session, request: Request, settings: Settings) -> None:
    """Thu hồi token đang nằm trong cookie trước khi cấp token mới. Đăng nhập lại hay đăng ký tài
    khoản khác trên cùng trình duyệt thì cookie bị ghi đè, token cũ không còn ai giữ nhưng vẫn hợp lệ
    tới khi hết hạn nếu không xóa."""
    token = request.cookies.get(settings.auth_cookie_name)
    if token:
        db.execute(delete(AuthToken).where(AuthToken.token_hash == hash_token(token)))


def _check_rate(runtime: Runtime, request: Request, action: str, email: str | None) -> None:
    """Đếm theo IP, và theo email khi đăng nhập, để chặn dò mật khẩu; vượt thì 429."""
    ip = client_ip(request, trust_proxy=runtime.settings.api_trust_proxy_headers)
    keys = [f"{action}:ip:{ip}"] + ([f"{action}:email:{email}"] if email else [])
    # Đếm cả hai khóa dù khóa đầu đã bị chặn, để bộ đếm theo email không bị bỏ sót
    decisions = [runtime.auth_limiter.hit(key) for key in keys]
    blocked = [d for d in decisions if not d.allowed]
    if blocked:
        wait = max(d.retry_after_s for d in blocked)
        raise ServiceError(429, f"thử quá nhiều lần, thử lại sau {wait} giây", retry_after_s=wait)


def current_user(request: Request) -> AuthUser | None:
    """Người đăng nhập theo cookie; không có cookie, token sai, hết hạn hoặc tài khoản đã bị khóa
    thì None."""
    runtime = runtime_of(request)
    token = request.cookies.get(runtime.settings.auth_cookie_name)
    if not token:
        return None
    try:
        with Session(runtime.engine) as db:
            row = db.execute(
                select(User, AuthToken.id)
                .join(AuthToken, AuthToken.user_id == User.id)
                .where(
                    AuthToken.token_hash == hash_token(token),
                    AuthToken.expires_at > utcnow(),
                    User.is_active.is_(True),
                )
            ).first()
            if row is None:
                return None
            user, token_id = row
            return AuthUser(
                user.id, user.email, user.display_name, user.created_at, token_id, user.role
            )
    except Exception as exc:
        raise_mapped(exc)


def require_user(request: Request) -> AuthUser:
    user = current_user(request)
    if user is None:
        raise ServiceError(401, "cần đăng nhập")
    return user


def require_admin(request: Request) -> AuthUser:
    """Người đăng nhập phải là quản trị viên: chưa đăng nhập thì 401, tài khoản thường thì 403."""
    user = require_user(request)
    if not user.is_admin:
        raise ServiceError(403, "cần quyền quản trị")
    return user


CurrentUser = Annotated[AuthUser, Depends(require_user)]
AdminUser = Annotated[AuthUser, Depends(require_admin)]


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: RegisterRequest, request: Request, response: Response) -> UserOut:
    """Tạo tài khoản và đăng nhập luôn (đặt cookie phiên)."""
    runtime = runtime_of(request)
    _check_rate(runtime, request, "register", None)
    password_hash = hash_password(body.password)
    try:
        with Session(runtime.engine) as db:
            if db.scalar(select(User.id).where(User.email == body.email)) is not None:
                raise ServiceError(409, "email này đã được đăng ký")
            user = User(
                email=body.email,
                password_hash=password_hash,
                display_name=body.display_name or body.email.split("@")[0],
            )
            db.add(user)
            try:
                db.flush()
            except IntegrityError as exc:  # hai request đăng ký cùng email một lúc
                raise ServiceError(409, "email này đã được đăng ký") from exc
            _revoke_cookie_token(db, request, runtime.settings)
            token = _issue_token(db, user.id, runtime.settings)
            user.last_login_at = utcnow()
            db.commit()
            out = _user_out(user)
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)
    _set_cookie(response, runtime.settings, token)
    return out


@router.post("/login", response_model=UserOut)
def login(body: LoginRequest, request: Request, response: Response) -> UserOut:
    """Đăng nhập bằng email và mật khẩu, đặt cookie phiên. Sai email hay sai mật khẩu đều trả cùng
    một thông báo và tốn thời gian như nhau, để không dò ra email nào đã đăng ký."""
    runtime = runtime_of(request)
    _check_rate(runtime, request, "login", body.email)
    try:
        with Session(runtime.engine) as db:
            user = db.scalar(select(User).where(User.email == body.email))
            stored = user.password_hash if user else dummy_hash()
            if not verify_password(body.password, stored) or user is None:
                raise ServiceError(401, "email hoặc mật khẩu không đúng")
            # Kiểm khóa sau mật khẩu: không có mật khẩu thì không dò được tài khoản nào đang bị khóa
            if not user.is_active:
                raise ServiceError(403, "tài khoản đã bị khóa, liên hệ quản trị viên")
            _revoke_cookie_token(db, request, runtime.settings)
            token = _issue_token(db, user.id, runtime.settings)
            user.last_login_at = utcnow()
            db.commit()
            out = _user_out(user)
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)
    _set_cookie(response, runtime.settings, token)
    return out


@router.post("/logout", status_code=204)
def logout(request: Request) -> Response:
    """Xóa token phiên khỏi cơ sở dữ liệu và xóa cookie. Chưa đăng nhập cũng trả 204."""
    runtime = runtime_of(request)
    token = request.cookies.get(runtime.settings.auth_cookie_name)
    if token:
        try:
            with Session(runtime.engine) as db:
                db.execute(delete(AuthToken).where(AuthToken.token_hash == hash_token(token)))
                db.commit()
        except Exception as exc:
            raise_mapped(exc)
    response = Response(status_code=204)
    _clear_cookie(response, runtime.settings)
    return response


@router.get("/me", response_model=UserOut)
def me(request: Request) -> UserOut:
    user = require_user(request)
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        created_at=user.created_at,
        role=user.role,
    )


@router.patch("/me", response_model=UserOut)
def update_profile(body: ProfileUpdate, request: Request) -> UserOut:
    """Đổi tên hiển thị. Email không đổi được vì chưa có bước xác minh email."""
    user = require_user(request)
    runtime = runtime_of(request)
    try:
        with Session(runtime.engine) as db:
            row = db.get(User, user.id)
            row.display_name = body.display_name or row.email.split("@")[0]
            db.commit()
            return _user_out(row)
    except Exception as exc:
        raise_mapped(exc)


@router.post("/change-password", status_code=204)
def change_password(body: PasswordChange, request: Request) -> Response:
    """Đổi mật khẩu; mọi phiên đăng nhập khác của tài khoản bị đăng xuất, phiên hiện tại giữ lại."""
    user = require_user(request)
    runtime = runtime_of(request)
    _check_rate(runtime, request, "change-password", str(user.id))
    try:
        with Session(runtime.engine) as db:
            row = db.get(User, user.id)
            if not verify_password(body.current_password, row.password_hash):
                raise ServiceError(400, "mật khẩu hiện tại không đúng")
            if body.new_password == body.current_password:
                raise ServiceError(400, "mật khẩu mới phải khác mật khẩu hiện tại")
            row.password_hash = hash_password(body.new_password)
            db.execute(
                delete(AuthToken).where(AuthToken.user_id == user.id, AuthToken.id != user.token_id)
            )
            db.commit()
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)
    return Response(status_code=204)
