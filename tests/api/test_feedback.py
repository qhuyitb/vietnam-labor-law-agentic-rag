"""Đánh giá câu trả lời, góp ý chung và phần quản trị của chúng."""

from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.agent.test_agent_graph import MIN_WAGE, happy
from tests.api.helpers import admin_client, another_client, make_client

from lawrag.api.ratelimit import MemoryRateLimiter
from lawrag.storage.models import AnswerFeedback, QueryLog

PASSWORD = "mat-khau-dai-123"


def sign_up(client, email="a@example.com"):
    r = client.post("/auth/register", json={"email": email, "password": PASSWORD})
    assert r.status_code == 201
    return client


def ask(client, session_id=None):
    body = {"question": MIN_WAGE, **({"session_id": session_id} if session_id else {})}
    r = client.post("/invoke", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def rate(client, answer, rating="down", **extra):
    body = {"answer_id": answer["answer_id"], "session_id": answer["session_id"], "rating": rating}
    return client.post("/feedback/answers", json={**body, **extra})


def test_cau_tra_loi_co_answer_id_va_nhat_ky_luu_cau_tra_loi() -> None:
    client, engine = make_client(happy())
    answer = ask(client)
    assert isinstance(answer["answer_id"], int)
    with Session(engine) as db:
        log = db.get(QueryLog, answer["answer_id"])
        stored = json.loads(log.answer)
    assert stored["final_answer"] == answer["final_answer"]
    assert stored["citations"][0]["passage_id"] == "183939:3"


def test_khach_danh_gia_roi_sua_danh_gia() -> None:
    client, engine = make_client(happy())
    answer = ask(client)
    r = rate(client, answer, reasons=["wrong_citation", "outdated", "outdated"], comment="  sai  ")
    assert r.status_code == 200
    body = r.json()
    assert body["rating"] == "down" and body["answer_id"] == answer["answer_id"]
    assert body["reasons"] == ["outdated", "wrong_citation"] and body["comment"] == "sai"

    # gửi lại là sửa, không tạo dòng mới; "hữu ích" bỏ lý do
    r = rate(client, answer, rating="up", reasons=["outdated"])
    assert r.status_code == 200 and r.json()["reasons"] == []
    with Session(engine) as db:
        [row] = db.scalars(select(AnswerFeedback)).all()
    assert row.rating == "up" and row.user_id is None


def test_bo_danh_gia() -> None:
    client, engine = make_client(happy())
    answer = ask(client)
    rate(client, answer)
    url = f"/feedback/answers/{answer['answer_id']}?session_id={answer['session_id']}"
    assert client.delete(url).status_code == 204
    assert client.delete(url).status_code == 204  # chưa có đánh giá cũng 204
    with Session(engine) as db:
        assert db.scalars(select(AnswerFeedback)).all() == []


def test_dau_vao_sai_bi_tu_choi() -> None:
    client, _ = make_client(happy())
    answer = ask(client)
    assert rate(client, answer, rating="meh").status_code == 422
    assert rate(client, answer, reasons=["khong-co"]).status_code == 422
    assert rate(client, answer, comment="x" * 1001).status_code == 422
    assert rate(client, answer, extra=1).status_code == 422


def test_khong_danh_gia_duoc_cau_tra_loi_cua_nguoi_khac() -> None:
    alice, _ = make_client([*happy(), *happy()])
    sign_up(alice, "alice@example.com")
    mine = ask(alice)
    guest = another_client(alice)
    bob = sign_up(another_client(alice), "bob@example.com")
    # biết cả session_id vẫn không đánh giá được hội thoại của tài khoản khác
    for who in (guest, bob):
        assert rate(who, mine).status_code == 404
    # session_id không khớp câu trả lời
    other = ask(guest)
    assert rate(guest, {**other, "session_id": mine["session_id"]}).status_code == 404
    assert rate(guest, {**mine, "session_id": other["session_id"]}).status_code == 404
    assert rate(guest, {**other, "answer_id": 999}).status_code == 404
    assert rate(alice, mine).status_code == 200


def test_hoi_thoai_hien_lai_danh_gia_va_xoa_hoi_thoai_tach_danh_gia() -> None:
    client, engine = make_client(happy())
    sign_up(client)
    answer = ask(client)
    rate(client, answer, reasons=["incomplete"])
    detail = client.get(f"/conversations/{answer['session_id']}").json()
    user_msg, bot_msg = detail["messages"]
    assert user_msg["feedback"] is None
    assert bot_msg["answer"]["answer_id"] == answer["answer_id"]
    assert bot_msg["feedback"]["rating"] == "down"
    assert bot_msg["feedback"]["reasons"] == ["incomplete"]

    assert client.delete(f"/conversations/{answer['session_id']}").status_code == 204
    with Session(engine) as db:
        [row] = db.scalars(select(AnswerFeedback)).all()
    assert row.user_id is None  # còn làm số liệu, không lần ra tài khoản
    # câu trả lời của hội thoại đã xóa không đánh giá được nữa
    assert rate(client, answer).status_code == 404


def test_gop_y_chung() -> None:
    client, _ = make_client()
    r = client.post(
        "/feedback/site",
        json={"kind": "missing_document", "content": "  Thiếu Nghị định 12/2022  ", "email": ""},
    )
    assert r.status_code == 201 and isinstance(r.json()["id"], int)
    for bad in (
        {"kind": "bug", "content": "ngắn"},
        {"kind": "khac", "content": "nội dung đủ dài"},
        {"kind": "bug", "content": "nội dung đủ dài", "email": "khong-phai-email"},
        {"kind": "bug", "content": "x" * 2001},
    ):
        assert client.post("/feedback/site", json=bad).status_code == 422


def test_gui_qua_nhieu_bi_chan() -> None:
    client, _ = make_client(happy(), feedback_limiter=MemoryRateLimiter(limit=2, window_s=60))
    answer = ask(client)
    assert rate(client, answer).status_code == 200
    assert rate(client, answer, rating="up").status_code == 200
    r = rate(client, answer)
    assert r.status_code == 429 and r.json()["retry_after_s"] > 0
    assert (
        client.post("/feedback/site", json={"kind": "bug", "content": "lỗi gì đó"}).status_code
        == 429
    )


def test_quan_tri_xem_thong_ke_loc_va_xu_ly() -> None:
    client, engine = make_client([*happy(), *happy()])
    sign_up(client, "nguoi-dung@example.com")
    first = ask(client)
    rate(client, first, reasons=["wrong_info", "outdated"], comment="sai mức lương")
    guest = another_client(client)
    second = ask(guest)
    rate(guest, second, rating="up")
    guest.post(
        "/feedback/site", json={"kind": "bug", "content": "nút gửi bị lỗi", "email": "k@x.vn"}
    )
    client.post("/feedback/site", json={"kind": "feature", "content": "thêm tìm theo ngày"})
    admin = admin_client(client, engine)

    stats = admin.get("/admin/feedback/stats").json()
    assert (stats["answers_total"], stats["answers_up"], stats["answers_down"]) == (2, 1, 1)
    assert stats["answers_new"] == 2
    assert stats["down_reasons"] == {"outdated": 1, "wrong_info": 1}
    assert (stats["site_total"], stats["site_new"]) == (2, 2)
    assert stats["site_kinds"] == {"bug": 1, "feature": 1}

    page = admin.get("/admin/feedback/answers?rating=down").json()
    [item] = page["items"]
    assert page["total"] == 1 and item["user_email"] == "nguoi-dung@example.com"
    assert item["question"] == MIN_WAGE and item["comment"] == "sai mức lương"
    assert item["answer"]["citations"][0]["passage_id"] == "183939:3"
    assert admin.get("/admin/feedback/answers?reason=outdated").json()["total"] == 1
    assert admin.get("/admin/feedback/answers?reason=unclear").json()["total"] == 0
    guest_item = admin.get("/admin/feedback/answers?rating=up").json()["items"][0]
    assert guest_item["user_email"] is None

    r = admin.patch(f"/admin/feedback/answers/{item['id']}", json={"status": "resolved"})
    assert r.status_code == 200 and r.json()["resolved_at"]
    assert admin.get("/admin/feedback/answers?status=new").json()["total"] == 1
    assert admin.get("/admin/feedback/stats").json()["answers_new"] == 1
    # người dùng sửa đánh giá thì mở lại để quản trị viên xem
    rate(client, first, reasons=["unclear"])
    assert admin.get("/admin/feedback/answers?status=new").json()["total"] == 2

    site = admin.get("/admin/feedback/site").json()
    assert site["total"] == 2
    by_kind = {i["kind"]: i for i in site["items"]}
    assert by_kind["bug"]["email"] == "k@x.vn" and not by_kind["bug"]["from_account"]
    assert by_kind["feature"]["email"] == "nguoi-dung@example.com"
    assert by_kind["feature"]["from_account"]
    sid = by_kind["bug"]["id"]
    assert (
        admin.patch(f"/admin/feedback/site/{sid}", json={"status": "resolved"}).status_code == 200
    )
    assert admin.get("/admin/feedback/site?status=resolved").json()["total"] == 1
    assert (
        admin.patch(f"/admin/feedback/site/{sid}", json={"status": "new"}).json()["resolved_at"]
        is None
    )
    assert admin.patch("/admin/feedback/site/999", json={"status": "new"}).status_code == 404


def test_nguoi_dung_thuong_va_khach_khong_vao_quan_tri_gop_y() -> None:
    client, _ = make_client()
    for path in ("/admin/feedback/stats", "/admin/feedback/answers", "/admin/feedback/site"):
        assert client.get(path).status_code == 401
    sign_up(client)
    assert client.get("/admin/feedback/stats").status_code == 403
    assert client.patch("/admin/feedback/site/1", json={"status": "resolved"}).status_code == 403
