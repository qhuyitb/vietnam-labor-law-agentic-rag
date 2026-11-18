"""`/invoke`, `/stream`, `/resume` bọc graph agentic: kết quả có cấu trúc, HITL, query_logs, lỗi."""

from __future__ import annotations

import json

from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.agent.fakes import answer_json, grade_json, intake_json, search, settings
from tests.agent.test_agent_graph import MIN_WAGE, StubRetriever, happy
from tests.api.helpers import DownChat, make_client, sse_events

from lawrag.agent.deps import AgentDeps
from lawrag.agent.graph import build_agent_graph
from lawrag.api.querylog import UsageCounter, fail_pending_query_log
from lawrag.api.ratelimit import MemoryRateLimiter
from lawrag.storage.models import Escalation, QueryLog

ASKED = "Bạn làm việc ở tỉnh, thành phố nào?"


def hitl_replies() -> list:
    """Lượt đầu mơ hồ hết vòng (dừng hỏi lại), lượt sau trả lời được."""
    detail = f"{MIN_WAGE} Thông tin bổ sung từ người hỏi: Hà Nội"
    return [
        intake_json(MIN_WAGE),
        search(MIN_WAGE),
        *happy()[2:3],
        grade_json("ambiguous", "thiếu vùng", ASKED),
        search(detail, call_id="s2"),
        *happy()[2:],
    ]


def logs(engine) -> list[QueryLog]:
    with Session(engine) as db:
        return list(db.scalars(select(QueryLog)))


def test_invoke_tra_ket_qua_co_cau_truc_va_ghi_query_logs() -> None:
    client, engine = make_client(happy())
    r = client.post("/invoke", json={"question": MIN_WAGE})
    assert r.status_code == 200
    body = r.json()
    assert body["outcome"] == "answered" and body["awaiting_reply"] is False
    assert body["final_answer"] == "Theo 293/2025."
    assert body["session_id"]
    [c] = body["citations"]
    assert c["passage_id"] == "183939:3" and c["verified"] is True
    assert c["eff_effect"] == "in_force" and c["validity"] == "còn hiệu lực"
    assert c["article_eff_effect"] is None and c["superseded"] is False
    assert "reject_reason" not in c
    [row] = logs(engine)
    assert row.session_id == body["session_id"] and row.outcome == "answered"
    # Structured output của ScriptedChat là RunnableLambda, không phát callback của chat model, nên
    # chỉ 2 lượt ReAct được đếm; ChatOpenAI thật phát on_llm_end ở cả 6 lượt
    assert (row.iterations, row.tool_calls, row.llm_calls, row.citation_count) == (1, 1, 2, 1)


def test_cung_session_id_thi_cau_sau_co_lich_su_cau_truoc() -> None:
    client, engine = make_client([*happy(), *happy()])
    first = client.post("/invoke", json={"question": MIN_WAGE, "session_id": "phien-1"}).json()
    second = client.post("/invoke", json={"question": "còn vùng II?", "session_id": "phien-1"})
    assert first["session_id"] == second.json()["session_id"] == "phien-1"
    assert [r.session_id for r in logs(engine)] == ["phien-1", "phien-1"]


def test_refuse_ghi_hang_doi_leo_thang() -> None:
    client, engine = make_client(
        [intake_json("Sang tên sổ đỏ?", "refuse", refuse_kind="out_of_scope")]
    )
    body = client.post("/invoke", json={"question": "Sang tên sổ đỏ thế nào?"}).json()
    assert body["outcome"] == "refused" and body["citations"] == []
    with Session(engine) as db:
        [esc] = db.scalars(select(Escalation))
    assert esc.reason == "out_of_scope"


def test_khong_du_can_cu_tra_no_basis_va_co_dong_escalations() -> None:
    client, engine = make_client(
        [intake_json(MIN_WAGE), search(MIN_WAGE), *happy()[2:3], grade_json("incorrect", "lạc")],
        max_iterations=1,
    )
    body = client.post("/invoke", json={"question": MIN_WAGE}).json()
    assert body["outcome"] == "no_basis"
    # Review #129 B1: văn bản liên quan có doc_id để giao diện dẫn link, không còn ghép vào chữ
    assert [(d["doc_id"], d["doc_num"]) for d in body["related_docs"]] == [
        ("183939", "293/2025/NĐ-CP")
    ]
    assert "Văn bản liên quan trong kho" not in body["final_answer"]
    assert any("không đủ căn cứ" in w for w in body["warnings"])
    with Session(engine) as db:
        [esc] = db.scalars(select(Escalation))
    assert esc.reason == "retrieval_miss"


