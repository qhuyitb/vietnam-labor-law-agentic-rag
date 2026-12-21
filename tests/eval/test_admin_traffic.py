"""Script dựng dữ liệu cho trang quản trị: kế hoạch câu hỏi, cách đánh giá, luồng gọi API."""

from __future__ import annotations

import json
import random
from collections import Counter
from datetime import date
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.agent.test_agent_graph import MIN_WAGE, happy
from tests.api.helpers import make_client

from lawrag.eval import admin_traffic as at
from lawrag.eval.testset import Question, read_questions
from lawrag.storage.models import AnswerFeedback, SiteFeedback, User

TESTSET = Path("data/testset")


def question(qid="q1-01", **extra) -> Question:
    group = int(qid[1])
    row = {
        "id": qid,
        "group": group,
        "question": f"Câu hỏi thử số {qid}?",
        "gold": [{"doc_num": "45/2019/QH14", "article": "25", "clause": "2"}],
        "split": "dev",
        "snapshot_date": date(2026, 1, 1),
        "drafted_by": "test",
        **extra,
    }
    return Question.model_validate(row)


def cite(doc_num="45/2019/QH14", article="25", clause=None) -> dict:
    return {
        "passage_id": "139264:25",
        "doc_id": "139264",
        "citation": f"{doc_num} Điều {article}",
        "doc_num": doc_num,
        "article_number": article,
        "clause_number": clause,
    }


def plan_from_testset(seed=0):
    return at.build_plan(
        read_questions(TESTSET / "questions.jsonl"),
        read_questions(TESTSET / "questions_hitl.jsonl"),
        random.Random(seed),
    )


def test_ke_hoach_du_bon_loai_va_tat_dinh_theo_seed() -> None:
    plan = plan_from_testset()
    kinds = Counter(item.kind for item in plan)
    assert kinds == {**at.COUNTS, "follow_up": len(at.FOLLOW_UPS)}
    assert sum(len(item.questions) for item in plan) == 50
    answered = Counter(item.source.group for item in plan if item.kind == "answered")
    assert answered == {g: 7 for g in at.ANSWERED_GROUPS}
    # đúng một câu hỏi lại bị bỏ dở, các câu còn lại có câu bổ sung
    assert [item.reply is None for item in plan if item.kind == "clarify"].count(True) == 1
    guest = sum(len(item.questions) for item in plan if item.owner == at.GUEST)
    assert 0 < guest <= at.GUEST_QUESTIONS
    assert {item.owner for item in plan} == {*at.account_names(), at.GUEST}
    same = plan_from_testset()
    assert [(i.kind, i.questions, i.owner) for i in same] == [
        (i.kind, i.questions, i.owner) for i in plan
    ]
    assert [i.questions for i in plan_from_testset(1)] != [i.questions for i in plan]


def test_danh_gia_theo_nhan_bo_kiem_thu() -> None:
    basis = at.Item("answered", ["?"], question())
    ok = {"answer_id": 1, "outcome": "answered", "citations": [cite(clause="2")]}
    assert at.judge(basis, ok) == ("up", [], None)
    # trích dẫn cấp Điều bao phủ nhãn Khoản
    assert at.judge(basis, {**ok, "citations": [cite()]})[0] == "up"
    rating, reasons, comment = at.judge(basis, {**ok, "citations": [cite(article="26")]})
    assert (rating, reasons) == ("down", ["wrong_citation"]) and "Điều 25" in comment
    assert at.judge(basis, {**ok, "outcome": "no_basis"})[1] == ["incomplete"]

    refuse = at.Item("refused", ["?"], question("q4-01", expected_route="refuse", gold=[]))
    assert at.judge(refuse, {"answer_id": 2, "outcome": "refused"})[0] == "up"
    assert at.judge(refuse, {"answer_id": 2, "outcome": "answered"})[0] == "down"

    none = at.Item("no_basis", ["?"], question("q4-02", has_basis=False, gold=[]))
    assert at.judge(none, {"answer_id": 3, "outcome": "no_basis"})[0] == "up"
    assert at.judge(none, {"answer_id": 3, "outcome": "answered"})[1] == ["wrong_info"]

    # câu nối tiếp không có nhãn, câu đang chờ bổ sung chưa có answer_id: không đánh giá
    assert at.judge(at.Item("follow_up", ["?", "?"]), ok) is None
    assert at.judge(basis, {**ok, "answer_id": None}) is None


class FakeApi:
    """API giả: trả lời theo câu hỏi, lần /invoke đầu bị 429, ghi lại mọi request."""

    def __init__(self, answers: dict[str, dict]):
        self.answers = answers
        self.calls: list[tuple[str, dict]] = []
        self.limited = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        path = request.url.path
        self.calls.append((path, body))
        if path == "/auth/register":
            return httpx.Response(201, json={"email": body["email"]})
        if path == "/invoke":
            if not self.limited:
                self.limited = True
                return httpx.Response(429, headers={"Retry-After": "7"}, json={"status": 429})
            answer = self.answers[body["question"]]
            if answer.get("status"):
                return httpx.Response(answer["status"], json={"detail": "lỗi"})
            return httpx.Response(200, json={"session_id": body["session_id"], **answer})
        if path == "/resume":
            return httpx.Response(200, json=self.answers["resume"])
        if path == "/feedback/answers":
            return httpx.Response(200, json={})
        if path == "/feedback/site":
            return httpx.Response(201, json={"id": 1})
        return httpx.Response(404)


