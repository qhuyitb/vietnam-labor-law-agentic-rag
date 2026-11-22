"""Lệnh trên máy cấp và thu hồi quyền admin (`python -m lawrag.api.manage`)."""

from __future__ import annotations

import io

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.api.helpers import another_client, make_client, memory_engine

from lawrag.api import manage
from lawrag.storage.models import AuthToken, User


def users(engine) -> list[User]:
    with Session(engine) as db:
        return list(db.scalars(select(User)))


def test_tao_admin_moi_qua_stdin(monkeypatch, capsys) -> None:
    engine = memory_engine()
    monkeypatch.setattr("sys.stdin", io.StringIO("mat-khau-quan-tri-1\n"))
    code = manage.main(
        [
            "create-admin",
            "--email",
            " Admin@Example.com ",
            "--name",
            "Quản trị",
            "--password-stdin",
        ],
        engine=engine,
    )
    assert code == 0 and "đã tạo tài khoản admin: admin@example.com" in capsys.readouterr().out
    [user] = users(engine)
    assert (user.email, user.role, user.display_name) == ("admin@example.com", "admin", "Quản trị")
    assert user.password_hash.startswith("scrypt$")


def test_nang_tai_khoan_co_san_khong_hoi_mat_khau_va_mo_khoa(capsys) -> None:
    client, engine = make_client([])
    browser = another_client(client)
    browser.post(
        "/auth/register", json={"email": "quang@example.com", "password": "mat-khau-dai-123"}
    )
    with Session(engine) as db:
        user = db.scalar(select(User))
        user.is_active = False
        db.commit()
    assert manage.main(["create-admin", "--email", "quang@example.com"], engine=engine) == 0
    assert "đã nâng tài khoản lên admin" in capsys.readouterr().out
    [user] = users(engine)
    assert user.role == "admin" and user.is_active is True
    # mật khẩu cũ vẫn dùng được, và giờ vào được trang quản trị
    admin = another_client(client)
    admin.post("/auth/login", json={"email": "quang@example.com", "password": "mat-khau-dai-123"})
    assert admin.get("/admin/users").status_code == 200


@pytest.mark.parametrize(
    ("email", "password", "hint"),
    [("khong-phai-email", "mat-khau-dai-123", "email"), ("a@example.com", "ngan", "8")],
)
def test_tao_admin_sai_dau_vao_thi_bao_loi(monkeypatch, capsys, email, password, hint) -> None:
    engine = memory_engine()
    monkeypatch.setattr("sys.stdin", io.StringIO(password + "\n"))
    code = manage.main(["create-admin", "--email", email, "--password-stdin"], engine=engine)
    assert code == 1 and hint in capsys.readouterr().err and users(engine) == []


def test_hai_lan_nhap_mat_khau_khong_khop(monkeypatch, capsys) -> None:
    engine = memory_engine()
    answers = iter(["mat-khau-quan-tri-1", "go-nham-roi-123"])
    monkeypatch.setattr(manage.getpass, "getpass", lambda prompt="": next(answers))
    assert manage.main(["create-admin", "--email", "a@example.com"], engine=engine) == 1
    assert "không khớp" in capsys.readouterr().err and users(engine) == []


def test_thu_hoi_admin_thi_dang_xuat_moi_phien_va_mat_quyen(capsys) -> None:
    client, engine = make_client([])
    manage.create_admin(engine, "admin@example.com", "mat-khau-quan-tri-1")
    admin = another_client(client)
    admin.post(
        "/auth/login", json={"email": "admin@example.com", "password": "mat-khau-quan-tri-1"}
    )
    assert admin.get("/admin/users").status_code == 200
    assert manage.main(["revoke-admin", "--email", "admin@example.com"], engine=engine) == 0
    with Session(engine) as db:
        assert list(db.scalars(select(AuthToken))) == []
    assert admin.get("/admin/users").status_code == 401
    assert manage.main(["revoke-admin", "--email", "khong-co@example.com"], engine=engine) == 1


def test_dat_lai_mat_khau_dang_xuat_moi_phien_va_giu_vai_tro(monkeypatch, capsys) -> None:
    client, engine = make_client([])
    browser = another_client(client)
    browser.post("/auth/register", json={"email": "thu@example.com", "password": "mat-khau-cu-123"})
    assert browser.get("/auth/me").status_code == 200
    monkeypatch.setattr("sys.stdin", io.StringIO("mat-khau-moi-456\n"))
    code = manage.main(
        ["reset-password", "--email", " THU@example.com ", "--password-stdin"], engine=engine
    )
    assert code == 0 and "đã đặt lại mật khẩu cho thu@example.com" in capsys.readouterr().out
    assert browser.get("/auth/me").status_code == 401  # phiên cũ bị đăng xuất
    login = another_client(client)
    old = {"email": "thu@example.com", "password": "mat-khau-cu-123"}
    new = {"email": "thu@example.com", "password": "mat-khau-moi-456"}
    assert login.post("/auth/login", json=old).status_code == 401
    r = login.post("/auth/login", json=new)
    assert r.status_code == 200 and r.json()["role"] == "user"  # không thành admin


def test_dat_lai_mat_khau_khong_mo_khoa_tai_khoan() -> None:
    client, engine = make_client([])
    another_client(client).post(
        "/auth/register", json={"email": "khoa@example.com", "password": "mat-khau-cu-123"}
    )
    with Session(engine) as db:
        user = db.scalar(select(User).where(User.email == "khoa@example.com"))
        user.is_active = False
        db.commit()
    manage.reset_password(engine, "khoa@example.com", "mat-khau-moi-456")
    r = another_client(client).post(
        "/auth/login", json={"email": "khoa@example.com", "password": "mat-khau-moi-456"}
    )
    assert r.status_code == 403


def test_dat_lai_mat_khau_sai_dau_vao(monkeypatch, capsys) -> None:
    engine = memory_engine()
    monkeypatch.setattr("sys.stdin", io.StringIO("ngan\n"))
    assert (
        manage.main(
            ["reset-password", "--email", "khong-co@example.com", "--password-stdin"], engine=engine
        )
        == 1
    )
    assert "không có tài khoản" in capsys.readouterr().err
    manage.create_admin(engine, "a@example.com", "mat-khau-dai-123")
    monkeypatch.setattr("sys.stdin", io.StringIO("ngan\n"))
    assert (
        manage.main(
            ["reset-password", "--email", "a@example.com", "--password-stdin"], engine=engine
        )
        == 1
    )
    assert capsys.readouterr().err.startswith("lỗi:")
