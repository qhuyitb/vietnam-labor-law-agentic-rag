"""Dọn dữ liệu quá hạn lưu (`make purge-old`, review #129 vòng 2): đúng đối tượng, đúng ranh giới ngày,
giữ số đo, chạy lại an toàn, mặc định chỉ đếm."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.agent.fakes import settings
from tests.api.helpers import memory_engine

from lawrag.api.main import create_app
from lawrag.api.manage import main
from lawrag.api.ratelimit import NoLimit
from lawrag.api.retention import purge_in_background, purge_old
from lawrag.api.runtime import Runtime
from lawrag.storage.models import Escalation, Message, QueryLog, SiteFeedback, User
from lawrag.storage.models import Session as Conversation

NOW = datetime(2026, 11, 18, 12, 0)
OLD = NOW - timedelta(days=91)  # quá hạn 90 ngày
EDGE = NOW - timedelta(days=89)  # chưa quá hạn
FRESH = NOW - timedelta(days=5)


class FakeSaver:
    def __init__(self) -> None:
        self.deleted: list[str] = []

    def delete_thread(self, thread_id: str) -> None:
        self.deleted.append(thread_id)


def seed(engine) -> None:
    with Session(engine) as db:
        db.add(User(id=1, email="a@example.com", password_hash="x"))
        db.flush()
        db.add_all(
            [
                Conversation(session_id="khach-cu", user_id=None, updated_at=OLD),
                Conversation(session_id="khach-moi", user_id=None, updated_at=EDGE),
                Conversation(session_id="tk-day-du", user_id=1, title="Thử việc", updated_at=OLD),
                Conversation(session_id="tk-do", user_id=1, title=None, updated_at=OLD),
            ]
        )
        db.flush()
        db.add(Message(session_id="tk-day-du", role="user", content="câu hỏi"))
        db.add(Message(session_id="tk-do", role="user", content="câu dở"))
        db.add_all(
            [
                QueryLog(
                    session_id="khach-cu",
                    question="Công ty ABC nợ lương tôi",
                    standalone_question="Công ty ABC nợ lương",
                    reply="Hà Nội",
                    answer='{"final_answer": "..."}',
                    outcome="answered",
                    latency_ms=1500,
                    prompt_tokens=100,
                    created_at=OLD,
                ),
                QueryLog(
                    session_id="tk-day-du", question="câu hỏi cũ của tài khoản", created_at=OLD
                ),
                QueryLog(session_id="khach-moi", question="câu mới", created_at=EDGE),
                QueryLog(session_id=None, question="", outcome="no_basis", created_at=OLD),
            ]
        )
        db.add_all(
            [
                Escalation(question="câu cũ", reason="retrieval_miss", created_at=OLD),
                Escalation(
                    question="câu cũ nhưng mới gặp lại",
                    reason="retrieval_miss",
                    created_at=OLD,
                    last_seen_at=FRESH,
                ),
                Escalation(question="câu mới", reason="out_of_scope", created_at=FRESH),
            ]
        )
        db.add_all(
            [
                SiteFeedback(email="khach-cu@x.vn", kind="bug", content="khách cũ", created_at=OLD),
                SiteFeedback(
                    email="khach-moi@x.vn", kind="bug", content="khách mới", created_at=EDGE
                ),
                SiteFeedback(
                    user_id=1,
                    email="a@example.com",
                    kind="bug",
                    content="tài khoản",
                    created_at=OLD,
                ),
            ]
        )
        db.commit()


def rows(engine, model):
    with Session(engine) as db:
        return list(db.scalars(select(model)))


def test_mac_dinh_chi_dem_khong_xoa_gi() -> None:
    engine = memory_engine()
    seed(engine)
    # `checkpointer=None`: chế độ đếm không được đụng tới checkpoint
    report = purge_old(engine, None, days=90, now=NOW)
    assert report.applied is False
    assert (report.query_logs, report.escalations) == (2, 1)
    assert (report.guest_sessions, report.unfinished_sessions, report.guest_feedback_emails) == (
        1,
        1,
        1,
    )
    assert {q.question for q in rows(engine, QueryLog)} >= {"Công ty ABC nợ lương tôi"}
    assert len(rows(engine, Escalation)) == 3 and len(rows(engine, Conversation)) == 4
    assert "chỉ đếm" in report.lines()[0]


def test_don_that_xoa_chu_giu_so_do_va_dung_ranh_gioi_ngay() -> None:
    engine = memory_engine()
    seed(engine)
    saver = FakeSaver()
    report = purge_old(engine, lambda: saver, days=90, apply=True, now=NOW)
    assert report.applied is True

    # query_logs: quá hạn thì mất chữ nhưng còn số đo; chưa quá hạn còn nguyên
    by_id = {q.id: q for q in rows(engine, QueryLog)}
    first = by_id[1]
    assert (first.question, first.standalone_question, first.reply, first.answer) == (
        "",
        None,
        None,
        None,
    )
    assert (first.outcome, first.latency_ms, first.prompt_tokens) == ("answered", 1500, 100)
    assert by_id[2].question == ""  # của tài khoản cũng bị dọn chữ
    assert by_id[3].question == "câu mới"  # 89 ngày: chưa quá hạn

    # escalations: quá hạn (tính theo lần gặp gần nhất) bị xóa
    assert {e.question for e in rows(engine, Escalation)} == {
        "câu cũ nhưng mới gặp lại",
        "câu mới",
    }

    # hội thoại của khách quá hạn và hội thoại dở của tài khoản: xóa checkpoint và dòng; query_logs
    # của chúng tách khỏi hội thoại. Hội thoại đầy đủ của tài khoản và hội thoại khách mới còn.
    assert sorted(saver.deleted) == ["khach-cu", "tk-do"]
    assert {c.session_id for c in rows(engine, Conversation)} == {"khach-moi", "tk-day-du"}
    assert {m.session_id for m in rows(engine, Message)} == {"tk-day-du"}
    assert by_id[1].session_id is None

    # email của khách quá hạn bị xóa, nội dung góp ý còn; email của tài khoản giữ
    feedback = {f.content: f.email for f in rows(engine, SiteFeedback)}
    assert feedback == {
        "khách cũ": None,
        "khách mới": "khach-moi@x.vn",
        "tài khoản": "a@example.com",
    }


def test_chay_lai_khong_dem_lai_dong_da_don() -> None:
    engine = memory_engine()
    seed(engine)
    saver = FakeSaver()
    purge_old(engine, lambda: saver, days=90, apply=True, now=NOW)
    second = purge_old(engine, lambda: saver, days=90, apply=True, now=NOW)
    assert (second.query_logs, second.escalations, second.guest_sessions) == (0, 0, 0)
    assert (second.unfinished_sessions, second.guest_feedback_emails) == (0, 0)
    assert len(saver.deleted) == 2  # lần hai không xóa checkpoint nào nữa


def test_so_ngay_khong_hop_le_thi_loi() -> None:
    with pytest.raises(ValueError):
        purge_old(memory_engine(), None, days=0)


def test_lenh_purge_old_mac_dinh_chi_dem_va_apply_moi_xoa(capsys) -> None:
    engine = memory_engine()
    with Session(engine) as db:
        db.add(QueryLog(question="câu cũ", created_at=datetime(2020, 1, 1)))
        db.commit()
    assert main(["purge-old"], engine=engine) == 0
    out = capsys.readouterr().out
    assert "chỉ đếm" in out and "chữ ở 1 dòng" in out
    assert rows(engine, QueryLog)[0].question == "câu cũ"

    saver = FakeSaver()
    assert main(["purge-old", "--apply"], engine=engine, checkpointer=lambda: saver) == 0
    assert "ĐÃ ÁP DỤNG" in capsys.readouterr().out
    assert rows(engine, QueryLog)[0].question == ""
    assert main(["purge-old", "--days", "0"], engine=engine) == 1


class BrokenEngine:
    """Engine như khi PostgreSQL chưa lên: mọi lần mở kết nối đều lỗi."""

    def connect(self):
        raise ConnectionError("db down")

    def begin(self):
        raise ConnectionError("db down")


def test_api_khoi_dong_thi_tu_don_du_lieu_qua_han() -> None:
    """Review #129 ngày 21/11 (cách a): chữ quá hạn bị xóa mà không ai phải chạy make purge-old."""
    engine = memory_engine()
    with Session(engine) as db:
        old = datetime.now() - timedelta(days=200)
        db.add(QueryLog(session_id=None, question="Công ty ABC nợ lương tôi", created_at=old))
        db.add(QueryLog(session_id=None, question="câu hôm nay"))
        db.commit()
    runtime = Runtime(
        settings(redis_url="", retention_days=90),
        graph_factory=lambda: None,
        engine=engine,
        limiter=NoLimit(),
        ip_limiter=NoLimit(),
        auth_limiter=NoLimit(),
        feedback_limiter=NoLimit(),
        checkpointer=FakeSaver(),
        probes={},
    )
    app = create_app(runtime)
    with TestClient(app) as client:
        app.state.purge_thread.join(timeout=10)
        assert client.get("/health").status_code == 200
    assert sorted(q.question for q in rows(engine, QueryLog)) == ["", "câu hôm nay"]


