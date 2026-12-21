"""Xác minh email, quên và đặt lại mật khẩu, tên hiển thị không trùng, mail xác nhận góp ý.

Mail không gửi thật: `LogMailer` giữ lại các mail đã "gửi", test đọc link một lần từ nội dung mail.
"""

from __future__ import annotations

import re
from datetime import timedelta

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from tests.api.helpers import admin_client, another_client, make_client

from lawrag.api.auth import purge_pending
from lawrag.api.deps import utcnow
from lawrag.api.mailer import LogMailer, Mail
from lawrag.api.retention import purge_in_background
from lawrag.storage.models import EmailToken, User

PASSWORD = "mat-khau-dai-123"
NEW_PASSWORD = "mat-khau-moi-456"
EMAIL = "an@example.com"
WEB = "http://web.test"


def verifying_client(**settings):
    # Giãn cách gửi mail tắt sẵn để test gửi liên tiếp được; test giãn cách tự bật
    settings = {"email_resend_cooldown_s": 0, **settings}
    mailer = LogMailer()
    client, engine = make_client(
        [],
        mailer=mailer,
        settings_overrides={"auth_email_verification": True, "web_base_url": WEB, **settings},
    )
    return client, engine, mailer


def token_of(mail: Mail, path: str) -> str:
    match = re.search(re.escape(f"{WEB}{path}?token=") + r"([\w-]+)", mail.text)
    assert match, mail.text
    return match.group(1)


def register(client, email=EMAIL, name="", password=PASSWORD):
    return client.post(
        "/auth/register", json={"email": email, "password": password, "display_name": name}
    )


