"""Các lỗi tìm được khi rà nghiệp vụ quản trị: xử lý hàng đợi leo thang (A1, A2), tìm kiếm có ký tự
đại diện (A3), nhật ký thao tác (A6), gộp câu leo thang trùng (A7)."""

from __future__ import annotations

import io
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.api.helpers import admin_client, another_client, make_client
from tests.api.test_admin_documents import LAW, seed

from lawrag.agent.nodes.escalation import question_key, record_escalation
from lawrag.api import manage
from lawrag.storage.models import AdminAction, Escalation

PASSWORD = "mat-khau-dai-123"


def register(client, email: str) -> None:
    r = another_client(client).post("/auth/register", json={"email": email, "password": PASSWORD})
    assert r.status_code == 201


def add_escalation(engine, question="Câu khó", reason="retrieval_miss") -> int:
    with Session(engine) as db:
        row = Escalation(question=question, reason=reason, question_key=question_key(question))
        db.add(row)
        db.commit()
        return row.id


def actions(engine) -> list[AdminAction]:
    with Session(engine) as db:
        return list(db.scalars(select(AdminAction).order_by(AdminAction.id)))


# --- A1, A2: xử lý hàng đợi leo thang ---


def test_danh_dau_da_xu_ly_va_mo_lai_cau_leo_thang() -> None:
    client, engine = make_client([])
    eid = add_escalation(engine)
    admin = admin_client(client, engine)
    assert admin.get("/admin/corpus-status").json()["open_escalations"] == 1

    r = admin.patch(
        f"/admin/escalations/{eid}", json={"resolved": True, "note": " đã nạp NĐ 12/2022 "}
    )
    body = r.json()
    assert r.status_code == 200 and body["resolved"] is True
    assert body["resolution_note"] == "đã nạp NĐ 12/2022" and body["resolved_at"]
    assert admin.get("/admin/corpus-status").json()["open_escalations"] == 0
    assert admin.get("/admin/escalations?resolved=false").json()["total"] == 0
    assert admin.get("/admin/escalations?resolved=true").json()["total"] == 1

    r = admin.patch(f"/admin/escalations/{eid}", json={"resolved": False})
    assert r.json()["resolved"] is False and r.json()["resolution_note"] is None
    assert admin.get("/admin/corpus-status").json()["open_escalations"] == 1
    assert [a.action for a in actions(engine)][-2:] == ["escalation.resolve", "escalation.reopen"]


def test_danh_sach_leo_thang_tra_du_chi_tiet_de_hien_tren_giao_dien() -> None:
    client, engine = make_client([])
    add_escalation(engine)
    admin = admin_client(client, engine)
    [item] = admin.get("/admin/escalations").json()["items"]
    for key in ("retrieved_context", "tool_trace", "occurrences", "last_seen_at", "resolved_at"):
        assert key in item
    assert item["occurrences"] == 1


def test_xu_ly_leo_thang_kiem_dau_vao_va_quyen() -> None:
    client, engine = make_client([])
    eid = add_escalation(engine)
    admin = admin_client(client, engine)
    assert admin.patch("/admin/escalations/999", json={"resolved": True}).status_code == 404
    long_note = {"resolved": True, "note": "x" * 1001}
    assert admin.patch(f"/admin/escalations/{eid}", json=long_note).status_code == 422
    assert admin.patch(f"/admin/escalations/{eid}", json={}).status_code == 422
    register(client, "thuong@example.com")
    user = another_client(client)
    user.post("/auth/login", json={"email": "thuong@example.com", "password": PASSWORD})
    assert user.patch(f"/admin/escalations/{eid}", json={"resolved": True}).status_code == 403


# --- A3: tìm kiếm có % và _ ---


def test_tim_nguoi_dung_co_ky_tu_dai_dien_chi_ra_dung_chuoi() -> None:
    client, engine = make_client([])
    for email in ("an@example.com", "binh_le@example.com", "chi@example.com"):
        register(client, email)
    admin = admin_client(client, engine)
    found = admin.get("/admin/users?q=_").json()["items"]
    assert [u["email"] for u in found] == ["binh_le@example.com"]
    assert admin.get("/admin/users?q=%25").json()["total"] == 0
    assert admin.get("/admin/users?q=AN@").json()["total"] == 1  # vẫn không phân biệt hoa thường


def test_tim_van_ban_co_ky_tu_dai_dien_chi_ra_dung_chuoi() -> None:
    client, engine = make_client([])
    seed(engine)
    admin = admin_client(client, engine)
    assert admin.get("/admin/documents?q=%25").json()["total"] == 0
    assert admin.get("/admin/documents?q=_").json()["total"] == 0
    assert admin.get("/admin/documents?q=45/2019").json()["total"] == 1
    # API công khai cũng vậy
    assert client.get("/public/documents?q=%25").json()["total"] == 0
    assert client.get("/public/documents?q=45/2019").json()["total"] == 1


# --- A6: nhật ký thao tác ---


def test_khoa_mo_khoa_ghi_nhat_ky_giu_duoc_ly_do_cu() -> None:
    client, engine = make_client([])
    register(client, "an@example.com")
    admin = admin_client(client, engine)
    uid = admin.get("/admin/users?q=an@").json()["items"][0]["id"]
    admin.post(f"/admin/users/{uid}/lock", json={"reason": "spam"})
    admin.post(f"/admin/users/{uid}/lock", json={"reason": "lần hai"})  # đã khóa: không ghi thêm
    admin.post(f"/admin/users/{uid}/unlock")

    page = admin.get(f"/admin/actions?target_type=user&target_id={uid}").json()
    assert [i["action"] for i in page["items"]] == ["user.unlock", "user.lock"]
    unlock, lock = page["items"]
    assert lock["detail"] == "spam" and lock["target_label"] == "an@example.com"
    assert lock["admin_email"] == "admin@example.com"
    assert "lý do: spam" in unlock["detail"]  # lý do cũ còn trong nhật ký dù tài khoản đã xóa