def test_tu_don_loi_thi_chi_log_khong_chan_khoi_dong(caplog) -> None:
    thread = purge_in_background(BrokenEngine(), None, days=90)  # type: ignore[arg-type]
    thread.join(timeout=10)
    assert not thread.is_alive()
    assert "tự dọn dữ liệu quá hạn lúc khởi động lỗi" in caplog.text


def _roll_runtime(**overrides) -> Runtime:
    return Runtime(
        settings(redis_url="", qdrant_url=":memory:", **overrides),
        graph_factory=lambda: None,
        engine=memory_engine(),
        limiter=NoLimit(),
        ip_limiter=NoLimit(),
        auth_limiter=NoLimit(),
        feedback_limiter=NoLimit(),
        checkpointer=FakeSaver(),
        probes={},
    )


def test_api_khong_roll_hieu_luc_khi_tat_co() -> None:
    """VALIDITY_ROLL_ENABLED=false (đo trên kho cố định): không có thread roll (deviation #94)."""
    app = create_app(_roll_runtime(validity_roll_enabled=False))
    with TestClient(app):
        assert app.state.validity_roll_thread is None


def test_api_bat_co_thi_roll_nen_va_dung_khi_tat_api() -> None:
    app = create_app(_roll_runtime(validity_roll_enabled=True))
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        thread = app.state.validity_roll_thread
        assert thread is not None
    thread.join(timeout=10)
    assert not thread.is_alive()
