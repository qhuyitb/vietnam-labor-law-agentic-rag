"""Tài khoản người dùng: đăng ký, xác minh email, đăng nhập, đăng xuất, hồ sơ, đổi và đặt lại mật
khẩu.

Phiên đăng nhập là một token ngẫu nhiên nằm trong cookie httpOnly (JavaScript trên trang không đọc
được, nên lỗi XSS không lấy cắp được phiên). Bảng `auth_tokens` chỉ giữ SHA-256 của token: lộ cơ sở
dữ liệu cũng không đăng nhập thay được, và đăng xuất là xóa dòng nên hủy được ngay (JWT thì không).
Cookie đặt `SameSite=Lax` và mọi endpoint đổi dữ liệu nhận JSON, nên trang khác không gửi được
request cùng cookie. Khách (không có cookie) vẫn dùng được `/invoke`, `/stream`, `/resume`.

Mật khẩu băm bằng scrypt có muối (`passwords.py`), không dùng SHA-256: SHA-256 được thiết kế để băm
nhanh nên lộ bảng `users` là dò được mật khẩu yếu rất nhanh; scrypt cố ý chậm và tốn bộ nhớ. SHA-256
chỉ dùng cho token ngẫu nhiên 256 bit (phiên, link trong mail), loại không dò được.

Xác minh email (`AUTH_EMAIL_VERIFICATION`, mặc định bật): đăng ký xong chưa đăng nhập được, hệ thống
gửi link một lần (bảng `email_tokens`, giữ bản băm như `auth_tokens`); bấm link là xác minh và đăng
nhập luôn. Quên mật khẩu gửi link đặt lại, hết hạn sau `PASSWORD_RESET_TTL_MINUTES`; đặt xong thì mọi
phiên cũ bị đăng xuất. Gửi lại mail xác minh và quên mật khẩu luôn trả 204 dù email có tài khoản hay
không, để không dò ra email nào đã đăng ký. Email và tên hiển thị đều không được trùng (tên so không
phân biệt hoa thường, xem `name_key`).

Đăng ký chưa xác minh chỉ là **đăng ký tạm** (`is_pending`): đăng ký lại cùng email thì ghi đè (gõ sai
mật khẩu, chưa nhận được mail vẫn làm lại được), hết hạn link mà không xác minh thì bị xóa, trả lại
email và tên (`purge_pending`, chạy mỗi lần có người đăng ký và lúc API khởi động).

Quản trị viên là tài khoản có `role = "admin"`, chỉ được cấp bằng `make create-admin` (không tự đăng
ký được), đăng nhập và đăng xuất bằng chính các endpoint ở đây (AD01, AD02). Tài khoản bị quản trị
viên khóa (`is_active = False`, AD03) không đăng nhập được và mọi phiên đã bị xóa lúc khóa.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import ceil
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import ColumnElement, and_, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from lawrag.api import emails
from lawrag.api.deps import client_ip, runtime_of, utcnow
from lawrag.api.mailer import deliver
from lawrag.api.passwords import dummy_hash, hash_password, verify_password
from lawrag.api.runtime import Runtime, ServiceError, raise_mapped
from lawrag.config import Settings
from lawrag.storage.models import AuthToken, EmailToken, User, display_name_key

ROLE_USER = "user"
ROLE_ADMIN = "admin"
MIN_PASSWORD_CHARS = 8
MAX_PASSWORD_CHARS = 128
MAX_NAME_CHARS = 120
PURPOSE_VERIFY = "verify"
PURPOSE_RESET = "reset"
# Phần trước @: chữ, số và . _ % + - (không mở đầu, kết thúc bằng dấu chấm, không hai chấm liền);
# tên miền: các nhãn chữ số và gạch ngang cách bằng dấu chấm, đuôi cuối 2–24 chữ cái. Chặn được kiểu
# gõ thiếu `qhuy@gmai.c`; tên miền gõ nhầm hay gặp do `_TYPO_DOMAIN` chặn, còn lại (sai phần trước
# @) thì bước xác minh email chặn
_EMAIL = re.compile(
    r"^(?!\.)(?!.*\.\.)[A-Za-z0-9._%+-]{1,64}(?<!\.)"
    r"@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24}$"
)
# Tên miền gõ nhầm, đúng dạng nhưng không nhận được mail (so trên email chữ thường). Lần lượt: Gmail mà
# không phải gmail.com; tên gần giống Gmail; Yahoo, Outlook, Hotmail, iCloud có đuôi lệch `.com` (vẫn
# nhận yahoo.com.vn, hotmail.co.uk); đuôi không tồn tại gõ nhầm từ `.com`. `.co` là đuôi thật nên
# ten@congty.co vẫn nhận. Khớp với `TYPO_DOMAIN` ở web/lib/validation.ts
_TYPO_DOMAIN = re.compile(
    r"@(?:gmail\.(?!com$).+"
    r"|(?:gmai|gmial|gmal|gmil|gmali|gmaill|gamil|gnail)\..+"
    r"|(?:yahoo|outlook|hotmail|icloud)\.(?:co|cm|om)"
    r"|.+\.(?:xom|con|vom|cpm|ocm|cmo|comm|coom))$"
)

router = APIRouter(prefix="/auth", tags=["auth"])


def normalize_email(value: str) -> str:
    return value.strip().lower()


def clean_name(value: str) -> str:
    """Tên hiển thị lưu xuống: NFC (gõ telex và dán từ Word ra cùng một chuỗi), gộp khoảng trắng."""
    return " ".join(unicodedata.normalize("NFC", value).split())


def name_key(value: str) -> str:
    """Khóa so trùng tên hiển thị: "Quang  Nguyễn" và "quang nguyễn" là một (cùng cách model tự tính
    `users.display_name_key`)."""
    return display_name_key(value) or ""


@dataclass(frozen=True)
class AuthUser:
    """Người đang đăng nhập, tách khỏi phiên làm việc với cơ sở dữ liệu để dùng sau khi đóng nó."""

    id: int
    email: str
    display_name: str
    created_at: datetime
    token_id: int
    role: str = ROLE_USER
    email_verified: bool = True

    @property
    def is_admin(self) -> bool:
        return self.role == ROLE_ADMIN


def _valid_email(value: str) -> str:
    email = normalize_email(value)
    if not _EMAIL.match(email) or _TYPO_DOMAIN.search(email):
        raise ValueError("email không hợp lệ")
    return email


def _valid_password(value: str) -> str:
    if not value.strip():
        raise ValueError("mật khẩu không được chỉ gồm khoảng trắng")
    return value


class Credentials(BaseModel):
    """Email và mật khẩu đúng dạng; lệnh quản trị trên máy (`manage.py`) dùng lại để kiểm."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=254)
    password: str = Field(min_length=MIN_PASSWORD_CHARS, max_length=MAX_PASSWORD_CHARS)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return _valid_email(value)

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        return _valid_password(value)


