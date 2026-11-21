"""Câu hỏi chạy lỗi (LLM tắt, lỗi giữa chừng) vẫn được ghi vào lịch sử của tài khoản, để người dùng
thấy lại câu đã hỏi và hỏi lại ngay trong hội thoại đó."""

from __future__ import annotations

import httpx
from langgraph.checkpoint.memory import InMemorySaver
from openai import APIConnectionError
from pydantic import PrivateAttr
from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.agent.fakes import ScriptedChat, settings
from tests.agent.test_agent_graph import MIN_WAGE, StubRetriever, happy
from tests.api.helpers import make_client, sse_events
from tests.api.test_chat import _down_graph, hitl_replies, logs

from lawrag.agent.deps import AgentDeps
from lawrag.agent.graph import build_agent_graph
from lawrag.storage.models import Message
from lawrag.storage.models import Session as Conversation

PASSWORD = "mat-khau-dai-123"


class FlakyChat(ScriptedChat):
    """Lượt gọi LLM đầu tiên lỗi kết nối (GPU vừa tắt), các lượt sau trả lời theo kịch bản."""

    _failed: bool = PrivateAttr(default=False)

    def _next(self, messages):  # noqa: ANN001, ANN202
        if not self._failed:
            self._failed = True
            raise APIConnectionError(request=httpx.Request("POST", "http://llm"))
        return super()._next(messages)


def flaky_graph(replies):
    deps = AgentDeps(
        settings=settings(),
        retriever=StubRetriever(),
        llm=FlakyChat(replies=replies),
        escalation_engine=None,
    )
    graph = build_agent_graph(deps, checkpointer=InMemorySaver())
    return lambda: graph


def sign_up(client):
    r = client.post("/auth/register", json={"email": "a@example.com", "password": PASSWORD})
    assert r.status_code == 201


def rows(engine, model):
    with Session(engine) as db:
        return list(db.scalars(select(model)))


def test_hoi_loi_van_luu_cau_hoi_va_ten_hoi_thoai() -> None:
    client, engine = make_client(graph_factory=_down_graph)
    sign_up(client)
    r = client.post("/invoke", json={"question": MIN_WAGE, "session_id": "hoi-thoai-1"})
    assert r.status_code == 503
    [item] = client.get("/conversations").json()["items"]
    assert item["id"] == "hoi-thoai-1" and item["title"] == MIN_WAGE
    messages = client.get("/conversations/hoi-thoai-1").json()["messages"]
    assert [(m["role"], m["content"], m["answer"]) for m in messages] == [("user", MIN_WAGE, None)]


def test_stream_loi_cung_luu_cau_hoi() -> None:
    client, _ = make_client(graph_factory=_down_graph)
    sign_up(client)
    r = client.post("/stream", json={"question": MIN_WAGE, "session_id": "s-stream"})
    assert r.status_code == 200 and "event: error" in r.text
    messages = client.get("/conversations/s-stream").json()["messages"]
    assert [m["role"] for m in messages] == ["user"]


def test_chua_dung_duoc_graph_cung_luu_cau_hoi() -> None:
    def factory():
        raise ConnectionError("Qdrant chưa chạy")

    client, _ = make_client(graph_factory=factory)
    sign_up(client)
    for path, sid in (("/invoke", "s-invoke"), ("/stream", "s-stream")):
        r = client.post(path, json={"question": MIN_WAGE, "session_id": sid})
        assert r.status_code == 503, path
    assert {i["id"] for i in client.get("/conversations").json()["items"]} == {
        "s-invoke",
        "s-stream",
    }


def test_hoi_lai_trong_cung_hoi_thoai_sau_khi_loi_thi_tra_loi_binh_thuong() -> None:
    client, _ = make_client(graph_factory=flaky_graph(happy()))
    sign_up(client)
    body = {"question": MIN_WAGE, "session_id": "s-thu-lai"}
    assert client.post("/invoke", json=body).status_code == 503
    r = client.post("/invoke", json=body)
    assert r.status_code == 200 and r.json()["outcome"] == "answered"
    page = client.get("/conversations").json()
    assert page["total"] == 1  # vẫn một hội thoại, không tạo hội thoại mới
    messages = client.get("/conversations/s-thu-lai").json()["messages"]
    # lượt lỗi (chỉ có câu hỏi), rồi lượt hỏi lại có đủ câu hỏi và câu trả lời
    assert [m["role"] for m in messages] == ["user", "user", "assistant"]
    assert messages[2]["answer"]["outcome"] == "answered"


def test_khach_hoi_loi_thi_khong_ghi_gi() -> None:
    client, engine = make_client(graph_factory=_down_graph)
    assert client.post("/invoke", json={"question": MIN_WAGE}).status_code == 503
    assert rows(engine, Message) == []


