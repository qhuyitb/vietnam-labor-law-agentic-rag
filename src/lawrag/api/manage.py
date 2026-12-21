"""Lệnh quản trị chạy trên máy: cấp và thu hồi quyền admin (nghiệp vụ AD01 "tài khoản Admin được cấp"),
đặt lại mật khẩu thay người dùng (người dùng tự đặt lại được qua "Quên mật khẩu" khi hệ thống gửi được
email; lệnh này cho lúc chưa cấu hình mail hay tài khoản admin).

Không có endpoint nào biến tài khoản thường thành admin, nên quyền admin chỉ cấp được bởi người có
quyền chạy lệnh trên máy chủ.

    make create-admin EMAIL=quang@example.com           # tạo mới (hỏi mật khẩu) hoặc nâng tài khoản có sẵn
    python -m lawrag.api.manage create-admin --email quang@example.com --name "Quang"
    python -m lawrag.api.manage create-admin --email a@b.vn --password-stdin < matkhau.txt
    python -m lawrag.api.manage revoke-admin --email quang@example.com
    make reset-password EMAIL=thu@example.com           # đặt mật khẩu mới (hỏi), đăng xuất mọi phiên
    make purge-old                                      # đếm dữ liệu quá hạn lưu (chưa xóa gì)
    make purge-old ARGS=--apply                         # dọn thật
"""

from __future__ import annotations

import argparse
import getpass
import sys
from collections.abc import Callable
from typing import Any

from pydantic import ValidationError
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from lawrag.api.audit import CLI, log_action
from lawrag.api.auth import (
    ROLE_ADMIN,
    ROLE_USER,
    Credentials,
    clean_name,
    free_default_name,
    name_taken,
    normalize_email,
)
from lawrag.api.deps import utcnow
from lawrag.api.passwords import hash_password
from lawrag.api.retention import purge_old
from lawrag.config import get_settings
from lawrag.storage.db import make_engine
from lawrag.storage.models import AuthToken, User


class ManageError(Exception):
    """Lỗi người dùng nhập (email sai, mật khẩu ngắn, tài khoản không có)."""


def _validated(email: str, password: str) -> Credentials:
    try:
        return Credentials(email=email, password=password)
    except ValidationError as exc:
        reasons = "; ".join(err["msg"].removeprefix("Value error, ") for err in exc.errors())
        raise ManageError(reasons) from exc


def find_user(engine: Engine, email: str) -> User | None:
    with Session(engine) as db:
        return db.scalar(select(User).where(User.email == normalize_email(email)))


def create_admin(
    engine: Engine, email: str, password: str | None = None, display_name: str = ""
) -> tuple[User, bool]:
    """Nâng tài khoản `email` lên admin (mở khóa luôn nếu đang khóa), chưa có thì tạo mới với
    `password`. Trả tài khoản và `True` nếu vừa tạo mới."""
    with Session(engine, expire_on_commit=False) as db:
        user = db.scalar(select(User).where(User.email == normalize_email(email)))
        if user is not None:
            user.role = ROLE_ADMIN
            user.is_active = True
            user.locked_at = user.locked_by = user.lock_reason = None
            # Admin do người vận hành cấp: coi như đã xác minh email
            user.email_verified_at = user.email_verified_at or utcnow()
            name = clean_name(display_name)
            if name:
                if name_taken(db, name, except_user_id=user.id):
                    raise ManageError(f"tên hiển thị {name!r} đã có người dùng")
                user.display_name = name
            log_action(db, None, "user.grant_admin", "user", user.id, label=user.email, detail=CLI)
            db.commit()
            return user, False
        if password is None:
            raise ManageError("tài khoản chưa có, cần mật khẩu để tạo mới")
        body = _validated(email, password)
        name = clean_name(display_name)
        if name and name_taken(db, name):
            raise ManageError(f"tên hiển thị {name!r} đã có người dùng")
        name = name or free_default_name(db, body.email)
        user = User(
            email=body.email,
            password_hash=hash_password(body.password),
            display_name=name,
            email_verified_at=utcnow(),
            role=ROLE_ADMIN,
        )
        db.add(user)
        db.flush()
        log_action(db, None, "user.grant_admin", "user", user.id, label=user.email, detail=CLI)
        db.commit()
        return user, True


def revoke_admin(engine: Engine, email: str) -> User:
    """Hạ admin về tài khoản thường và đăng xuất mọi phiên của nó (phiên cũ mang quyền admin)."""
    with Session(engine, expire_on_commit=False) as db:
        user = db.scalar(select(User).where(User.email == normalize_email(email)))
        if user is None:
            raise ManageError(f"không có tài khoản {normalize_email(email)}")
        user.role = ROLE_USER
        db.execute(delete(AuthToken).where(AuthToken.user_id == user.id))
        log_action(db, None, "user.revoke_admin", "user", user.id, label=user.email, detail=CLI)
        db.commit()
        return user


