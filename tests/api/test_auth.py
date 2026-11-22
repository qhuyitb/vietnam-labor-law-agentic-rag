"""Tài khoản: đăng ký, đăng nhập, đăng xuất, hồ sơ, đổi mật khẩu, hết hạn phiên, chống dò mật khẩu."""

from __future__ import annotations

import hashlib
import unicodedata
from datetime import timedelta

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from tests.api.helpers import another_client, make_client

from lawrag.api import passwords
from lawrag.api.deps import utcnow
from lawrag.api.ratelimit import MemoryRateLimiter
from lawrag.storage.models import AuthToken, User

EMAIL = "Quang@Example.com"
PASSWORD = "mat-khau-dai-123"


def register(client, email=EMAIL, password=PASSWORD, **extra):
    return client.post("/auth/register", json={"email": email, "password": password, **extra})


def login(client, email=EMAIL, password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


def tokens(engine) -> list[AuthToken]:
    with Session(engine) as db:
        return list(db.scalars(select(AuthToken)))


def test_dang_ky_tao_tai_khoan_va_dang_nhap_luon() -> None:
    client, engine = make_client([])
    r = register(client, display_name="  Quang  ")
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "quang@example.com" and body["display_name"] == "Quang"
    assert "password" not in str(body)
    assert client.get("/auth/me").json()["email"] == "quang@example.com"
    with Session(engine) as db:
        [user] = db.scalars(select(User))
    assert user.password_hash.startswith("scrypt$") and PASSWORD not in user.password_hash


def test_cookie_phien_httponly_samesite_va_chi_luu_ban_bam_cua_token() -> None:
    client, engine = make_client([])
    r = register(client)
    cookie = r.headers["set-cookie"]
    assert "lawrag_session=" in cookie
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/" in cookie
    assert "Max-Age=1209600" in cookie and "Secure" not in cookie
    raw = client.cookies.get("lawrag_session")
    [row] = tokens(engine)
    assert row.token_hash == hashlib.sha256(raw.encode()).hexdigest() and raw != row.token_hash


def test_cookie_secure_khi_bat_cau_hinh() -> None:
    client, _ = make_client([], settings_overrides={"auth_cookie_secure": True})
    assert "Secure" in register(client).headers["set-cookie"]


def test_ten_hien_thi_mac_dinh_la_phan_truoc_dau_a() -> None:
    client, _ = make_client([])
    assert register(client).json()["display_name"] == "quang"


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "khong-phai-email", "password": PASSWORD},
        {"email": "a@b", "password": PASSWORD},
        {"email": "a@example.com", "password": "ngan"},
        {"email": "a@example.com", "password": "x" * 129},
        {"email": "a@example.com", "password": " " * 10},
        {"email": "a@example.com", "password": PASSWORD, "role": "admin"},
    ],
)
def test_dang_ky_sai_dau_vao_thi_422(payload) -> None:
    client, _ = make_client([])
    assert client.post("/auth/register", json=payload).status_code == 422


def test_dang_ky_trung_email_khong_phan_biet_hoa_thuong_thi_409() -> None:
    client, _ = make_client([])
    assert register(client).status_code == 201
    r = register(another_client(client), email="QUANG@example.COM")
    assert r.status_code == 409 and "đã được đăng ký" in r.json()["detail"]


def test_dang_nhap_dung_cap_cookie_moi_sai_thi_401_cung_thong_bao() -> None:
    client, engine = make_client([])
    register(client)
    other = another_client(client)
    r = login(other, email=" QUANG@example.com ")
    assert r.status_code == 200 and other.get("/auth/me").status_code == 200
    assert len(tokens(engine)) == 2  # mỗi thiết bị một phiên

    wrong_pw = login(another_client(client), password="sai-mat-khau-1")
    unknown = login(another_client(client), email="khong-co@example.com")
    assert wrong_pw.status_code == unknown.status_code == 401
    assert wrong_pw.json()["detail"] == unknown.json()["detail"]
    assert "set-cookie" not in wrong_pw.headers


