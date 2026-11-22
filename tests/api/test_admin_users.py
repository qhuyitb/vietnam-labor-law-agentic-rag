"""Quản lý người dùng (AD03): danh sách, tìm, lọc, khóa, mở khóa."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.agent.test_agent_graph import happy
from tests.api.helpers import admin_client, another_client, make_client

from lawrag.storage.models import AuthToken, User

PASSWORD = "mat-khau-dai-123"


def sign_up(client, email):
    browser = another_client(client)
    r = browser.post("/auth/register", json={"email": email, "password": PASSWORD})
    assert r.status_code == 201
    return browser, r.json()["id"]


def tokens_of(engine, user_id) -> int:
    with Session(engine) as db:
        return len(list(db.scalars(select(AuthToken).where(AuthToken.user_id == user_id))))


def test_danh_sach_tai_khoan_moi_nhat_truoc_co_vai_tro_va_so_hoi_thoai() -> None:
    client, engine = make_client(happy())
    alice, _ = sign_up(client, "alice@example.com")
    alice.post("/invoke", json={"question": "Lương tối thiểu?"})
    sign_up(client, "bob@example.com")
    admin = admin_client(client, engine)
    body = admin.get("/admin/users").json()
    assert body["total"] == 3
    emails = [u["email"] for u in body["items"]]
    assert emails == ["admin@example.com", "bob@example.com", "alice@example.com"]
    by_email = {u["email"]: u for u in body["items"]}
    assert by_email["admin@example.com"]["role"] == "admin"
    assert by_email["alice@example.com"]["conversations"] == 1
    assert by_email["bob@example.com"]["conversations"] == 0
    assert by_email["alice@example.com"]["last_login_at"] is not None
    assert "password" not in str(body) and "password_hash" not in str(body)


def test_tim_loc_va_phan_trang() -> None:
    client, engine = make_client([])
    for i in range(3):
        sign_up(client, f"nv{i}@congty.vn")
    sign_up(client, "khac@example.com")
    admin = admin_client(client, engine)
    assert admin.get("/admin/users?q=CONGTY").json()["total"] == 3
    assert admin.get("/admin/users?role=admin").json()["total"] == 1
    page = admin.get("/admin/users?q=congty&page=2&page_size=2").json()
    assert page["total"] == 3 and len(page["items"]) == 1
    assert admin.get("/admin/users?status=khac").status_code == 422


def test_khoa_tai_khoan_dang_xuat_moi_thiet_bi_va_khong_dang_nhap_lai_duoc() -> None:
    client, engine = make_client([])
    alice, alice_id = sign_up(client, "alice@example.com")
    phone = another_client(client)
    phone.post("/auth/login", json={"email": "alice@example.com", "password": PASSWORD})
    assert tokens_of(engine, alice_id) == 2
    admin = admin_client(client, engine)

    r = admin.post(f"/admin/users/{alice_id}/lock", json={"reason": "  spam câu hỏi  "})
    assert r.status_code == 200
    body = r.json()
    assert body["is_active"] is False and body["lock_reason"] == "spam câu hỏi"
    assert body["locked_at"] is not None
    assert tokens_of(engine, alice_id) == 0
    assert alice.get("/auth/me").status_code == 401 and phone.get("/auth/me").status_code == 401
    r = another_client(client).post(
        "/auth/login", json={"email": "alice@example.com", "password": PASSWORD}
    )
    assert r.status_code == 403 and "bị khóa" in r.json()["detail"]
    # sai mật khẩu thì vẫn chỉ là "sai", không lộ ra tài khoản đang bị khóa
    r = another_client(client).post(
        "/auth/login", json={"email": "alice@example.com", "password": "sai-mat-khau-1"}
    )
    assert r.status_code == 401
    assert admin.get("/admin/users?status=locked").json()["total"] == 1
    with Session(engine) as db:
        row = db.get(User, alice_id)
        admin_id = db.scalar(select(User.id).where(User.email == "admin@example.com"))
    assert row.locked_by == admin_id


def test_khoa_lan_hai_giu_nguyen_lan_khoa_dau() -> None:
    client, engine = make_client([])
    _, uid = sign_up(client, "alice@example.com")
    admin = admin_client(client, engine)
    first = admin.post(f"/admin/users/{uid}/lock", json={"reason": "lần đầu"}).json()
    again = admin.post(f"/admin/users/{uid}/lock", json={"reason": "lần hai"}).json()
    assert again["lock_reason"] == "lần đầu" and again["locked_at"] == first["locked_at"]


def test_mo_khoa_thi_dang_nhap_lai_duoc_bang_mat_khau_cu() -> None:
    client, engine = make_client([])
    _, uid = sign_up(client, "alice@example.com")
    admin = admin_client(client, engine)
    admin.post(f"/admin/users/{uid}/lock")
    r = admin.post(f"/admin/users/{uid}/unlock")
    assert r.status_code == 200
    body = r.json()
    assert body["is_active"] is True and body["locked_at"] is None and body["lock_reason"] is None
    r = another_client(client).post(
        "/auth/login", json={"email": "alice@example.com", "password": PASSWORD}
    )
    assert r.status_code == 200


def test_khoa_khong_can_body() -> None:
    client, engine = make_client([])
    _, uid = sign_up(client, "alice@example.com")
    r = admin_client(client, engine).post(f"/admin/users/{uid}/lock")
    assert r.status_code == 200 and r.json()["lock_reason"] is None


def test_khong_tu_khoa_minh_khong_khoa_admin_khac_va_404() -> None:
    client, engine = make_client([])
    admin = admin_client(client, engine)
    other_admin = admin_client(client, engine, email="admin2@example.com")
    my_id = admin.get("/auth/me").json()["id"]
    other_id = other_admin.get("/auth/me").json()["id"]
    r = admin.post(f"/admin/users/{my_id}/lock")
    assert r.status_code == 400 and "của mình" in r.json()["detail"]
    r = admin.post(f"/admin/users/{other_id}/lock")
    assert r.status_code == 400 and "quản trị" in r.json()["detail"]
    assert admin.post("/admin/users/99999/lock").status_code == 404
    assert admin.post("/admin/users/99999/unlock").status_code == 404


def test_tai_khoan_thuong_khong_khoa_duoc_ai() -> None:
    client, engine = make_client([])
    _, alice_id = sign_up(client, "alice@example.com")
    bob, _ = sign_up(client, "bob@example.com")
    assert bob.post(f"/admin/users/{alice_id}/lock").status_code == 403
    assert bob.get("/admin/users").status_code == 403