def reset_password(engine: Engine, email: str, password: str) -> User:
    """Đặt mật khẩu mới cho tài khoản có sẵn và đăng xuất mọi phiên của nó (người đang cầm phiên cũ
    có thể không phải chủ tài khoản). Không đổi vai trò, không mở khóa: tài khoản đang bị khóa vẫn bị
    khóa."""
    body = _validated(email, password)
    with Session(engine, expire_on_commit=False) as db:
        user = db.scalar(select(User).where(User.email == body.email))
        if user is None:
            raise ManageError(f"không có tài khoản {body.email}")
        user.password_hash = hash_password(body.password)
        db.execute(delete(AuthToken).where(AuthToken.user_id == user.id))
        log_action(db, None, "user.reset_password", "user", user.id, label=user.email, detail=CLI)
        db.commit()
        return user


def _ask_password(prompt: str = "Mật khẩu cho tài khoản admin mới: ") -> str:
    first = getpass.getpass(prompt)
    if first != getpass.getpass("Nhập lại mật khẩu: "):
        raise ManageError("hai lần nhập mật khẩu không khớp")
    return first


def _purge(
    args: argparse.Namespace,
    engine: Engine,
    default_days: int,
    checkpointer: Callable[[], Any] | None,
    settings: Any,
) -> int:
    days = args.days if args.days is not None else default_days
    if days < 1:
        raise ManageError("--days phải từ 1 trở lên")
    runtime = None
    if args.apply and checkpointer is None:
        # Checkpointer thật chỉ dựng khi cần xóa thật (PostgreSQL phải chạy)
        from lawrag.api.runtime import Runtime

        runtime = Runtime(settings, engine=engine)
        checkpointer = runtime.checkpointer
    try:
        report = purge_old(engine, checkpointer, days=days, apply=args.apply)
    finally:
        if runtime is not None:
            runtime.close()
    print("\n".join(report.lines()))
    return 0


def main(
    argv: list[str] | None = None,
    *,
    engine: Engine | None = None,
    checkpointer: Callable[[], Any] | None = None,
) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-admin", help="tạo hoặc nâng một tài khoản lên admin")
    create.add_argument("--email", required=True)
    create.add_argument("--name", default="", help="tên hiển thị")
    create.add_argument(
        "--password-stdin", action="store_true", help="đọc mật khẩu từ stdin thay vì hỏi"
    )
    revoke = sub.add_parser("revoke-admin", help="hạ một admin về tài khoản thường")
    revoke.add_argument("--email", required=True)
    reset = sub.add_parser("reset-password", help="đặt lại mật khẩu cho người quên mật khẩu")
    reset.add_argument("--email", required=True)
    reset.add_argument(
        "--password-stdin", action="store_true", help="đọc mật khẩu từ stdin thay vì hỏi"
    )
    purge = sub.add_parser(
        "purge-old", help="dọn chữ câu hỏi, hàng đợi leo thang, hội thoại khách quá hạn lưu"
    )
    purge.add_argument(
        "--days", type=int, default=None, help="số ngày giữ (mặc định RETENTION_DAYS trong .env)"
    )
    purge.add_argument(
        "--apply", action="store_true", help="dọn thật; không có cờ này thì chỉ đếm và in ra"
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    engine = engine or make_engine(settings.postgres_dsn)
    try:
        if args.command == "purge-old":
            return _purge(args, engine, settings.retention_days, checkpointer, settings)
        if args.command == "revoke-admin":
            user = revoke_admin(engine, args.email)
            print(f"đã hạ {user.email} về tài khoản thường, mọi phiên đã bị đăng xuất")
            return 0
        if args.command == "reset-password":
            # Kiểm tài khoản trước khi hỏi mật khẩu, để gõ sai email thì biết ngay
            if find_user(engine, args.email) is None:
                raise ManageError(f"không có tài khoản {normalize_email(args.email)}")
            password = (
                sys.stdin.readline().rstrip("\r\n")
                if args.password_stdin
                else _ask_password("Mật khẩu mới: ")
            )
            user = reset_password(engine, args.email, password)
            print(f"đã đặt lại mật khẩu cho {user.email}, mọi phiên đã bị đăng xuất")
            return 0
        password = None
        if find_user(engine, args.email) is None:
            password = (
                sys.stdin.readline().rstrip("\r\n") if args.password_stdin else _ask_password()
            )
        user, created = create_admin(engine, args.email, password, args.name)
    except ManageError as exc:
        print(f"lỗi: {exc}", file=sys.stderr)
        return 1
    verb = "đã tạo tài khoản admin" if created else "đã nâng tài khoản lên admin"
    print(f"{verb}: {user.email} (id {user.id})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