def test_dang_xuat_xoa_token_trong_co_so_du_lieu_nen_cookie_cu_het_tac_dung() -> None:
    client, engine = make_client([])
    register(client)
    stolen = client.cookies.get("lawrag_session")
    r = client.post("/auth/logout")
    assert r.status_code == 204 and "Max-Age=0" in r.headers["set-cookie"]
    assert tokens(engine) == []
    attacker = another_client(client)
    attacker.cookies.set("lawrag_session", stolen)
    assert attacker.get("/auth/me").status_code == 401


def test_dang_xuat_khi_chua_dang_nhap_van_204() -> None:
    client, _ = make_client([])
    assert client.post("/auth/logout").status_code == 204


def test_chua_dang_nhap_hoac_cookie_gia_thi_401() -> None:
    client, _ = make_client([])
    r = client.get("/auth/me")
    assert r.status_code == 401 and r.json()["status"] == 401
    client.cookies.set("lawrag_session", "token-gia")
    assert client.get("/auth/me").status_code == 401


def test_phien_het_han_thi_401_va_duoc_don_khi_dang_nhap_lai() -> None:
    client, engine = make_client([])
    register(client)
    with Session(engine) as db:
        db.execute(update(AuthToken).values(expires_at=utcnow() - timedelta(minutes=1)))
        db.commit()
    assert client.get("/auth/me").status_code == 401
    assert login(client).status_code == 200
    assert len(tokens(engine)) == 1  # token hết hạn đã bị xóa


def test_cap_nhat_ten_hien_thi() -> None:
    client, _ = make_client([])
    register(client)
    r = client.patch("/auth/me", json={"display_name": " Nguyễn Văn Quang "})
    assert r.status_code == 200 and r.json()["display_name"] == "Nguyễn Văn Quang"
    assert client.get("/auth/me").json()["display_name"] == "Nguyễn Văn Quang"
    assert client.patch("/auth/me", json={"email": "x@y.zz"}).status_code == 422
    assert another_client(client).patch("/auth/me", json={"display_name": "x"}).status_code == 401


def test_doi_mat_khau_dang_xuat_cac_phien_khac_giu_phien_hien_tai() -> None:
    client, engine = make_client([])
    register(client)
    phone = another_client(client)
    login(phone)
    assert len(tokens(engine)) == 2

    r = client.post(
        "/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "mat-khau-moi-456"},
    )
    assert r.status_code == 204
    assert client.get("/auth/me").status_code == 200  # phiên hiện tại còn
    assert phone.get("/auth/me").status_code == 401  # phiên khác bị đăng xuất
    assert login(another_client(client)).status_code == 401  # mật khẩu cũ hết dùng
    assert login(another_client(client), password="mat-khau-moi-456").status_code == 200


def test_doi_mat_khau_sai_mat_khau_hien_tai_hoac_trung_mat_khau_cu_thi_400() -> None:
    client, _ = make_client([])
    register(client)
    wrong = client.post(
        "/auth/change-password",
        json={"current_password": "sai-mat-khau", "new_password": "mat-khau-moi-456"},
    )
    same = client.post(
        "/auth/change-password", json={"current_password": PASSWORD, "new_password": PASSWORD}
    )
    short = client.post(
        "/auth/change-password", json={"current_password": PASSWORD, "new_password": "ngan"}
    )
    assert (wrong.status_code, same.status_code, short.status_code) == (400, 400, 422)
    assert login(another_client(client)).status_code == 200  # mật khẩu vẫn như cũ