def test_intake_hoi_lai_thi_ket_thuc_khong_cho_resume() -> None:
    asked = "Bạn bị sa thải hay hết hạn hợp đồng?"
    client, engine = make_client([intake_json("Bị đuổi việc?", "clarify", clarify_question=asked)])
    body = client.post("/invoke", json={"question": "Tôi bị đuổi việc?"}).json()
    assert body["outcome"] == "clarify" and body["awaiting_reply"] is False
    assert body["clarify_question"] == body["final_answer"] == asked
    assert [r.outcome for r in logs(engine)] == ["clarify"]


def test_hitl_dung_hoi_lai_roi_resume_tra_loi() -> None:
    client, engine = make_client(hitl_replies(), max_iterations=1, hitl_enabled=True)
    paused = client.post("/invoke", json={"question": MIN_WAGE, "session_id": "s-hitl"}).json()
    assert paused["outcome"] == "clarify" and paused["awaiting_reply"] is True
    assert paused["clarify_question"] == ASKED
    # Review #129 B2: câu dừng ở hỏi lại ghi ngay, chờ người dùng bổ sung
    [pending] = logs(engine)
    assert (pending.outcome, pending.awaiting, pending.clarify_question) == ("clarify", True, ASKED)
    paused_latency = pending.latency_ms
    r = client.post("/resume", json={"session_id": "s-hitl", "reply": "Hà Nội"})
    assert r.status_code == 200
    body = r.json()
    assert body["outcome"] == "answered" and body["awaiting_reply"] is False
    # Cập nhật chính dòng đó: mỗi câu hỏi vẫn một dòng; đánh giá gắn vào đúng dòng này
    [row] = logs(engine)
    assert row.id == pending.id == body["answer_id"]
    assert row.outcome == "answered" and row.iterations == 2 and row.tool_calls == 2
    assert row.awaiting is False and row.reply == "Hà Nội" and row.clarify_question == ASKED
    assert row.latency_ms >= paused_latency and row.llm_calls > 0


def test_cau_hoi_neu_ngay_thi_answer_tra_thoi_diem_ap_dung_va_do_chinh_xac() -> None:
    # Đề xuất của review #129: giao diện hiện "áp dụng quy định tại ngày …" ngay trên câu trả lời
    q = "Ngày 01/07/2024 mức lương tối thiểu vùng I là bao nhiêu?"
    replies = happy(
        q,
        intake=intake_json(q, as_of="2024-07-01"),
        answer=answer_json("Theo 74/2024/NĐ-CP.", [("168670:3", "Mức lương tối thiểu vùng I")]),
    )
    client, _ = make_client(replies)
    body = client.post("/invoke", json={"question": q}).json()
    assert (body["as_of"], body["as_of_precision"]) == ("2024-07-01", "day")
    # Câu không nêu ngày: quy định hiện hành
    client, _ = make_client(happy())
    body = client.post("/invoke", json={"question": MIN_WAGE}).json()
    assert (body["as_of"], body["as_of_precision"], body["calculations"]) == (None, None, [])


def test_resume_phien_khong_cho_thi_409() -> None:
    client, _ = make_client(happy())
    client.post("/invoke", json={"question": MIN_WAGE, "session_id": "s-done"})
    r = client.post("/resume", json={"session_id": "s-done", "reply": "Hà Nội"})
    assert r.status_code == 409 and r.json()["status"] == 409
    r = client.post("/resume", json={"session_id": "chua-co", "reply": "Hà Nội"})
    assert r.status_code == 409


