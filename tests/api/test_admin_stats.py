"""Thống kê trang Tổng quan và số đếm sidebar của quản trị."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy.orm import Session
from tests.api.helpers import admin_client, make_client

from lawrag.api.admin_stats import percentile, vn_day
from lawrag.storage.models import AnswerFeedback, Escalation, QueryLog, SiteFeedback

NOW = datetime(2026, 11, 20, 5)  # 12:00 ngày 20/11 giờ Việt Nam


def fixed_client(monkeypatch):
    monkeypatch.setattr("lawrag.api.admin_stats.utcnow", lambda: NOW)
    client, engine = make_client([])
    return admin_client(client, engine), engine


def log(created_at, outcome="answered", latency=1000, error=None) -> QueryLog:
    return QueryLog(
        question="q", outcome=outcome, error=error, latency_ms=latency, created_at=created_at
    )


def test_percentile_nearest_rank() -> None:
    assert percentile([], 0.5) is None
    assert percentile([10], 0.95) == 10
    assert percentile(list(range(1, 11)), 0.5) == 5
    assert percentile(list(range(1, 21)), 0.95) == 19


def test_vn_day() -> None:
    assert vn_day(datetime(2026, 11, 1, 17, 30)) == date(2026, 11, 2)
    assert vn_day(datetime(2026, 11, 1, 16, 59)) == date(2026, 11, 1)


def test_stats_dem_theo_outcome_va_ky_truoc(monkeypatch) -> None:
    admin, engine = fixed_client(monkeypatch)
    with Session(engine) as db:
        db.add_all(
            [
                log(datetime(2026, 11, 15, 3), latency=1000),
                log(datetime(2026, 11, 16, 3), latency=2000),
                log(datetime(2026, 11, 17, 3), latency=3000),
                log(datetime(2026, 11, 18, 3), "no_basis", 2500),
                log(datetime(2026, 11, 19, 3), None, 0, error="llm_down"),
                log(datetime(2026, 11, 8, 3)),
                log(datetime(2026, 11, 10, 3)),
            ]
        )
        db.commit()
    body = admin.get("/admin/stats?days=7").json()
    cur = body["current"]
    assert cur["questions"] == 5 and cur["answered"] == 3 and cur["error"] == 1
    assert cur["no_basis"] == 1 and cur["p50_ms"] == 2000
    assert body["previous"]["answered"] == 2
    assert len(body["by_day"]) == 7
    assert body["by_day"][0]["day"] == "2026-11-14" and body["by_day"][-1]["day"] == "2026-11-20"
    assert sum(d["questions"] for d in body["by_day"]) == cur["questions"]


def test_stats_chia_ngay_theo_gio_viet_nam(monkeypatch) -> None:
    admin, engine = fixed_client(monkeypatch)
    with Session(engine) as db:
        db.add(log(datetime(2026, 11, 18, 17, 30)))
        db.commit()
    by_day = {d["day"]: d for d in admin.get("/admin/stats").json()["by_day"]}
    assert by_day["2026-11-19"]["questions"] == 1
    assert by_day["2026-11-18"]["questions"] == 0


def test_stats_khong_co_du_lieu(monkeypatch) -> None:
    admin, _ = fixed_client(monkeypatch)
    r = admin.get("/admin/stats?days=30")
    assert r.status_code == 200
    body = r.json()
    assert body["current"]["questions"] == 0 and body["current"]["p50_ms"] is None
    assert len(body["by_day"]) == 30
    assert body["by_day"][0]["p95_ms"] is None


def test_stats_dem_danh_gia(monkeypatch) -> None:
    admin, engine = fixed_client(monkeypatch)
    with Session(engine) as db:
        row = log(datetime(2026, 11, 19, 3))
        db.add(row)
        db.flush()
        db.add(
            AnswerFeedback(
                query_log_id=row.id,
                rating="down",
                created_at=datetime(2026, 11, 19, 3),
                updated_at=datetime(2026, 11, 19, 4),
            )
        )
        db.commit()
    cur = admin.get("/admin/stats").json()["current"]
    assert cur["down"] == 1 and cur["up"] == 0


def test_stats_days_khong_hop_le(monkeypatch) -> None:
    admin, _ = fixed_client(monkeypatch)
    assert admin.get("/admin/stats?days=999").status_code == 422


def test_counts(monkeypatch) -> None:
    admin, engine = fixed_client(monkeypatch)
    with Session(engine) as db:
        db.add_all(
            [
                Escalation(question="a", reason="retrieval_miss"),
                Escalation(question="b", reason="retrieval_miss"),
                Escalation(question="c", reason="out_of_scope"),
                Escalation(question="d", reason="missing_document", resolved=True),
                SiteFeedback(kind="other", content="x", status="new"),
            ]
        )
        for status in ("new", "resolved"):
            row = log(NOW)
            db.add(row)
            db.flush()
            db.add(AnswerFeedback(query_log_id=row.id, rating="down", status=status))
        db.commit()
    body = admin.get("/admin/counts").json()
    assert body["unanswered_open"] == 2
    assert body["unanswered_by_reason"] == {"retrieval_miss": 2, "out_of_scope": 1}
    assert body["feedback_new_down"] == 1
    assert body["site_feedback_new"] == 1
