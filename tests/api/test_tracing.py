"""Tracer Langfuse: node thành span, lượt LLM thành generation có token, tool thành event, lỗi không lan ra."""

from __future__ import annotations

import inspect
from typing import Any

from langchain_core.messages import AIMessage
from sqlalchemy import select

from lawrag.agent.nodes.generate import Answer, CitationDraft
from lawrag.agent.nodes.grade import Grade
from lawrag.agent.nodes.intake import IntakeResult
from lawrag.agent.state import Critique
from lawrag.storage.models import QueryLog

Q = "Người lao động làm thêm giờ ngày thường được trả bao nhiêu?"


class FakeObservation:
    """Ghi lại mọi lời gọi; span/generation/event lồng nhau như client Langfuse v2."""

    def __init__(self, kind: str, **kwargs: Any) -> None:
        self.kind = kind
        self.kwargs = kwargs
        self.children: list[FakeObservation] = []
        self.ended: dict[str, Any] | None = None
        self.updates: list[dict[str, Any]] = []

    def span(self, **kwargs: Any) -> FakeObservation:
        child = FakeObservation("span", **kwargs)
        self.children.append(child)
        return child

    def generation(self, **kwargs: Any) -> FakeObservation:
        child = FakeObservation("generation", **kwargs)
        self.children.append(child)
        return child

    def event(self, **kwargs: Any) -> FakeObservation:
        child = FakeObservation("event", **kwargs)
        self.children.append(child)
        return child

    def end(self, **kwargs: Any) -> None:
        self.ended = kwargs

    def update(self, **kwargs: Any) -> None:
        self.updates.append(kwargs)

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


class FakeLangfuse:
    def __init__(self) -> None:
        self.traces: list[FakeObservation] = []
        self.flushed = 0

    def trace(self, **kwargs: Any) -> FakeObservation:
        t = FakeObservation("trace", **kwargs)
        self.traces.append(t)
        return t

    def flush(self) -> None:
        self.flushed += 1


class BrokenLangfuse(FakeLangfuse):
    def trace(self, **kwargs: Any) -> FakeObservation:
        raise ConnectionError("Langfuse tắt")


def call(name: str, args: dict, cid: str) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": cid}])


def script() -> list:
    return [
        IntakeResult(standalone_question=Q, route_label="legal"),
        call("search_legal", {"query": "làm thêm giờ"}, "c1"),
        AIMessage(content="ĐỦ"),
        Grade(level="sufficient"),
        Answer(answer="Ít nhất 150% [1].", citations=[CitationDraft(ref=1, quote="làm thêm giờ")]),
        Critique(grounded=True, complete=True),
    ]


def test_trace_mot_cau_hoi_co_span_node_generation_va_event_tool(make_service) -> None:
    client = FakeLangfuse()
    service = make_service(script())
    service.langfuse_factory = lambda: client

    response = service.ask("làm thêm giờ?", thread_id="t-1")
    assert response.outcome == "answered"

    [trace] = client.traces
    assert trace.kwargs["session_id"] == "t-1" and trace.kwargs["name"] == "làm thêm giờ?"
    nodes = [o.kwargs["name"] for o in trace.walk() if o.kind == "span"]
    assert {"intake", "agent_retrieve", "grade_context", "generate", "finalize"} <= set(nodes)
    assert all(o.ended is not None for o in trace.walk() if o.kind == "span")

    # Hai lượt ReAct đi qua chat model nên thành generation, nằm dưới span agent_retrieve
    retrieve = next(
        o for o in trace.walk() if o.kind == "span" and o.kwargs["name"] == "agent_retrieve"
    )
    gens = [c for c in retrieve.children if c.kind == "generation"]
    assert len(gens) == 2
    assert gens[0].ended["usage"] == {"input": 10, "output": 5, "unit": "TOKENS"}
    assert gens[0].ended["output"]["tool_calls"][0]["name"] == "search_legal"

    events = [o for o in trace.children if o.kind == "event"]
    assert [e.kwargs["name"] for e in events] == ["tool:search_legal"]
    meta = trace.updates[-1]["metadata"]
    assert meta["outcome"] == "answered" and meta["tool_calls"] == 1
    assert client.flushed == 1

    with service.session_factory() as s:
        log = s.scalars(select(QueryLog)).one()
        assert log.trace_id == trace.kwargs["id"]


def test_langfuse_loi_thi_van_tra_loi_binh_thuong(make_service) -> None:
    service = make_service(script())
    service.langfuse_factory = BrokenLangfuse
    response = service.ask("làm thêm giờ?")
    assert response.outcome == "answered" and response.query_log_id is not None


def test_khong_co_khoa_thi_khong_trace(make_service) -> None:
    service = make_service(script())
    assert service._tracer("t", "q") is None


def test_client_sdk_v2_nhan_dung_tham_so_tracer_dung() -> None:
    """Chốt phiên bản: tracer gọi đúng chữ ký của client Langfuse v2 đang cài."""
    from langfuse import Langfuse
    from langfuse.client import (
        StatefulClient,
        StatefulGenerationClient,
        StatefulSpanClient,
        StatefulTraceClient,
    )

    def params(fn) -> set[str]:
        return set(inspect.signature(fn).parameters)

    assert {"id", "name", "session_id", "input"} <= params(Langfuse.trace)
    assert {"name", "metadata"} <= params(StatefulClient.span)
    assert {"name", "model", "input", "model_parameters"} <= params(StatefulClient.generation)
    assert {"name", "input", "output", "metadata"} <= params(StatefulClient.event)
    assert {"output", "usage"} <= params(StatefulGenerationClient.end)
    assert {"output", "level", "status_message"} <= params(StatefulSpanClient.end)
    assert {"input", "output", "metadata", "tags"} <= params(StatefulTraceClient.update)
