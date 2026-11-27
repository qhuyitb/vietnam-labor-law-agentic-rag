"""Lịch sử câu hỏi của quản trị: lọc, phân trang, chi tiết."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from sqlalchemy.orm import Session
from tests.api.helpers import admin_client, make_client

from lawrag.agent.nodes.escalation import question_key
from lawrag.storage.models import AnswerFeedback, Escalation, QueryLog, User
from lawrag.storage.models import Session as ChatSession

T0 = datetime(2026, 11, 20, 5)


def setup():
    client, engine = make_client([])
    return admin_client(client, engine), engine


def add(engine, *logs) -> None:
    with Session(engine) as db:
        db.add_all(logs)
        db.commit()


def test_queries_loc_outcome_va_phan_trang() -> None:
    admin, engine = setup()
    logs = [
        QueryLog(question=f"c{i}", outcome="answered", created_at=T0 + timedelta(minutes=i))
        for i in range(25)
    ]
    logs += [
        QueryLog(
            question=f"n{i}", outcome="no_basis", created_at=T0 + timedelta(hours=1, minutes=i)
        )
        for i in range(3)
    ]
    add(engine, *logs)
    assert admin.get("/admin/queries?outcome=no_basis").json()["total"] == 3
    page = admin.get("/admin/queries?page=2&page_size=20").json()
    assert page["total"] == 28 and len(page["items"]) == 8
    first = admin.get("/admin/queries").json()["items"][0]
    assert first["question"] == "n2"


def test_queries_loc_ngay_gio_viet_nam() -> None:
    admin, engine = setup()
    add(
        engine,
        QueryLog(question="q", outcome="answered", created_at=datetime(2026, 11, 18, 17, 30)),
    )
    hit = admin.get("/admin/queries?date_from=2026-11-19&date_to=2026-11-19").json()
    miss = admin.get("/admin/queries?date_from=2026-11-18&date_to=2026-11-18").json()
    assert hit["total"] == 1 and miss["total"] == 0


def test_queries_rating_down() -> None:
    admin, engine = setup()
    add(
        engine,
        QueryLog(id=1, question="tốt", outcome="answered", created_at=T0),
        QueryLog(id=2, question="dở", outcome="answered", created_at=T0),
        AnswerFeedback(query_log_id=2, rating="down", reasons='["wrong"]'),
    )
    items = admin.get("/admin/queries?rating=down").json()["items"]
    assert [i["question"] for i in items] == ["dở"] and items[0]["rating"] == "down"


def test_queries_khong_lo_email() -> None:
    admin, engine = setup()
    with Session(engine) as db:
        db.add(User(id=7, email="nguoi.hoi@example.com", password_hash="x"))
        db.add(ChatSession(session_id="s7", user_id=7))
        db.add(ChatSession(session_id="sk"))
        db.add(QueryLog(question="a", session_id="s7", outcome="answered", created_at=T0))
        db.add(QueryLog(question="b", session_id="sk", outcome="answered", created_at=T0))
        db.add(QueryLog(question="c", session_id=None, outcome="answered", created_at=T0))
        db.commit()
    r = admin.get("/admin/queries")
    askers = {i["question"]: i["asker"] for i in r.json()["items"]}
    assert askers == {"a": "Tài khoản #7", "b": "Khách", "c": "Không rõ (hội thoại đã xóa)"}
    assert "nguoi.hoi@example.com" not in r.text


def test_queries_tim_ky_tu_dac_biet() -> None:
    admin, engine = setup()
    add(
        engine,
        QueryLog(question="Lương 100% ngày lễ", outcome="answered", created_at=T0),
        QueryLog(question="Lương ngày lễ", outcome="answered", created_at=T0),
    )
    items = admin.get("/admin/queries", params={"q": "100%"}).json()["items"]
    assert [i["question"] for i in items] == ["Lương 100% ngày lễ"]
    r = admin.get("/admin/queries", params={"q": "<script>"})
    assert r.status_code == 200 and r.json()["total"] == 0


def test_query_detail_co_leo_thang() -> None:
    admin, engine = setup()
    answer = json.dumps(
        {"session_id": "s", "outcome": "no_basis", "final_answer": "x", "citations": []}
    )
    add(
        engine,
        QueryLog(id=1, question="Hỏi gì đó", outcome="no_basis", answer=answer, created_at=T0),
        Escalation(
            id=5,
            question="Hỏi gì đó",
            reason="retrieval_miss",
            question_key=question_key("Hỏi gì đó"),
        ),
    )
    d = admin.get("/admin/queries/1").json()
    assert d["escalation_id"] == 5 and d["escalation_reason"] == "retrieval_miss"
    assert isinstance(d["answer"], dict) and "citations" in d["answer"]
    assert d["answer_unreadable"] is False


def test_query_detail_uu_tien_query_log_id() -> None:
    admin, engine = setup()
    add(
        engine,
        QueryLog(id=1, question="q", outcome="answered", created_at=T0),
        Escalation(id=9, question="q", reason="missing_document", query_log_id=1),
    )
    assert admin.get("/admin/queries/1").json()["escalation_id"] == 9


def test_query_detail_answer_hong() -> None:
    admin, engine = setup()
    add(engine, QueryLog(id=1, question="q", outcome="answered", answer="{hỏng", created_at=T0))
    r = admin.get("/admin/queries/1")
    assert r.status_code == 200
    assert r.json()["answer"] is None and r.json()["answer_unreadable"] is True


def test_query_detail_404() -> None:
    admin, _ = setup()
    assert admin.get("/admin/queries/999").status_code == 404
