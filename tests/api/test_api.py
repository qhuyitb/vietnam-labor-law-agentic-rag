"""API: /invoke, /stream, /resume, /escalations, /status, /health, và 503 khi Agent chưa sẵn sàng."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import select

from lawrag.agent.nodes.generate import Answer, CitationDraft
from lawrag.agent.nodes.grade import Grade
from lawrag.agent.nodes.intake import IntakeResult
from lawrag.agent.state import Critique
from lawrag.api.main import create_app
from lawrag.api.service import AgentService, checkpoint_serde
from lawrag.config import Settings
from lawrag.storage.models import Escalation, QueryLog

Q = "Người lao động làm thêm giờ ngày thường được trả bao nhiêu?"


def call(name: str, args: dict, cid: str) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": cid}])


def answered_script() -> list:
    return [
        IntakeResult(standalone_question=Q, route_label="legal"),
        call("search_legal", {"query": "làm thêm giờ"}, "c1"),
        AIMessage(content="ĐỦ"),
        Grade(level="sufficient"),
        Answer(answer="Ít nhất 150% [1].", citations=[CitationDraft(ref=1, quote="làm thêm giờ")]),
        Critique(grounded=True, complete=True),
    ]


def test_invoke_tra_loi_va_ghi_query_log(make_client) -> None:
    client, service = make_client(answered_script())
    r = client.post("/invoke", json={"question": "làm thêm giờ?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["outcome"] == "answered" and body["interrupt"] is None
    assert body["citations"][0]["chunk_id"] == "139264:98" and body["citations"][0]["text"]
    assert body["trace"][0]["name"] == "search_legal" and body["tool_calls"] == 1
    assert body["query_log_id"] is not None

    with service.session_factory() as s:
        log = s.get(QueryLog, body["query_log_id"])
        assert (
            log.outcome == "answered"
            and log.citation_count == 1
            and log.trace_id == body["thread_id"]
        )
        # Structured output đi qua with_structured_output của LLM giả (không qua callback), chỉ
        # lượt ReAct (bind_tools → invoke) mới được đếm: 2 lượt, mỗi lượt 10 token vào 5 ra
        assert log.llm_calls == body["llm_calls"] == 2
        assert log.prompt_tokens == 20 and log.completion_tokens == 10


def test_invoke_no_basis_ghi_leo_thang_noi_voi_query_log(make_client) -> None:
    client, service = make_client(
        [
            IntakeResult(standalone_question=Q, route_label="legal"),
            call("search_legal", {"query": "zzz"}, "c1"),
            AIMessage(content="DỪNG"),
            Grade(level="unusable", missing_kind="scope"),
        ],
        settings=Settings(max_iterations=1, hitl_enabled=False),
    )
    r = client.post("/invoke", json={"question": "câu lạ"})
    assert r.json()["outcome"] == "no_basis"

    rows = client.get("/escalations").json()
    assert len(rows) == 1 and rows[0]["reason"] == "retrieval_miss" and rows[0]["resolved"] is False
    with service.session_factory() as s:
        esc = s.scalars(select(Escalation)).one()
        assert esc.query_log_id == r.json()["query_log_id"]

    assert client.get("/escalations", params={"reason": "missing_document"}).json() == []
    assert client.post(f"/escalations/{rows[0]['id']}/resolve").json()["resolved"] is True
    assert client.get("/escalations", params={"resolved": "false"}).json() == []
    assert client.post("/escalations/999/resolve").status_code == 404


def test_stream_phat_tung_buoc_roi_cau_tra_loi(make_client) -> None:
    client, _ = make_client(answered_script())
    with client.stream("POST", "/stream", json={"question": "làm thêm giờ?"}) as r:
        assert r.status_code == 200
        raw = "".join(r.iter_text())
    events = [line.split(": ", 1)[1] for line in raw.splitlines() if line.startswith("event: ")]
    assert events[0] == "start" and events[-1] == "answer" and "step" in events
    datas = [json.loads(line[6:]) for line in raw.splitlines() if line.startswith("data: ")]
    steps = [d for d in datas if "node" in d]
    assert {s["node"] for s in steps} >= {"intake", "agent_retrieve", "grade_context", "finalize"}
    assert datas[-1]["outcome"] == "answered"


def test_resume_sau_khi_agent_hoi_lai(make_client) -> None:
    client, _ = make_client(
        [
            IntakeResult(
                standalone_question="Bị chấm dứt?",
                route_label="ambiguous",
                clarify_question="Hình thức chấm dứt?",
            ),
            IntakeResult(standalone_question=Q, route_label="legal"),
            call("search_legal", {"query": "làm thêm giờ"}, "c1"),
            AIMessage(content="ĐỦ"),
            Grade(level="sufficient"),
            Answer(
                answer="Ít nhất 150% [1].", citations=[CitationDraft(ref=1, quote="làm thêm giờ")]
            ),
            Critique(grounded=True, complete=True),
        ],
        settings=Settings(hitl_enabled=True),
    )
    first = client.post("/invoke", json={"question": "bị đuổi", "thread_id": "t1"}).json()
    assert first["interrupt"] == "Hình thức chấm dứt?" and first["outcome"] is None
    assert first["query_log_id"] is None

    second = client.post("/resume", json={"thread_id": "t1", "answer": "công ty cho nghỉ"}).json()
    assert second["outcome"] == "answered" and second["query_log_id"] is not None


def test_status_va_health(make_client) -> None:
    client, _ = make_client([])
    assert client.get("/health").json()["status"] == "ok"
    st = client.get("/status").json()
    assert st["documents"] == 2 and st["snapshot_date"] == "2026-09-14"
    assert st["validity_conflicts"] == 1 and st["chunks"] == 6 and st["llm_ready"] is True


def test_503_khi_khong_dung_duoc_agent(db_session_factory) -> None:
    def boom() -> None:
        raise ConnectionError("Qdrant tắt")

    service = AgentService(
        settings=Settings(),
        session_factory=db_session_factory,
        checkpointer=InMemorySaver(serde=checkpoint_serde()),
        build_deps=boom,
    )
    with TestClient(create_app(service)) as client:
        assert client.get("/health").json()["llm_ready"] is False
        r = client.post("/invoke", json={"question": "câu hỏi bất kỳ"})
        assert r.status_code == 503 and "Qdrant tắt" in r.json()["detail"]
        assert client.get("/status").json()["documents"] == 2  # quản trị vẫn chạy