class RegisterRequest(Credentials):
    # Để trống thì lấy phần trước @ của email (thêm số nếu tên đó đã có người dùng)
    display_name: str = Field(default="", max_length=MAX_NAME_CHARS)

    @field_validator("display_name")
    @classmethod
    def _name(cls, value: str) -> str:
        return clean_name(value)


class EmailRequest(BaseModel):
    """Gửi lại mail xác minh, quên mật khẩu: chỉ cần email."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return normalize_email(value)


class TokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=1, max_length=128)


class PasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=MIN_PASSWORD_CHARS, max_length=MAX_PASSWORD_CHARS)

    @field_validator("new_password")
    @classmethod
    def _password(cls, value: str) -> str:
        return _valid_password(value)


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

    display_name: str = Field(max_length=MAX_NAME_CHARS)

    @field_validator("display_name")
    @classmethod
    def _name(cls, value: str) -> str:
        return clean_name(value)


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=MAX_PASSWORD_CHARS)
    new_password: str = Field(min_length=MIN_PASSWORD_CHARS, max_length=MAX_PASSWORD_CHARS)

    @field_validator("new_password")
    @classmethod
    def _password(cls, value: str) -> str:
        return _valid_password(value)


class UserOut(BaseModel):
    id: int
    email: str
    display_name: str
    created_at: datetime
    # `admin` thì giao diện hiện lối vào trang quản trị
    role: str
    # Đăng ký khi đang bật xác minh email trả `false` và không đặt cookie: giao diện hiện màn "kiểm
    # tra hộp thư" thay vì vào thẳng trang hỏi đáp
    email_verified: bool = True


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        created_at=user.created_at,
        role=user.role,
        email_verified=user.email_verified_at is not None,
    )


NAME_TAKEN = "tên hiển thị này đã có người dùng, chọn tên khác"
EMAIL_TAKEN = "email này đã được đăng ký"


def name_taken(db: Session, name: str, *, except_user_id: int | None = None) -> bool:
    """Tên đã có tài khoản khác dùng chưa (không phân biệt hoa thường, khoảng trắng thừa)."""
    query = select(User.id).where(User.display_name_key == name_key(name))
    if except_user_id is not None:
        query = query.where(User.id != except_user_id)
    return db.scalar(query) is not None


def free_default_name(db: Session, email: str) -> str:
    """Tên mặc định khi đăng ký không nhập tên: phần trước @, đã có người dùng thì thêm 2, 3...
    (hai người `an@a.com` và `an@b.com` đều không nhập tên)."""
    base = clean_name(email.split("@")[0])[: MAX_NAME_CHARS - 4]
    name, n = base, 1
    while name_taken(db, name):
        n += 1
        name = f"{base}{n}"
    return name


def is_pending() -> ColumnElement[bool]:
    """Điều kiện SQL của đăng ký tạm. Ngoài "chưa xác minh" còn đòi chưa từng đăng nhập (lúc tắt
    `AUTH_EMAIL_VERIFICATION` tài khoản chưa xác minh vẫn vào được, nên có thể đã có hội thoại), không
    bị khóa (không đăng ký lại để thoát khóa) và không phải admin."""
    return and_(
        User.email_verified_at.is_(None),
        User.last_login_at.is_(None),
        User.is_active.is_(True),
        User.role == ROLE_USER,
    )


def _delete_pending(db: Session, condition: ColumnElement[bool]) -> int:
    """Xóa đăng ký tạm khớp `condition` cùng link của nó, trả số dòng đã xóa. Kiểm lại `is_pending`
    trong chính câu DELETE: tài khoản vừa được xác minh ở request khác thì không bị xóa."""
    ids = list(db.scalars(select(User.id).where(is_pending(), condition)))
    if not ids:
        return 0
    db.execute(delete(EmailToken).where(EmailToken.user_id.in_(ids)))
    result = db.execute(
        delete(User).where(User.id.in_(ids), is_pending()),
        execution_options={"synchronize_session": False},
    )
    return result.rowcount


def purge_pending(db: Session, ttl_hours: int) -> int:
    """Xóa đăng ký tạm quá `ttl_hours` giờ và không còn link nào dùng được (gửi lại mail thì được
    thêm hạn của link mới). Người gọi tự commit."""
    now = utcnow()
    live_link = (
        select(EmailToken.id)
        .where(
            EmailToken.user_id == User.id,
            EmailToken.used_at.is_(None),
            EmailToken.expires_at > now,
        )
        .exists()
    )
    return _delete_pending(db, and_(User.created_at < now - timedelta(hours=ttl_hours), ~live_link))


def _verify_ttl(settings: Settings) -> timedelta:
    return timedelta(hours=settings.email_verify_ttl_hours)


def _reset_ttl(settings: Settings) -> timedelta:
    return timedelta(minutes=settings.password_reset_ttl_minutes)


def _mail_wait_s(db: Session, email: str, purpose: str, ttl: timedelta, settings: Settings) -> int:
    """Còn bao nhiêu giây mới được gửi tiếp mail `purpose` cho tài khoản này, 0 là gửi được. Giờ gửi
    suy từ hạn của link còn treo (`expires_at - ttl`), không cần cột hay bộ đếm riêng."""
    expires_at = db.scalar(
        select(func.max(EmailToken.expires_at))
        .join(User, User.id == EmailToken.user_id)
        .where(User.email == email, EmailToken.purpose == purpose, EmailToken.used_at.is_(None))
    )
    if expires_at is None:
        return 0
    elapsed = (utcnow() - (expires_at - ttl)).total_seconds()
    # Chặn trên: vừa tăng TTL trong cấu hình thì giờ gửi suy ra bị lệch, không được chờ quá cooldown
    return min(
        max(0, ceil(settings.email_resend_cooldown_s - elapsed)), settings.email_resend_cooldown_s
    )


def _issue_email_token(db: Session, user_id: int, purpose: str, ttl: timedelta) -> str:
    """Tạo link một lần cho `purpose`, lưu bản băm. Xóa link cùng loại chưa dùng của tài khoản này
    (chỉ link gửi sau cùng còn dùng được) và link đã hết hạn của mọi người."""
    token = secrets.token_urlsafe(32)
    db.execute(delete(EmailToken).where(EmailToken.expires_at < utcnow()))
    db.execute(
        delete(EmailToken).where(
            EmailToken.user_id == user_id,
            EmailToken.purpose == purpose,
            EmailToken.used_at.is_(None),
        )
    )
    db.add(
        EmailToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=hash_token(token),
            expires_at=utcnow() + ttl,
        )
    )
    return token


def _consume_email_token(db: Session, token: str, purpose: str) -> User:
    """Đánh dấu link đã dùng và trả tài khoản; link sai, đã dùng, hết hạn hay của tài khoản đã bị
    khóa đều trả cùng một lỗi 400."""
    row = db.scalar(
        select(EmailToken).where(
            EmailToken.token_hash == hash_token(token),
            EmailToken.purpose == purpose,
            EmailToken.used_at.is_(None),
            EmailToken.expires_at > utcnow(),
        )
    )
    user = db.get(User, row.user_id) if row is not None else None
    if row is None or user is None or not user.is_active:
        raise ServiceError(400, "link không hợp lệ, đã dùng hoặc đã hết hạn", code="token_invalid")
    row.used_at = utcnow()
    return user


def _send_verify_mail(
    background: BackgroundTasks, runtime: Runtime, db: Session, user: User
) -> None:
    s = runtime.settings
    token = _issue_email_token(db, user.id, PURPOSE_VERIFY, _verify_ttl(s))
    mail = emails.verify_email(
        user.email,
        user.display_name,
        token,
        s.web_base_url,
        s.email_verify_ttl_hours,
        user.created_at,
    )
    background.add_task(deliver, runtime.mailer, mail)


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
                user.id,
                user.email,
                user.display_name,
                user.created_at,
                token_id,
                user.role,
                email_verified=user.email_verified_at is not None,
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
def register(
    body: RegisterRequest, request: Request, response: Response, background: BackgroundTasks
) -> UserOut:
    """Tạo tài khoản. Bật xác minh email thì gửi link xác minh và chưa đăng nhập (`email_verified`
    false, không đặt cookie); tắt thì đăng nhập luôn như trước. Email đang là đăng ký tạm thì ghi đè:
    tên, mật khẩu mới và link mới, link cũ hết dùng được. Đếm tần suất cả theo email vì mỗi lần đăng
    ký lại là một mail gửi tới địa chỉ đó."""
    runtime = runtime_of(request)
    _check_rate(runtime, request, "register", body.email)
    verify = runtime.settings.auth_email_verification
    password_hash = hash_password(body.password)
    token: str | None = None
    try:
        with Session(runtime.engine) as db:
            if verify:
                # Đăng ký lại ngay sau khi vừa gửi mail: chờ hết giãn cách, không bắn thêm mail
                s = runtime.settings
                wait = _mail_wait_s(db, body.email, PURPOSE_VERIFY, _verify_ttl(s), s)
                if wait:
                    raise ServiceError(
                        429,
                        f"vừa gửi mail xác minh tới email này, thử lại sau {wait} giây",
                        retry_after_s=wait,
                        code="mail_cooldown",
                    )
            # Lỗi ở các bước sau (tên trùng...) thì rollback, đăng ký tạm cũ còn nguyên
            purge_pending(db, runtime.settings.email_verify_ttl_hours)
            _delete_pending(db, User.email == body.email)
            if db.scalar(select(User.id).where(User.email == body.email)) is not None:
                raise ServiceError(409, EMAIL_TAKEN, code="email_taken")
            if body.display_name and name_taken(db, body.display_name):
                raise ServiceError(409, NAME_TAKEN, code="name_taken")
            name = body.display_name or free_default_name(db, body.email)
            user = User(
                email=body.email,
                password_hash=password_hash,
                display_name=name,
                email_verified_at=None if verify else utcnow(),
            )
            db.add(user)
            try:
                db.flush()
            except IntegrityError as exc:  # hai request đăng ký cùng email hay cùng tên một lúc
                raise ServiceError(409, "email hoặc tên hiển thị vừa có người đăng ký") from exc
            if verify:
                _send_verify_mail(background, runtime, db, user)
            else:
                _revoke_cookie_token(db, request, runtime.settings)
                token = _issue_token(db, user.id, runtime.settings)
                user.last_login_at = utcnow()
            db.commit()
            out = _user_out(user)
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)
    if token is not None:
        _set_cookie(response, runtime.settings, token)
    return out


@router.post("/verify-email", response_model=UserOut)
def verify_email(body: TokenRequest, request: Request, response: Response) -> UserOut:
    """Bấm link xác minh trong mail: ghi đã xác minh và đăng nhập luôn (đặt cookie phiên)."""
    runtime = runtime_of(request)
    _check_rate(runtime, request, "verify-email", None)
    try:
        with Session(runtime.engine) as db:
            user = _consume_email_token(db, body.token, PURPOSE_VERIFY)
            if user.email_verified_at is None:
                user.email_verified_at = utcnow()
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


@router.post("/resend-verification", status_code=204)
def resend_verification(
    body: EmailRequest, request: Request, background: BackgroundTasks
) -> Response:
    """Gửi lại mail xác minh. Luôn 204 (email chưa đăng ký, đã xác minh hay bị khóa cũng vậy) để không
    dò được email nào có tài khoản; giới hạn tần suất theo IP và theo email. Chưa hết
    `EMAIL_RESEND_COOLDOWN_S` từ mail trước thì không gửi thêm, link trong mail trước vẫn dùng được."""
    runtime = runtime_of(request)
    s = runtime.settings
    _check_rate(runtime, request, "resend-verification", body.email)
    try:
        with Session(runtime.engine) as db:
            user = db.scalar(select(User).where(User.email == body.email))
            if (
                user is not None
                and user.is_active
                and user.email_verified_at is None
                and not _mail_wait_s(db, body.email, PURPOSE_VERIFY, _verify_ttl(s), s)
            ):
                _send_verify_mail(background, runtime, db, user)
                db.commit()
    except Exception as exc:
        raise_mapped(exc)
    return Response(status_code=204, background=background)


@router.post("/forgot-password", status_code=204)
def forgot_password(body: EmailRequest, request: Request, background: BackgroundTasks) -> Response:
    """Gửi link đặt lại mật khẩu tới email nếu có tài khoản đang hoạt động. Luôn 204, có
    giãn cách giữa hai mail, như `resend_verification`."""
    runtime = runtime_of(request)
    _check_rate(runtime, request, "forgot-password", body.email)
    s = runtime.settings
    try:
        with Session(runtime.engine) as db:
            user = db.scalar(select(User).where(User.email == body.email))
            if (
                user is not None
                and user.is_active
                and not _mail_wait_s(db, body.email, PURPOSE_RESET, _reset_ttl(s), s)
            ):
                token = _issue_email_token(db, user.id, PURPOSE_RESET, _reset_ttl(s))
                mail = emails.reset_password(
                    user.email,
                    user.display_name,
                    token,
                    s.web_base_url,
                    s.password_reset_ttl_minutes,
                )
                background.add_task(deliver, runtime.mailer, mail)
                db.commit()
    except Exception as exc:
        raise_mapped(exc)
    return Response(status_code=204, background=background)


@router.post("/reset-password", status_code=204)
def reset_password(body: PasswordReset, request: Request) -> Response:
    """Đặt mật khẩu mới bằng link trong mail. Mọi phiên đăng nhập của tài khoản bị đăng xuất (người
    đang cầm phiên cũ có thể là người đã lấy được mật khẩu cũ). Bấm được link trong mail cũng chứng
    minh sở hữu email, nên tài khoản chưa xác minh được ghi là đã xác minh."""
    runtime = runtime_of(request)
    _check_rate(runtime, request, "reset-password", None)
    try:
        with Session(runtime.engine) as db:
            user = _consume_email_token(db, body.token, PURPOSE_RESET)
            user.password_hash = hash_password(body.new_password)
            if user.email_verified_at is None:
                user.email_verified_at = utcnow()
            db.execute(delete(AuthToken).where(AuthToken.user_id == user.id))
            # Link đặt lại khác còn treo (bấm "quên mật khẩu" nhiều lần) cũng hết dùng được
            db.execute(
                delete(EmailToken).where(
                    EmailToken.user_id == user.id,
                    EmailToken.purpose == PURPOSE_RESET,
                    EmailToken.used_at.is_(None),
                )
            )
            db.commit()
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)
    response = Response(status_code=204)
    _clear_cookie(response, runtime.settings)
    return response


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
            if runtime.settings.auth_email_verification and user.email_verified_at is None:
                raise ServiceError(
                    403,
                    "email chưa được xác minh: mở link trong mail xác minh, hoặc gửi lại mail",
                    code="email_unverified",
                )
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
        email_verified=user.email_verified,
    )


@router.patch("/me", response_model=UserOut)
def update_profile(body: ProfileUpdate, request: Request) -> UserOut:
    """Đổi tên hiển thị (để trống thì về tên mặc định theo email); tên đã có người khác dùng thì 409.
    Email chưa đổi được: đổi email cần gửi link xác minh tới email mới, chưa làm."""
    user = require_user(request)
    runtime = runtime_of(request)
    try:
        with Session(runtime.engine) as db:
            row = db.get(User, user.id)
            name = body.display_name
            if not name:
                # Tên mặc định của chính mình thì giữ, không thêm số
                own = clean_name(row.email.split("@")[0])
                name = own if not name_taken(db, own, except_user_id=row.id) else None
                name = name or free_default_name(db, row.email)
            elif name_taken(db, name, except_user_id=row.id):
                raise ServiceError(409, NAME_TAKEN, code="name_taken")
            row.display_name = name
            try:
                db.commit()
            except IntegrityError as exc:  # người khác vừa lấy đúng tên này
                raise ServiceError(409, NAME_TAKEN, code="name_taken") from exc
            return _user_out(row)
    except ServiceError:
        raise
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