def login(client, email=EMAIL, password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


def verified_user(client, mailer, email=EMAIL, name=""):
    assert register(client, email, name).status_code == 201
    r = client.post(
        "/auth/verify-email", json={"token": token_of(mailer.sent[-1], "/verify-email")}
    )
    assert r.status_code == 200, r.text
    return r.json()


# --- xác minh email ---


def test_dang_ky_chua_dang_nhap_va_gui_mail_xac_minh() -> None:
    client, _, mailer = verifying_client()
    r = register(client, name="An")
    assert r.status_code == 201
    assert r.json()["email_verified"] is False
    assert "lawrag_session" not in r.cookies
    assert client.get("/auth/me").status_code == 401
    [mail] = mailer.sent
    assert mail.to == EMAIL and "Xác minh" in mail.subject
    assert token_of(mail, "/verify-email") in mail.html
    assert EMAIL in mail.html and "<em>Thông tin tài khoản:</em>" in mail.html
    assert re.search(r"- Ngày tạo: \d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}\n", mail.text)
    assert "chưa xác minh thì chưa đăng nhập được" in mail.text


def test_chua_xac_minh_thi_dang_nhap_bi_chan_co_ma_rieng() -> None:
    client, _, _ = verifying_client()
    register(client)
    r = login(client)
    assert r.status_code == 403 and r.json()["code"] == "email_unverified"
    # Sai mật khẩu vẫn là 401 chung: không lộ tài khoản nào chưa xác minh
    assert login(client, password="sai-mat-khau-1").status_code == 401


def test_bam_link_xac_minh_thi_dang_nhap_luon_link_chi_dung_mot_lan() -> None:
    client, _, mailer = verifying_client()
    register(client)
    token = token_of(mailer.sent[0], "/verify-email")
    r = client.post("/auth/verify-email", json={"token": token})
    assert r.status_code == 200 and r.json()["email_verified"] is True
    assert client.get("/auth/me").json()["email_verified"] is True
    r = another_client(client).post("/auth/verify-email", json={"token": token})
    assert r.status_code == 400 and r.json()["code"] == "token_invalid"
    assert login(another_client(client)).status_code == 200


def test_link_het_han_hoac_sai_thi_400() -> None:
    client, engine, mailer = verifying_client()
    register(client)
    token = token_of(mailer.sent[0], "/verify-email")
    with Session(engine) as db:
        db.execute(update(EmailToken).values(expires_at=utcnow() - timedelta(minutes=1)))
        db.commit()
    assert client.post("/auth/verify-email", json={"token": token}).status_code == 400
    assert client.post("/auth/verify-email", json={"token": "khong-co"}).status_code == 400


def test_gui_lai_mail_xac_minh_link_cu_het_dung_duoc() -> None:
    client, _, mailer = verifying_client()
    register(client)
    old = token_of(mailer.sent[0], "/verify-email")
    assert (
        client.post("/auth/resend-verification", json={"email": " AN@example.com "}).status_code
        == 204
    )
    assert len(mailer.sent) == 2
    assert client.post("/auth/verify-email", json={"token": old}).status_code == 400
    new = token_of(mailer.sent[1], "/verify-email")
    assert client.post("/auth/verify-email", json={"token": new}).status_code == 200


@pytest.mark.parametrize("path", ["/auth/resend-verification", "/auth/forgot-password"])
def test_email_khong_co_tai_khoan_van_204_khong_gui_mail(path) -> None:
    client, _, mailer = verifying_client()
    assert client.post(path, json={"email": "khong-ai@example.com"}).status_code == 204
    assert mailer.sent == []


def test_da_xac_minh_thi_gui_lai_khong_gui_mail() -> None:
    client, _, mailer = verifying_client()
    verified_user(client, mailer)
    assert client.post("/auth/resend-verification", json={"email": EMAIL}).status_code == 204
    assert len(mailer.sent) == 1


def test_may_chu_mail_loi_van_dang_ky_duoc() -> None:
    class Broken(LogMailer):
        def send(self, mail: Mail) -> None:
            raise OSError("SMTP down")

    client, _ = make_client(
        [], mailer=Broken(), settings_overrides={"auth_email_verification": True}
    )
    assert register(client).status_code == 201


# --- giãn cách giữa hai mail ---


def _age_links(engine, seconds: int) -> None:
    """Lùi hạn của link, như thể mail được gửi sớm hơn `seconds` giây."""
    with Session(engine) as db:
        for row in db.scalars(select(EmailToken)):
            row.expires_at -= timedelta(seconds=seconds)
        db.commit()


def test_gui_lai_trong_60_giay_khong_gui_them_link_cu_van_dung_duoc() -> None:
    client, engine, mailer = verifying_client(email_resend_cooldown_s=60)
    register(client)
    for _ in range(3):
        assert client.post("/auth/resend-verification", json={"email": EMAIL}).status_code == 204
    assert len(mailer.sent) == 1
    _age_links(engine, 61)
    client.post("/auth/resend-verification", json={"email": EMAIL})
    assert len(mailer.sent) == 2
    token = token_of(mailer.sent[1], "/verify-email")
    client.post("/auth/resend-verification", json={"email": EMAIL})
    assert client.post("/auth/verify-email", json={"token": token}).status_code == 200


def test_dang_ky_lai_trong_60_giay_thi_429() -> None:
    client, engine, mailer = verifying_client(email_resend_cooldown_s=60)
    register(client)
    r = register(client, password=NEW_PASSWORD)
    assert r.json()["code"] == "mail_cooldown"
    assert r.status_code == 429 and 0 < r.json()["retry_after_s"] <= 60
    assert len(mailer.sent) == 1
    # Email khác không bị ảnh hưởng
    assert register(client, "b@example.com").status_code == 201
    _age_links(engine, 61)
    assert register(client, password=NEW_PASSWORD).status_code == 201


def test_quen_mat_khau_gian_cach_rieng_voi_mail_xac_minh() -> None:
    client, _, mailer = verifying_client(email_resend_cooldown_s=60)
    register(client)
    for _ in range(2):
        assert client.post("/auth/forgot-password", json={"email": EMAIL}).status_code == 204
    assert ["Xác minh" in m.subject for m in mailer.sent] == [True, False]


# --- đăng ký tạm (chưa xác minh) ---


def test_dang_ky_lai_khi_chua_xac_minh_thi_ghi_de() -> None:
    client, engine, mailer = verifying_client()
    register(client, name="An")
    old = token_of(mailer.sent[0], "/verify-email")
    # Giữ được đúng tên cũ của mình, mật khẩu theo lần sau cùng
    assert register(client, name="An", password=NEW_PASSWORD).status_code == 201
    assert client.post("/auth/verify-email", json={"token": old}).status_code == 400
    new = token_of(mailer.sent[1], "/verify-email")
    assert client.post("/auth/verify-email", json={"token": new}).status_code == 200
    assert login(another_client(client)).status_code == 401
    assert login(another_client(client), password=NEW_PASSWORD).status_code == 200
    with Session(engine) as db:
        assert len(db.scalars(select(User)).all()) == 1


def test_da_xac_minh_thi_dang_ky_lai_bi_chan() -> None:
    client, _, mailer = verifying_client()
    verified_user(client, mailer)
    r = register(another_client(client), password=NEW_PASSWORD)
    assert r.status_code == 409 and r.json()["code"] == "email_taken"
    assert login(another_client(client)).status_code == 200


@pytest.mark.parametrize(
    "values", [{"is_active": False}, {"last_login_at": utcnow()}, {"role": "admin"}]
)
def test_khoa_tung_dang_nhap_hay_admin_khong_phai_dang_ky_tam(values) -> None:
    client, engine, _ = verifying_client()
    register(client)
    with Session(engine) as db:
        db.execute(update(User).values(created_at=utcnow() - timedelta(days=9), **values))
        db.execute(update(EmailToken).values(expires_at=utcnow() - timedelta(days=8)))
        db.commit()
    assert register(client, password=NEW_PASSWORD).json()["code"] == "email_taken"
    with Session(engine) as db:
        assert purge_pending(db, 24) == 0


def test_dang_ky_lai_ten_trung_thi_dang_ky_tam_cu_con_nguyen() -> None:
    client, _, mailer = verifying_client()
    register(client, "b@example.com", "Bình")
    register(client, name="An")
    token = token_of(mailer.sent[-1], "/verify-email")
    assert register(client, name="Bình").json()["code"] == "name_taken"
    assert client.post("/auth/verify-email", json={"token": token}).status_code == 200


def test_qua_han_khong_xac_minh_thi_tra_lai_ten() -> None:
    client, engine, _ = verifying_client()
    register(client, name="An")
    with Session(engine) as db:
        db.execute(update(User).values(created_at=utcnow() - timedelta(hours=25)))
        db.commit()
    # Vừa gửi lại mail nên link còn hạn: chưa xóa
    assert register(client, "b@example.com", "An").json()["code"] == "name_taken"
    with Session(engine) as db:
        db.execute(update(EmailToken).values(expires_at=utcnow() - timedelta(minutes=1)))
        db.commit()
    assert register(client, "b@example.com", "An").status_code == 201
    with Session(engine) as db:
        assert db.scalars(select(User.email)).all() == ["b@example.com"]


def test_khoi_dong_xoa_dang_ky_tam_qua_han() -> None:
    client, engine, _ = verifying_client()
    register(client)
    with Session(engine) as db:
        db.execute(update(User).values(created_at=utcnow() - timedelta(hours=25)))
        db.execute(update(EmailToken).values(expires_at=utcnow() - timedelta(minutes=1)))
        db.commit()
    purge_in_background(engine, None, days=90, pending_ttl_hours=24).join()
    with Session(engine) as db:
        assert db.scalars(select(User)).all() == []


def test_trang_quan_tri_khong_ke_dang_ky_tam() -> None:
    client, engine, mailer = verifying_client()
    verified_user(client, mailer, "b@example.com")
    register(another_client(client))
    page = admin_client(client, engine).get("/admin/users").json()
    assert page["total"] == 2
    assert {u["email"] for u in page["items"]} == {"b@example.com", "admin@example.com"}


# --- quên và đặt lại mật khẩu ---


def test_quen_mat_khau_dat_lai_dang_xuat_moi_phien() -> None:
    client, _, mailer = verifying_client()
    verified_user(client, mailer)
    other = another_client(client)
    assert login(other).status_code == 200
    assert other.post("/auth/forgot-password", json={"email": EMAIL}).status_code == 204
    mail = mailer.sent[-1]
    assert "Đặt lại mật khẩu" in mail.subject
    token = token_of(mail, "/reset-password")
    r = other.post("/auth/reset-password", json={"token": token, "new_password": NEW_PASSWORD})
    assert r.status_code == 204
    # Mọi phiên cũ bị đăng xuất
    assert client.get("/auth/me").status_code == 401
    assert login(another_client(client)).status_code == 401
    assert login(another_client(client), password=NEW_PASSWORD).status_code == 200
    # Link chỉ dùng một lần
    r = other.post("/auth/reset-password", json={"token": token, "new_password": "khac-nua-789"})
    assert r.status_code == 400


def test_dat_lai_mat_khau_cung_xac_minh_email() -> None:
    client, _, mailer = verifying_client()
    register(client)
    client.post("/auth/forgot-password", json={"email": EMAIL})
    token = token_of(mailer.sent[-1], "/reset-password")
    client.post("/auth/reset-password", json={"token": token, "new_password": NEW_PASSWORD})
    assert login(client, password=NEW_PASSWORD).status_code == 200


def test_tai_khoan_bi_khoa_khong_nhan_link_dat_lai() -> None:
    client, engine, mailer = verifying_client()
    verified_user(client, mailer)
    with Session(engine) as db:
        db.execute(update(User).values(is_active=False))
        db.commit()
    client.post("/auth/forgot-password", json={"email": EMAIL})
    assert len(mailer.sent) == 1


def test_link_xac_minh_khong_dung_de_dat_lai_mat_khau() -> None:
    client, _, mailer = verifying_client()
    register(client)
    token = token_of(mailer.sent[0], "/verify-email")
    r = client.post("/auth/reset-password", json={"token": token, "new_password": NEW_PASSWORD})
    assert r.status_code == 400


def test_bang_chi_giu_ban_bam_cua_link() -> None:
    client, engine, mailer = verifying_client()
    register(client)
    token = token_of(mailer.sent[0], "/verify-email")
    with Session(engine) as db:
        stored = db.scalars(select(EmailToken.token_hash)).all()
    assert stored and token not in stored


# --- email và tên hiển thị ---


@pytest.mark.parametrize(
    "email", ["qhuy@gmai.c", "a..b@example.com", ".a@example.com", "a@example", "a b@example.com"]
)
def test_email_sai_dang_thi_422(email) -> None:
    client, _, _ = verifying_client()
    assert register(client, email=email).status_code == 422


@pytest.mark.parametrize(
    "email",
    [
        "a@gmail.co",
        "a@gmail.xom",
        "A@Gmail.Con",
        "a@gmail.com.vn",
        "a@gmai.com",
        "a@gmial.com",
        "a@yahoo.co",
        "a@congty.xom",
    ],
)
def test_ten_mien_go_nham_thi_422(email) -> None:
    client, _, mailer = verifying_client()
    assert register(client, email=email).status_code == 422
    assert mailer.sent == []


@pytest.mark.parametrize(
    "email",
    [
        "a@gmail.com",
        "A@Gmail.COM",
        "a@congty.co",
        "a@yahoo.com.vn",
        "a@hotmail.co.uk",
        "a@outlook.fr",
        "a@stu.ptit.edu.vn",
    ],
)
def test_ten_mien_that_van_dang_ky_duoc(email) -> None:
    client, _, _ = verifying_client()
    assert register(client, email=email).status_code == 201


def test_ten_trung_khong_phan_biet_hoa_thuong_khoang_trang() -> None:
    client, _, _ = verifying_client()
    assert register(client, "a@example.com", "Đức Anh").status_code == 201
    for name in ("đức anh", "ĐỨC   ANH", " Đức Anh "):
        r = register(client, "b@example.com", name)
        assert r.status_code == 409 and r.json()["code"] == "name_taken", name


def test_khong_nhap_ten_thi_lay_theo_email_them_so_neu_trung() -> None:
    client, _, _ = verifying_client()
    assert register(client, "an@a.com").json()["display_name"] == "an"
    assert register(client, "an@b.com").json()["display_name"] == "an2"


def test_doi_ten_trung_nguoi_khac_thi_409_doi_hoa_thuong_cua_minh_duoc() -> None:
    client, _, mailer = verifying_client()
    verified_user(another_client(client), mailer, "b@example.com", "Bình")
    verified_user(client, mailer, EMAIL, "An")
    r = client.patch("/auth/me", json={"display_name": "bình"})
    assert r.status_code == 409 and r.json()["code"] == "name_taken"
    assert client.patch("/auth/me", json={"display_name": "AN"}).json()["display_name"] == "AN"


# --- mail xác nhận góp ý ---


def test_tai_khoan_gui_gop_y_nhan_mail_khach_thi_khong() -> None:
    client, _, mailer = verifying_client()
    verified_user(client, mailer, name="An <b>")
    body = {"kind": "bug", "content": "Trang tra cứu báo lỗi <script>"}
    assert client.post("/feedback/site", json=body).status_code == 201
    mail = mailer.sent[-1]
    assert mail.to == EMAIL and "Báo lỗi" in mail.subject
    assert "<script>" not in mail.html and "&lt;script&gt;" in mail.html
    assert "An &lt;b&gt;" in mail.html
    sent = len(mailer.sent)
    guest = another_client(client)
    r = guest.post("/feedback/site", json={**body, "email": "khach@example.com"})
    assert r.status_code == 201 and len(mailer.sent) == sent