def test_resume_bi_tu_choi_409_thi_khong_ghi_cau_bo_sung() -> None:
    client, engine = make_client(happy())
    sign_up(client)
    sid = client.post("/invoke", json={"question": MIN_WAGE}).json()["session_id"]
    r = client.post("/resume", json={"session_id": sid, "reply": "thông tin thêm"})
    assert r.status_code == 409
    assert [m.role for m in rows(engine, Message)] == ["user", "assistant"]


class DiesAfterChat(ScriptedChat):
    """Trả lời theo kịch bản; hết kịch bản thì lỗi kết nối như GPU vừa tắt."""

    def _next(self, messages):  # noqa: ANN001, ANN202
        if self._i >= len(self.replies):
            raise APIConnectionError(request=httpx.Request("POST", "http://llm"))
        return super()._next(messages)


def test_resume_loi_khi_chay_thi_ghi_cau_bo_sung() -> None:
    # Hỏi tới lúc Agent hỏi lại (4 lượt LLM đầu của kịch bản HITL), rồi LLM tắt đúng lúc người dùng
    # gửi câu bổ sung
    deps = AgentDeps(
        settings=settings(max_iterations=1, hitl_enabled=True),
        retriever=StubRetriever(),
        llm=DiesAfterChat(replies=hitl_replies()[:4]),
        escalation_engine=None,
    )
    graph = build_agent_graph(deps, checkpointer=InMemorySaver())
    client, engine = make_client(graph_factory=lambda: graph)
    sign_up(client)
    first = client.post("/invoke", json={"question": MIN_WAGE}).json()
    assert first["awaiting_reply"] is True
    r = client.post("/resume", json={"session_id": first["session_id"], "reply": "ở Hà Nội"})
    assert r.status_code == 503
    user_turns = [m.content for m in rows(engine, Message) if m.role == "user"]
    assert user_turns == [MIN_WAGE, "ở Hà Nội"]


def test_khong_con_dong_hoi_thoai_rong_khi_hoi_loi() -> None:
    client, engine = make_client(graph_factory=_down_graph)
    sign_up(client)
    for i in range(3):
        client.post("/invoke", json={"question": f"Câu {i}", "session_id": f"s{i}"})
    convs = rows(engine, Conversation)
    assert len(convs) == 3 and all(c.title for c in convs)


class DiesAfterScript(ScriptedChat):
    """Trả theo kịch bản, hết kịch bản thì GPU tắt (lỗi kết nối): lượt chạy tiếp theo hỏng."""

    def _next(self, messages):  # noqa: ANN001, ANN202
        if self._i >= len(self.replies):
            raise APIConnectionError(request=httpx.Request("POST", "http://llm"))
        return super()._next(messages)


def pausing_graph():
    """Graph dừng hỏi lại ở lượt đầu rồi GPU tắt, để lượt bổ sung (`resume`) chạy lỗi."""
    deps = AgentDeps(
        settings=settings(max_iterations=1, hitl_enabled=True),
        retriever=StubRetriever(),
        llm=DiesAfterScript(replies=hitl_replies()[:4]),
        escalation_engine=None,
    )
    graph = build_agent_graph(deps, checkpointer=InMemorySaver())
    return lambda: graph


def test_resume_loi_thi_cap_nhat_dong_dang_cho_khong_ghi_cau_hoi_moi() -> None:
    # Review #129 vòng 2: câu bổ sung chạy lỗi không thành một "câu hỏi" mới trong query_logs, và
    # câu hỏi gốc không còn bị tính là người dùng bỏ đi
    client, engine = make_client(graph_factory=pausing_graph())
    client.post("/invoke", json={"question": MIN_WAGE, "session_id": "s-rl"})
    r = client.post("/resume", json={"session_id": "s-rl", "reply": "Hà Nội"})
    assert r.status_code == 503
    [row] = logs(engine)
    assert (row.question, row.reply, row.awaiting) == (MIN_WAGE, "Hà Nội", False)
    # Như mọi dòng lỗi: outcome NULL; câu từng hỏi lại vẫn nhận ra qua clarify_question
    assert row.error == "llm_down" and row.outcome is None and row.clarify_question


def test_resume_stream_loi_cung_cap_nhat_dong_dang_cho() -> None:
    client, engine = make_client(graph_factory=pausing_graph())
    client.post("/stream", json={"question": MIN_WAGE, "session_id": "s-rsl"})
    r = client.post("/resume/stream", json={"session_id": "s-rsl", "reply": "Hà Nội"})
    assert sse_events(r.text)[-1][0] == "error"
    [row] = logs(engine)
    assert (row.question, row.reply, row.awaiting, row.error) == (
        MIN_WAGE,
        "Hà Nội",
        False,
        "llm_down",
    )