def test_ngung_dung_va_dung_lai_van_ban_ghi_nhat_ky() -> None:
    client, engine = make_client([])
    seed(engine)
    admin = admin_client(client, engine)
    admin.post(f"/admin/documents/{LAW}/disable", json={"reason": "dữ liệu lỗi"})
    admin.post(f"/admin/documents/{LAW}/enable")
    admin.post(f"/admin/documents/{LAW}/enable")  # đang dùng: không ghi thêm
    page = admin.get("/admin/actions?target_type=document").json()
    assert [i["action"] for i in page["items"]] == ["document.enable", "document.disable"]
    assert page["items"][0]["detail"] == "lý do ngừng trước đó: dữ liệu lỗi"
    assert page["items"][1]["target_label"] == "45/2019/QH14"


def test_lenh_tren_may_cung_ghi_nhat_ky(monkeypatch) -> None:
    client, engine = make_client([])
    register(client, "thu@example.com")
    manage.create_admin(engine, "thu@example.com")
    manage.revoke_admin(engine, "thu@example.com")
    monkeypatch.setattr("sys.stdin", io.StringIO("mat-khau-moi-456\n"))
    manage.main(["reset-password", "--email", "thu@example.com", "--password-stdin"], engine=engine)
    logged = [(a.action, a.admin_id, a.detail) for a in actions(engine)]
    assert logged == [
        ("user.grant_admin", None, "lệnh trên máy"),
        ("user.revoke_admin", None, "lệnh trên máy"),
        ("user.reset_password", None, "lệnh trên máy"),
    ]


def test_nhat_ky_chi_admin_xem_duoc() -> None:
    client, _ = make_client([])
    assert client.get("/admin/actions").status_code == 401


# --- A7: gộp câu leo thang trùng ---


def escalate(engine, question: str, reason: str = "retrieval_miss") -> None:
    state = {
        "question": question,
        "escalation_reason": reason,
        "context": [],
        "tool_trace": [],
        "missing_docs": [],
    }
    assert record_escalation(state, SimpleNamespace(escalation_engine=engine)) == {}


def test_cung_cau_hoi_cung_ly_do_chua_xu_ly_thi_gop() -> None:
    _, engine = make_client([])
    escalate(engine, "Lương  làm thêm giờ?")
    escalate(engine, "lương làm thêm giờ?")  # khác khoảng trắng, hoa thường: vẫn là một câu
    escalate(engine, "Lương làm thêm giờ?", reason="missing_document")  # khác lý do: dòng riêng
    with Session(engine) as db:
        rows = list(db.scalars(select(Escalation).order_by(Escalation.id)))
    assert [(r.reason, r.occurrences) for r in rows] == [
        ("retrieval_miss", 2),
        ("missing_document", 1),
    ]
    assert rows[0].last_seen_at >= rows[0].created_at


def test_cau_da_xu_ly_ma_lai_that_bai_thi_mo_dong_moi() -> None:
    _, engine = make_client([])
    escalate(engine, "Câu khó")
    with Session(engine) as db:
        row = db.scalar(select(Escalation))
        row.resolved = True
        db.commit()
    escalate(engine, "Câu khó")
    with Session(engine) as db:
        rows = list(db.scalars(select(Escalation).order_by(Escalation.id)))
    assert [(r.resolved, r.occurrences) for r in rows] == [(True, 1), (False, 1)]


# --- B4 (review #132): hàng đợi sắp theo lần gặp gần nhất ---


def test_cau_trung_vua_gap_lai_noi_len_dau_hang_doi() -> None:
    """Kịch bản của review: hỏi A, hỏi B, hỏi lại A. A vừa gặp lại (2 lần) phải đứng trước B."""
    client, engine = make_client([])
    escalate(engine, "Câu A về lương tối thiểu?")
    escalate(engine, "Câu B về bảo hiểm?")
    escalate(engine, "Câu A về lương tối thiểu?")
    admin = admin_client(client, engine)

    def order(query: str = "") -> list[tuple[str, int]]:
        items = admin.get(f"/admin/escalations{query}").json()["items"]
        return [(i["question"], i["occurrences"]) for i in items]

    a, b = ("Câu A về lương tối thiểu?", 2), ("Câu B về bảo hiểm?", 1)
    assert order() == [a, b]
    assert order("?sort=occurrences") == [a, b]
    assert order("?sort=created") == [b, a]  # B được ghi nhận sau A
    assert admin.get("/admin/escalations?sort=khac").status_code == 422

    csv_text = admin.get("/admin/escalations?format=csv").text
    assert csv_text.index("Câu A") < csv_text.index("Câu B")  # CSV cùng thứ tự với bảng


def test_dong_cu_chua_co_last_seen_van_sap_theo_ngay_tao() -> None:
    client, engine = make_client([])
    old = add_escalation(engine, "Câu cũ")  # dòng tạo trước khi có cột last_seen_at: để trống
    escalate(engine, "Câu mới")
    with Session(engine) as db:
        assert db.get(Escalation, old).last_seen_at is None
    items = admin_client(client, engine).get("/admin/escalations").json()["items"]
    assert [i["question"] for i in items] == ["Câu mới", "Câu cũ"]