def test_chay_ke_hoach_hoi_lai_noi_tiep_danh_gia_va_gop_y(tmp_path: Path) -> None:
    ask_back = {"outcome": "clarify", "awaiting_reply": True, "answer_id": None}
    good = {"outcome": "answered", "answer_id": 11, "citations": [cite()]}
    api = FakeApi(
        {
            "A?": good,
            "B?": ask_back,
            "C?": ask_back,
            "D1?": {**good, "answer_id": 12},
            "D2?": {**good, "answer_id": 13},
            "E?": {"status": 500},
            "resume": {**good, "answer_id": 14},
        }
    )
    clarify = question("h1-01", expected_route="clarify", missing_detail=["x"], clarify_reply="R")
    plan = [
        at.Item("answered", ["A?"], question(), owner="nguoidung1"),
        at.Item("clarify", ["B?"], clarify, reply="R", owner="nguoidung2"),
        at.Item("clarify", ["C?"], clarify, reply=None, owner=at.GUEST),
        at.Item("follow_up", ["D1?", "D2?"], owner="nguoidung3"),
        at.Item("answered", ["E?"], question(), owner="nguoidung1"),
    ]
    waits: list[float] = []
    out = tmp_path / "run.jsonl"
    report, passwords = at.run(
        plan,
        lambda: httpx.Client(base_url="http://api", transport=httpx.MockTransport(api)),
        tag="t",
        out=out,
        sleep=waits.append,
    )

    assert waits == [7.0]
    assert sorted(passwords) == [f"nguoidung{n}.t@example.com" for n in (1, 2, 3)]
    paths = [p for p, _ in api.calls]
    assert paths.count("/resume") == 1 and paths.count("/feedback/site") == len(at.SITE_FEEDBACK)
    # câu nối tiếp gửi cùng một session_id; câu hỏi lại được bổ sung trên phiên của nó
    invokes = {b["question"]: b["session_id"] for p, b in api.calls if p == "/invoke"}
    assert invokes["D1?"] == invokes["D2?"]
    assert [b for p, b in api.calls if p == "/resume"] == [
        {"session_id": invokes["B?"], "reply": "R"}
    ]
    # đánh giá A (đúng nhãn) và câu trả lời sau bổ sung của B; không đánh giá câu nối tiếp, C, E
    rated = [b for p, b in api.calls if p == "/feedback/answers"]
    assert [(b["answer_id"], b["rating"]) for b in rated] == [(11, "up"), (14, "up")]
    site = [b for p, b in api.calls if p == "/feedback/site"]
    assert site[-1]["email"] == at.GUEST_EMAIL and "email" not in site[0]

    assert report.errors == 1
    outcomes = report.outcomes()
    assert outcomes[("clarify", "clarify")] == 2 and outcomes[("clarify", "answered")] == 1
    assert outcomes[("answered", "lỗi")] == 1 and outcomes[("follow_up", "answered")] == 2
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == len(report.rows)
    table = at.summary(report)
    assert "| clarify | 1 | 2 | 0 | 0 | 0 |" in table and "Lỗi: 1." in table
    assert "Chưa có outcome: refused, no_basis" in table


def test_hop_dong_voi_api_that_dang_ky_hoi_danh_gia_gop_y() -> None:
    """Chạy trên app FastAPI thật (graph chạy LLM viết sẵn, SQLite): body script gửi khớp schema."""
    client, engine = make_client(happy())
    gold = [{"doc_num": "293/2025/NĐ-CP", "article": "3"}]
    plan = [at.Item("answered", [MIN_WAGE], question(gold=gold), owner="nguoidung1")]
    report, _ = at.run(plan, lambda: TestClient(client.app), tag="t", out=None)

    assert report.errors == 0, report.rows
    assert report.outcomes() == {("answered", "answered"): 1}
    with Session(engine) as db:
        assert len(db.scalars(select(User)).all()) == at.ACCOUNTS
        [feedback] = db.scalars(select(AnswerFeedback)).all()
        assert feedback.rating == "up"
        sites = db.scalars(select(SiteFeedback)).all()
    assert len(sites) == len(at.SITE_FEEDBACK)
    assert sum(1 for s in sites if s.user_id is None and s.email == at.GUEST_EMAIL) == 1


def test_dung_khi_api_bat_xac_minh_email() -> None:
    """API bật xác minh email thì đăng ký không có phiên: dừng thay vì hỏi tiếp với tư cách khách."""
    client, _ = make_client(happy(), settings_overrides={"auth_email_verification": True})
    with pytest.raises(SystemExit, match="AUTH_EMAIL_VERIFICATION=false"):
        at.sign_up(
            TestClient(client.app), "a@example.com", "mat-khau-dai-123", "A", sleep=lambda _: None
        )
