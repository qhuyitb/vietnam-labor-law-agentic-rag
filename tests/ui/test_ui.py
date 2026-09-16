"""Giao diện: hàm dựng nội dung, parser SSE, và hai trang chạy bằng AppTest với backend giả."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from streamlit.testing.v1 import AppTest

from lawrag.ui.client import parse_sse
from lawrag.ui.render import citation_blocks, escalations_csv, status_lines, step_line

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "src/lawrag/ui/app.py"
ADMIN = ROOT / "src/lawrag/ui/pages/1_Quan_tri.py"

ANSWER = {
    "thread_id": "t1",
    "outcome": "answered",
    "answer": "Ít nhất 150% [1].",
    "interrupt": None,
    "citations": [
        {
            "chunk_id": "139264:98",
            "citation": "Điều 98 Bộ luật Lao động 45/2019/QH14",
            "quote": "ít nhất bằng 150%",
            "source_url": "https://vbpl.vn/x--139264",
            "effective_status": "in_force",
            "text": "Làm thêm giờ vào ngày thường ít nhất bằng 150%.",
        }
    ],
    "warnings": ["cảnh báo A"],
    "related_docs": [],
    "trace": [
        {
            "name": "search_legal",
            "args": {"query": "x"},
            "cached": False,
            "iteration": 0,
            "summary": "1 đoạn",
        }
    ],
    "iterations": 0,
    "tool_calls": 1,
    "latency_ms": 12,
    "query_log_id": 1,
}


class FakeBackend:
    def __init__(self, *, interrupt_first: bool = False):
        self.interrupt_first = interrupt_first
        self.calls: list[tuple[str, Any]] = []

    def health(self) -> dict[str, Any]:
        return {"status": "ok", "llm_ready": True, "llm_error": None}

    def status(self) -> dict[str, Any]:
        return {
            "snapshot_date": "2026-09-14",
            "documents": 2,
            "articles": 1,
            "clauses": 1,
            "chunks": 6,
            "validity_conflicts": 1,
            "escalations_open": 1,
            "llm_ready": False,
            "llm_error": "GPU tắt",
        }

    def invoke(self, question: str, *, thread_id: str | None, chat_history: list) -> dict[str, Any]:
        self.calls.append(("invoke", question))
        if self.interrupt_first and not any(c[0] == "resume" for c in self.calls):
            return {**ANSWER, "outcome": None, "answer": "", "interrupt": "Hình thức chấm dứt?"}
        return ANSWER

    def stream(self, question: str, *, thread_id: str | None, chat_history: list):
        self.calls.append(("stream", question))
        yield "start", {"thread_id": "t1"}
        yield "step", {"node": "intake", "label": "Hiểu câu hỏi", "route_label": "legal"}
        yield "answer", ANSWER

    def resume(self, thread_id: str, answer: str) -> dict[str, Any]:
        self.calls.append(("resume", answer))
        return ANSWER

    def escalations(self, *, reason=None, resolved=None, limit=200) -> list[dict[str, Any]]:
        rows = [
            {
                "id": 1,
                "question": "Thông tư 9 nói gì?",
                "reason": "missing_document",
                "missing_doc_ref": "Thông tư 9/2030",
                "resolved": False,
                "created_at": "2026-09-16T10:00:00",
                "retrieved_context": "",
                "tool_trace": "[]",
            },
            {
                "id": 2,
                "question": "câu lạ",
                "reason": "retrieval_miss",
                "missing_doc_ref": None,
                "resolved": True,
                "created_at": None,
                "retrieved_context": None,
                "tool_trace": None,
            },
        ]
        if reason:
            rows = [r for r in rows if r["reason"] == reason]
        if resolved is not None:
            rows = [r for r in rows if r["resolved"] == resolved]
        return rows

    def resolve(self, escalation_id: int) -> dict[str, Any]:
        self.calls.append(("resolve", escalation_id))
        return {"id": escalation_id, "resolved": True}


def test_citation_blocks_to_dam_quote_va_nhan_hieu_luc() -> None:
    blocks = citation_blocks(ANSWER)
    assert blocks[0]["status"] == "còn hiệu lực" and blocks[0]["url"].endswith("139264")
    assert "**ít nhất bằng 150%**" in blocks[0]["text"]


def test_step_line_va_status_lines_va_csv() -> None:
    assert (
        step_line({"label": "Kiểm trích dẫn", "verified": 1, "rejected": 0})
        == "**Kiểm trích dẫn** — trích dẫn đúng 1, loại 0"
    )
    lines = dict(status_lines({"chunks": None, "llm_ready": False, "llm_error": "GPU tắt"}))
    assert lines["Chunk trong Qdrant"] == "không nối được" and lines["LLM"] == "chưa: GPU tắt"
    csv_text = escalations_csv(FakeBackend().escalations())
    assert "Thiếu văn bản trong kho" in csv_text and csv_text.count("\n") == 3


def test_parse_sse_ghep_dong_va_bo_dong_hong() -> None:
    raw = [
        "event: start",
        'data: {"thread_id": "t"}',
        "",
        "event: step",
        "data: hỏng",
        "",
        "event: answer",
        'data: {"a": 1}',
        "",
    ]
    assert list(parse_sse(iter(raw))) == [("start", {"thread_id": "t"}), ("answer", {"a": 1})]


def _run_chat(backend: FakeBackend, text: str, *, stream: bool = True) -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.session_state["client"] = backend
    at.session_state["use_stream"] = stream
    at.run()
    at.chat_input[0].set_value(text).run()
    return at


def test_trang_chat_hien_cau_tra_loi_trich_dan_va_canh_bao() -> None:
    backend = FakeBackend()
    at = _run_chat(backend, "làm thêm giờ?", stream=False)
    assert backend.calls == [("invoke", "làm thêm giờ?")]
    body = "\n".join(m.value for m in at.markdown)
    assert "Ít nhất 150%" in body and "vbpl.vn" in body
    assert any("cảnh báo A" in w.value for w in at.warning)
    assert any("không thay thế" in c.value for c in at.caption)
    assert not at.exception


def test_trang_chat_streaming_goi_stream_va_luu_lich_su() -> None:
    backend = FakeBackend()
    at = _run_chat(backend, "câu hỏi", stream=True)
    assert backend.calls[0][0] == "stream"
    assert [m["role"] for m in at.session_state["messages"]] == ["user", "assistant"]
    assert not at.exception


def test_trang_chat_dung_cho_hoi_lai_roi_resume() -> None:
    backend = FakeBackend(interrupt_first=True)
    at = _run_chat(backend, "bị đuổi", stream=False)
    assert at.session_state["pending_interrupt"] == "Hình thức chấm dứt?"
    assert any("cần thêm thông tin" in i.value for i in at.info)

    at.chat_input[0].set_value("công ty cho nghỉ").run()
    assert backend.calls[-1] == ("resume", "công ty cho nghỉ")
    assert at.session_state["pending_interrupt"] is None and not at.exception


def test_trang_quan_tri_hien_trang_thai_va_leo_thang() -> None:
    backend = FakeBackend()
    at = AppTest.from_file(str(ADMIN), default_timeout=30)
    at.session_state["client"] = backend
    at.run()
    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Văn bản"] == "2" and metrics["LLM"].startswith("chưa")
    assert any("1 mục" in c.value for c in at.caption)  # chỉ mục chưa xử lý
    at.button[0].click().run()
    assert ("resolve", 1) in backend.calls