def test_chong_do_mat_khau_theo_ip_va_theo_email() -> None:
    client, _ = make_client([], auth_limiter=MemoryRateLimiter(3, 300, clock=lambda: 100.0))
    register(client)  # tốn một lượt "register" theo IP, không chung bộ đếm với đăng nhập
    codes = [login(another_client(client), password="sai-mat-khau").status_code for _ in range(5)]
    assert codes == [401, 401, 401, 429, 429]
    r = login(another_client(client), password="sai-mat-khau")
    assert r.headers["retry-after"] == "200" and r.json()["retry_after_s"] == 200
    # cả mật khẩu đúng cũng bị chặn trong cửa sổ đó
    assert login(another_client(client)).status_code == 429


def test_dang_ky_cung_bi_gioi_han_theo_ip() -> None:
    client, _ = make_client([], auth_limiter=MemoryRateLimiter(2, 300, clock=lambda: 0.0))
    codes = [
        register(another_client(client), email=f"u{i}@example.com").status_code for i in range(3)
    ]
    assert codes == [201, 201, 429]


# --- băm mật khẩu ---


def test_bam_mat_khau_moi_lan_mot_muoi_khac_va_verify_dung_sai() -> None:
    a, b = passwords.hash_password("mat-khau-1"), passwords.hash_password("mat-khau-1")
    assert a != b
    assert passwords.verify_password("mat-khau-1", a) and passwords.verify_password("mat-khau-1", b)
    assert not passwords.verify_password("mat-khau-2", a)


def test_verify_khong_nem_loi_voi_chuoi_luu_hong() -> None:
    for broken in ["", "abc", "scrypt$x$y$z$a$b", "bcrypt$1$2$3$a$b", "scrypt$16$8$1$%%%$%%%"]:
        assert passwords.verify_password("x", broken) is False


def test_chu_co_dau_go_kieu_nfc_hay_nfd_la_cung_mot_mat_khau() -> None:
    nfc = unicodedata.normalize("NFC", "Mật-khẩu-Việt-123")
    nfd = unicodedata.normalize("NFD", nfc)
    assert nfc != nfd and passwords.verify_password(nfd, passwords.hash_password(nfc))


def test_tham_so_that_la_scrypt_owasp_va_chuoi_luu_mang_tham_so() -> None:
    # fixture autouse đã hạ N trong test; ở đây đọc hằng số gốc từ mã nguồn
    import importlib.util

    spec = importlib.util.spec_from_file_location("passwords_real", passwords.__file__)
    real = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(real)
    assert (real.SCRYPT_N, real.SCRYPT_R, real.SCRYPT_P) == (2**15, 8, 3)
    stored = real.hash_password("mat-khau-that-1")
    assert stored.startswith("scrypt$32768$8$3$")
    assert real.verify_password("mat-khau-that-1", stored)
    # băm bằng tham số thật vẫn kiểm được khi tham số mặc định đã đổi (như fixture hạ N)
    assert passwords.verify_password("mat-khau-that-1", stored)


def test_dang_nhap_lai_tren_cung_trinh_duyet_thu_hoi_token_cu() -> None:
    client, engine = make_client([])
    register(client)
    old = client.cookies.get("lawrag_session")
    assert login(client).status_code == 200
    assert len(tokens(engine)) == 1  # token cũ trong cookie đã bị thu hồi, không nằm lại 14 ngày
    stale = another_client(client)
    stale.cookies.set("lawrag_session", old)
    assert stale.get("/auth/me").status_code == 401
    assert client.get("/auth/me").status_code == 200


def test_dang_ky_tai_khoan_khac_khi_dang_dang_nhap_thu_hoi_token_cu() -> None:
    client, engine = make_client([])
    register(client)
    register(client, email="khac@example.com")
    [row] = tokens(engine)
    assert client.get("/auth/me").json()["email"] == "khac@example.com"


def test_dang_nhap_sai_khong_dong_cham_toi_phien_dang_co() -> None:
    client, engine = make_client([])
    register(client)
    assert login(client, password="sai-mat-khau-1").status_code == 401
    assert client.get("/auth/me").status_code == 200 and len(tokens(engine)) == 1
