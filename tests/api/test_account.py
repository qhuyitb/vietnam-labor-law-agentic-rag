"""Tự xóa tài khoản (`DELETE /auth/me`, review #129 vòng 2): xóa đúng dữ liệu gắn với tài khoản, giữ số
liệu vận hành nhưng tách khỏi người dùng, không đụng tài khoản khác."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.agent.test_agent_graph import MIN_WAGE, happy
from tests.api.helpers import ADMIN_EMAIL, ADMIN_PASSWORD, admin_client, another_client, make_client

from lawrag.agent.graph import run_config
from lawrag.api.account import DELETED_LABEL
from lawrag.storage.models import (
    AdminAction,
    AnswerFeedback,
    AuthToken,
    Message,
    QueryLog,
    SiteFeedback,
    User,
)
from lawrag.storage.models import Session as Conversation

PASSWORD = "mat-khau-dai-123"


def sign_up(client, email="a@example.com"):
    r = client.post("/auth/register", json={"email": email, "password": PASSWORD})
    assert r.status_code == 201
    return r.json()["id"]


def delete_me(client, password=PASSWORD):
    return client.request("DELETE", "/auth/me", json={"password": password})


def rows(engine, model):
    with Session(engine) as db:
        return list(db.scalars(select(model)))


def test_xoa_tai_khoan_xoa_het_du_lieu_gan_voi_tai_khoan() -> None:
    client, engine = make_client([*happy(), *happy()])
    uid = sign_up(client)
    other = another_client(client)
    other_id = sign_up(other, "b@example.com")
    sid = client.post("/invoke", json={"question": MIN_WAGE}).json()["session_id"]
    keep = other.post("/invoke", json={"question": MIN_WAGE}).json()["session_id"]
    graph = client.app.state.runtime.graph()
    assert graph.get_state(run_config(thread_id=sid)).values
    with Session(engine) as db:
        log_id = db.scalar(select(QueryLog.id).where(QueryLog.session_id == sid))
        db.add(AnswerFeedback(query_log_id=log_id, user_id=uid, rating="up"))
        db.add(SiteFeedback(user_id=uid, email="a@example.com", kind="bug", content="lỗi"))
        db.add(SiteFeedback(user_id=other_id, email="b@example.com", kind="bug", content="khác"))
        db.add(
            AdminAction(
                action="user.lock",
                target_type="user",
                target_id=str(uid),
                target_label="a@example.com",
                detail="nghi ngờ giả mạo",
            )
        )
        db.commit()

    r = delete_me(client)
    assert r.status_code == 204
    assert "lawrag_session" in r.headers["set-cookie"]  # cookie bị xóa
    assert client.get("/auth/me").status_code == 401  # phiên cũ không dùng lại được

    # Tài khoản, phiên đăng nhập, hội thoại và checkpoint của tài khoản này mất
    assert [u.email for u in rows(engine, User)] == ["b@example.com"]
    assert {t.user_id for t in rows(engine, AuthToken)} == {other_id}
    assert {c.session_id for c in rows(engine, Conversation)} == {keep}
    assert {m.session_id for m in rows(engine, Message)} == {keep}
    assert not graph.get_state(run_config(thread_id=sid)).values
    # Hội thoại của người khác còn nguyên
    assert graph.get_state(run_config(thread_id=keep)).values
    assert other.get("/auth/me").status_code == 200

    # Số liệu vận hành còn nhưng không gắn với tài khoản hay hội thoại đã xóa
    assert sorted(str(q.session_id) for q in rows(engine, QueryLog)) == sorted([keep, "None"])
    [feedback] = rows(engine, AnswerFeedback)
    assert feedback.user_id is None and feedback.rating == "up"
    by_content = {f.content: f for f in rows(engine, SiteFeedback)}
    assert (by_content["lỗi"].user_id, by_content["lỗi"].email) == (None, None)
    assert (by_content["khác"].user_id, by_content["khác"].email) == (other_id, "b@example.com")

    # Nhật ký quản trị: dòng về tài khoản còn nhưng bị che email và lý do; dòng xóa chỉ có id
    actions = {a.action: a for a in rows(engine, AdminAction)}
    assert (
        actions["user.lock"].target_label == DELETED_LABEL and actions["user.lock"].detail is None
    )
    gone = actions["user.delete_self"]
    assert gone.target_id == str(uid) and gone.target_label is None
    assert "a@example.com" not in repr([(a.target_label, a.detail) for a in actions.values()])


def test_sai_mat_khau_thi_khong_xoa_gi() -> None:
    client, engine = make_client([*happy()])
    sign_up(client)
    sid = client.post("/invoke", json={"question": MIN_WAGE}).json()["session_id"]
    r = delete_me(client, "mat-khau-sai-123")
    assert r.status_code == 400
    assert len(rows(engine, User)) == 1 and rows(engine, AuthToken)
    assert [c.session_id for c in rows(engine, Conversation)] == [sid]
    assert client.get("/auth/me").status_code == 200


def test_chua_dang_nhap_thi_401() -> None:
    client, engine = make_client([])
    assert delete_me(client).status_code == 401
    assert rows(engine, AdminAction) == []


def test_quan_tri_vien_khong_tu_xoa_qua_api() -> None:
    client, engine = make_client([])
    admin = admin_client(client, engine)
    r = delete_me(admin, ADMIN_PASSWORD)
    assert r.status_code == 409 and "revoke-admin" in r.json()["detail"]
    assert [u.email for u in rows(engine, User)] == [ADMIN_EMAIL]


def test_xoa_tai_khoan_thieu_hoac_thua_truong_thi_422() -> None:
    client, engine = make_client([])
    sign_up(client)
    assert client.request("DELETE", "/auth/me", json={}).status_code == 422
    assert delete_me(client, "").status_code == 422
    assert (
        client.request("DELETE", "/auth/me", json={"password": PASSWORD, "x": 1}).status_code == 422
    )
    assert len(rows(engine, User)) == 1
