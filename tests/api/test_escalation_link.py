"""Nối dòng `escalations` với lượt hỏi gốc (`query_logs`) khi câu đến từ API."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.agent.fakes import grade_json, intake_json, search
from tests.agent.test_agent_graph import MIN_WAGE, happy
from tests.api.helpers import make_client

from lawrag.api.querylog import link_escalation
from lawrag.storage.models import Escalation, QueryLog


def failing() -> list:
    """Một lượt hết căn cứ: `no_basis`, lý do `retrieval_miss`."""
    return [intake_json(MIN_WAGE), search(MIN_WAGE), *happy()[2:3], grade_json("incorrect", "lạc")]


def test_link_escalation_gan_log_gan_nhat() -> None:
    client, engine = make_client([*failing(), *failing()], max_iterations=1)
    for _ in range(2):
        assert client.post("/invoke", json={"question": MIN_WAGE}).json()["outcome"] == "no_basis"
    with Session(engine) as db:
        [esc] = db.scalars(select(Escalation))
        ids = list(db.scalars(select(QueryLog.id).order_by(QueryLog.id)))
    assert esc.occurrences == 2 and len(ids) == 2
    assert esc.query_log_id == ids[1]


def test_link_escalation_khong_reason_khong_doi_gi() -> None:
    client, engine = make_client([])
    with Session(engine) as db:
        db.add(Escalation(question="q", reason="retrieval_miss", question_key="k"))
        db.commit()
    link_escalation(engine, {"question": "q"}, 5)
    link_escalation(None, {"question": "q", "escalation_reason": "retrieval_miss"}, 5)
    link_escalation(engine, {"question": "q", "escalation_reason": "retrieval_miss"}, None)
    with Session(engine) as db:
        [esc] = db.scalars(select(Escalation))
    assert esc.query_log_id is None