def test_stream_gui_tung_buoc_roi_ket_qua() -> None:
    client, engine = make_client(happy())
    r = client.post("/stream", json={"question": MIN_WAGE, "session_id": "s-stream"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = sse_events(r.text)
    steps = [json.loads(d) for e, d in events if e == "step"]
    assert [s["node"] for s in steps] == [
        "intake",
        "agent_retrieve",
        "filter_validity",
        "rerank",
        "grade_context",
        "generate",
        "verify_citations",
        "self_critique",
        "finalize",
    ]
    assert steps[0]["route_label"] == "retrieve"
    assert steps[1]["tools"] == [
        {"name": "search_legal", "args": {"query": MIN_WAGE}, "passages": 1, "cached": False}
    ]
    assert steps[4]["retrieval_eval"] == "correct"
    assert steps[6] == {"node": "verify_citations", "verified": 1, "rejected": 0}
    assert "text" not in json.dumps(steps[3])  # không gửi nguyên văn đoạn luật
    event, data = events[-1]
    assert event == "result"
    result = json.loads(data)
    assert result["outcome"] == "answered" and result["session_id"] == "s-stream"
    assert [row.outcome for row in logs(engine)] == ["answered"]


def test_stream_dung_o_hitl_thi_ket_qua_cho_resume() -> None:
    client, _ = make_client(hitl_replies(), max_iterations=1, hitl_enabled=True)
    r = client.post("/stream", json={"question": MIN_WAGE, "session_id": "s-sh"})
    event, data = sse_events(r.text)[-1]
    assert event == "result" and json.loads(data)["awaiting_reply"] is True
    body = client.post("/resume", json={"session_id": "s-sh", "reply": "Hà Nội"}).json()
    assert body["outcome"] == "answered"


def test_resume_stream_gui_tung_buoc_roi_ket_qua_va_cap_nhat_dong_dang_cho() -> None:
    # Review #129 B8: bổ sung thông tin cũng thấy từng bước như khi hỏi
    client, engine = make_client(hitl_replies(), max_iterations=1, hitl_enabled=True)
    r = client.post("/stream", json={"question": MIN_WAGE, "session_id": "s-rs"})
    assert json.loads(sse_events(r.text)[-1][1])["awaiting_reply"] is True
    r = client.post("/resume/stream", json={"session_id": "s-rs", "reply": "Hà Nội"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = sse_events(r.text)
    assert {e for e, _ in events[:-1]} == {"step"} and len(events) > 2
    event, data = events[-1]
    body = json.loads(data)
    assert event == "result" and body["outcome"] == "answered" and body["awaiting_reply"] is False
    # Cùng một dòng query_logs với lúc dừng (B2), đánh giá gắn vào dòng đó
    [row] = logs(engine)
    assert row.id == body["answer_id"] and row.reply == "Hà Nội" and row.awaiting is False


def test_resume_stream_phien_khong_cho_thi_409_truoc_khi_mo_luong() -> None:
    client, _ = make_client(happy())
    client.post("/invoke", json={"question": MIN_WAGE, "session_id": "s-xong"})
    r = client.post("/resume/stream", json={"session_id": "s-xong", "reply": "Hà Nội"})
    assert r.status_code == 409 and r.json()["status"] == 409
    r = client.post("/resume/stream", json={"session_id": "s-xong", "reply": "   "})
    assert r.status_code == 422


def _down_graph():
    deps = AgentDeps(
        settings=settings(), retriever=StubRetriever(), llm=DownChat(), escalation_engine=None
    )
    return build_agent_graph(deps, checkpointer=InMemorySaver())


def test_gpu_tat_thi_503_kem_ly_do() -> None:
    client, engine = make_client(graph_factory=_down_graph)
    r = client.post("/invoke", json={"question": MIN_WAGE})
    assert r.status_code == 503
    assert "LLM_BASE_URL" in r.json()["detail"]
    # Review #129 B3: câu lỗi vẫn một dòng, không có outcome, mã lỗi ở `error`
    [row] = logs(engine)
    assert (row.outcome, row.error, row.question) == (None, "llm_down", MIN_WAGE)


def test_gpu_tat_thi_stream_gui_su_kien_error() -> None:
    client, engine = make_client(graph_factory=_down_graph)
    r = client.post("/stream", json={"question": MIN_WAGE})
    event, data = sse_events(r.text)[-1]
    assert event == "error" and json.loads(data)["status"] == 503
    assert [(row.outcome, row.error) for row in logs(engine)] == [(None, "llm_down")]


def test_nguoi_dung_bo_di_khi_dang_cho_thi_dong_van_cho() -> None:
    # Review #129 B2: dừng hỏi lại rồi gửi câu khác hẳn cùng phiên; câu đầu vẫn đếm được là bỏ dở
    client, engine = make_client(
        [*hitl_replies()[:4], *happy()], max_iterations=1, hitl_enabled=True
    )
    client.post("/invoke", json={"question": MIN_WAGE, "session_id": "s-bo"})
    client.post("/invoke", json={"question": "Câu khác hẳn?", "session_id": "s-bo"})
    rows = sorted(logs(engine), key=lambda r: r.id)
    assert [(r.outcome, r.awaiting) for r in rows] == [("clarify", True), ("answered", False)]


def test_chua_dung_duoc_graph_thi_503_va_lan_sau_dung_lai() -> None:
    calls = []

    def factory():
        calls.append(1)
        raise ConnectionError("Qdrant chưa chạy")

    client, engine = make_client(graph_factory=factory)
    r = client.post("/invoke", json={"question": MIN_WAGE})
    assert r.status_code == 503 and "chưa dựng được graph" in r.json()["detail"]
    assert client.post("/stream", json={"question": MIN_WAGE}).status_code == 503
    assert len(calls) == 2
    # Mã lỗi lấy từ lỗi gốc bên trong "chưa dựng được graph"
    assert [r.error for r in logs(engine)] == ["dependency_down", "dependency_down"]


def test_vuot_rate_limit_thi_429_kem_thoi_gian_cho() -> None:
    client, _ = make_client(
        [*happy(), *happy()], ip_limiter=MemoryRateLimiter(1, 60, clock=lambda: 30.0)
    )
    assert client.post("/invoke", json={"question": MIN_WAGE, "session_id": "a"}).status_code == 200
    r = client.post("/invoke", json={"question": MIN_WAGE, "session_id": "a"})
    assert r.status_code == 429
    assert r.headers["retry-after"] == "30" and r.json()["retry_after_s"] == 30


def test_khach_doi_session_id_khong_ne_duoc_rate_limit() -> None:
    # Khách đếm theo IP: session_id do khách tự gửi, đếm theo nó thì mỗi câu một id là không bao
    # giờ bị chặn (mỗi câu hỏi tốn một lượt GPU)
    client, _ = make_client(
        [*happy(), *happy(), *happy()], ip_limiter=MemoryRateLimiter(1, 60, clock=lambda: 30.0)
    )
    codes = [
        client.post("/invoke", json={"question": MIN_WAGE, "session_id": f"tu-che-{i}"}).status_code
        for i in range(3)
    ]
    assert codes == [200, 429, 429]
    assert client.post("/stream", json={"question": MIN_WAGE}).status_code == 429


def test_resume_khong_tru_han_muc_cau_hoi() -> None:
    # Review #132 B6: câu bổ sung khi hệ thống hỏi lại không được tính như một câu hỏi mới
    client, _ = make_client([*happy()], ip_limiter=MemoryRateLimiter(1, 60, clock=lambda: 30.0))
    assert client.post("/invoke", json={"question": MIN_WAGE, "session_id": "a"}).status_code == 200
    r = client.post("/resume", json={"session_id": "a", "reply": "Tôi làm ở Hà Nội"})
    assert r.status_code == 409  # phiên không chờ bổ sung: bị từ chối vì lý do đó, không phải 429


def test_cau_hoi_rong_hoac_session_id_la_thi_422() -> None:
    client, _ = make_client([])
    assert client.post("/invoke", json={"question": ""}).status_code == 422
    r = client.post("/invoke", json={"question": "x", "session_id": "có dấu cách"})
    assert r.status_code == 422


def test_cau_hoi_hay_cau_bo_sung_chi_gom_khoang_trang_thi_422() -> None:
    client, engine = make_client([])
    for path, body in [
        ("/invoke", {"question": "  \n\t "}),
        ("/stream", {"question": "   "}),
        ("/resume", {"session_id": "s1", "reply": "   "}),
    ]:
        r = client.post(path, json=body)
        assert r.status_code == 422, path
    assert logs(engine) == []


def test_khong_bat_cors_chi_goi_qua_proxy_cung_origin() -> None:
    # Review #129 B7: trình duyệt chỉ gọi route proxy của web/; không origin nào được gọi thẳng API
    client, _ = make_client([])
    for origin in ("http://localhost:3000", "http://evil.example"):
        r = client.options(
            "/invoke",
            headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
        )
        assert "access-control-allow-origin" not in r.headers
        r = client.get("/health", headers={"Origin": origin})
        assert "access-control-allow-origin" not in r.headers


def test_khong_co_dong_dang_cho_thi_khong_cap_nhat_gi() -> None:
    # Để người gọi ghi dòng lỗi mới (ghi lúc dừng từng bị lỗi chẳng hạn)
    _, engine = make_client(happy())
    assert not fail_pending_query_log(
        engine, "khong-co", "Hà Nội", error="internal", latency_ms=5, usage=UsageCounter()
    )
