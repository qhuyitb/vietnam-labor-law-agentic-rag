"""`AgentService`: bọc graph đã compile cho API và CLI dùng chung.

Việc của service, ngoài gọi graph:
- **Checkpointer** `SqliteSaver` trên một kết nối sqlite3 dùng chung (HITL cần checkpoint để
  resume); đường nâng cấp là `PostgresSaver` với cùng interface.
- **Ghi vận hành**: mỗi câu hỏi một dòng `query_logs`; câu không trả lời được thêm một dòng
  `escalations` (qua `AgentDeps.escalate`), nối với `query_log_id`.
- **Langfuse** khi có khóa trong `.env`: gắn `api/tracing.py::LangfuseTracer` (client SDK v2 cấp
  thấp, vì server tự host là v2) vào mọi lượt chạy, id trace ghi vào `query_logs.trace_id`.
- **Khởi động được khi GPU tắt**: `from_settings` không dựng mô hình ngay; lần gọi đầu mới dựng,
  lỗi được giữ lại để API trả 503 kèm thông báo rõ thay vì chết lúc khởi động.
"""

from __future__ import annotations

import sqlite3
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from langchain_core.callbacks import UsageMetadataCallbackHandler
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.types import Command
from sqlalchemy.orm import Session

from lawrag.agent.deps import AgentDeps
from lawrag.agent.graph import build_baseline_graph, build_graph
from lawrag.agent.state import State, initial_state
from lawrag.api.schemas import AnswerResponse, CitationOut, ToolStep
from lawrag.api.tracing import LangfuseTracer, make_client
from lawrag.config import Settings
from lawrag.storage.models import Escalation, QueryLog

CHECKPOINT_FILE = "checkpoints.sqlite"

# Tên node hiển thị cho người dùng khi streaming từng bước
NODE_LABELS: dict[str, str] = {
    "intake": "Hiểu câu hỏi và phân loại",
    "agent_retrieve": "Truy xuất điều luật (Agent chọn tool)",
    "budget_note": "Kiểm tra ngân sách",
    "filter_validity": "Lọc hiệu lực",
    "rerank": "Xếp hạng lại",
    "grade_context": "Chấm ngữ cảnh",
    "expand_or_rewrite": "Mở rộng / viết lại truy vấn",
    "generate": "Soạn câu trả lời",
    "verify_citations": "Kiểm trích dẫn",
    "self_critique": "Tự kiểm",
    "critique_updates": "Tự kiểm",
    "finalize": "Hoàn tất",
    "refuse": "Từ chối (ngoài phạm vi)",
    "chitchat": "Trả lời xã giao",
    "clarify": "Hỏi lại người dùng",
    "clarify_hint": "Ghi nhận bổ sung",
    "baseline_retrieve": "Truy xuất một lượt",
}


# Các kiểu pydantic nằm trong State; checkpointer phải được phép deserialize chúng.
ALLOWED_MSGPACK_MODULES = [
    ("lawrag.tools.base", "Passage"),
    ("lawrag.agent.state", "ToolCallRecord"),
    ("lawrag.agent.state", "Citation"),
    ("lawrag.agent.state", "Critique"),
]


def checkpoint_serde() -> JsonPlusSerializer:
    return JsonPlusSerializer(allowed_msgpack_modules=ALLOWED_MSGPACK_MODULES)


def open_checkpointer(path: Path) -> BaseCheckpointSaver:
    """SqliteSaver trên file; `check_same_thread=False` vì FastAPI chạy handler ở thread pool."""
    from langgraph.checkpoint.sqlite import SqliteSaver

    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    return SqliteSaver(conn, serde=checkpoint_serde())


@dataclass
class AgentService:
    settings: Settings
    deps: AgentDeps | None = None
    checkpointer: BaseCheckpointSaver | None = None
    session_factory: Callable[[], Session] | None = None
    baseline: bool = False
    build_deps: Callable[[], AgentDeps] | None = None
    # Dựng client Langfuse; None thì dựng từ khóa trong config. Test truyền client giả vào đây.
    langfuse_factory: Callable[[], Any] | None = None
    _langfuse: Any = field(default=None, init=False, repr=False)
    _graph: Any = field(default=None, init=False, repr=False)
    _error: str | None = field(default=None, init=False)
    _pending_log: dict[str, int] = field(default_factory=dict, init=False, repr=False)

    # ---- dựng ----------------------------------------------------------------

    @classmethod
    def from_settings(cls, settings: Settings, *, baseline: bool = False) -> AgentService:
        """Dựng lười: mô hình chỉ nạp ở lần gọi đầu, để service khởi động được khi GPU tắt."""
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        engine = create_engine(settings.postgres_dsn)
        service = cls(
            settings=settings,
            session_factory=sessionmaker(engine),
            checkpointer=open_checkpointer(settings.data_dir / CHECKPOINT_FILE),
            baseline=baseline,
        )
        service.build_deps = lambda: AgentDeps.from_settings(
            settings, escalate=service.record_escalation
        )
        return service

    @property
    def ready(self) -> bool:
        return self.deps is not None and self._error is None

    @property
    def error(self) -> str | None:
        return self._error

    def graph(self) -> Any:
        if self._graph is not None:
            return self._graph
        if self.deps is None:
            if self.build_deps is None:
                raise RuntimeError("chưa có AgentDeps và không có cách dựng")
            try:
                self.deps = self.build_deps()
            except Exception as exc:  # noqa: BLE001 - muốn giữ thông báo cho endpoint
                self._error = f"{type(exc).__name__}: {exc}"
                raise RuntimeError(
                    "Không dựng được Agent (LLM / Qdrant / PostgreSQL chưa sẵn sàng): "
                    + self._error
                ) from exc
        self.deps.escalate = self.record_escalation
        builder = build_baseline_graph if self.baseline else build_graph
        self._graph = builder(self.deps, checkpointer=self.checkpointer)
        self._error = None
        return self._graph

    # ---- Langfuse ------------------------------------------------------------

    def _tracer(self, thread_id: str, question: str) -> LangfuseTracer | None:
        """Tracer cho một lần chạy; None khi chưa cấu hình khóa Langfuse hoặc dựng client lỗi."""
        if self._langfuse is None:
            s = self.settings
            if self.langfuse_factory is not None:
                self._langfuse = self.langfuse_factory()
            elif s.langfuse_public_key and s.langfuse_secret_key:
                try:
                    self._langfuse = make_client(
                        s.langfuse_public_key, s.langfuse_secret_key, s.langfuse_host
                    )
                except Exception:  # noqa: BLE001 - thiếu SDK hay sai khóa thì chạy không trace
                    return None
            else:
                return None
        return LangfuseTracer(self._langfuse, thread_id=thread_id, question=question)

    def _config(
        self, thread_id: str, question: str = ""
    ) -> tuple[dict[str, Any], UsageCounter, LangfuseTracer | None]:
        """Config cho một lượt chạy: thread của checkpointer, tracer Langfuse (nếu có), bộ đếm token."""
        usage = UsageCounter()
        tracer = self._tracer(thread_id, question)
        callbacks: list[Any] = [usage] if tracer is None else [tracer, usage]
        return {"configurable": {"thread_id": thread_id}, "callbacks": callbacks}, usage, tracer

    # ---- chạy ----------------------------------------------------------------

    def ask(
        self, question: str, *, thread_id: str | None = None, chat_history: list | None = None
    ) -> AnswerResponse:
        thread_id = thread_id or uuid.uuid4().hex
        started = time.perf_counter()
        config, usage, tracer = self._config(thread_id, question)
        state = self.graph().invoke(initial_state(question, chat_history), config=config)
        return self._finish(state, thread_id, question, started, usage, tracer)

    def resume(self, thread_id: str, answer: str) -> AnswerResponse:
        started = time.perf_counter()
        config, usage, tracer = self._config(thread_id)
        state = self.graph().invoke(Command(resume=answer), config=config)
        question = state.get("question", "")
        return self._finish(state, thread_id, question, started, usage, tracer)

    def stream(
        self, question: str, *, thread_id: str | None = None, chat_history: list | None = None
    ) -> Iterator[dict[str, Any]]:
        """Từng bước của graph dưới dạng sự kiện; sự kiện cuối là câu trả lời đầy đủ."""
        thread_id = thread_id or uuid.uuid4().hex
        started = time.perf_counter()
        graph = self.graph()
        config, usage, tracer = self._config(thread_id, question)
        yield {"event": "start", "data": {"thread_id": thread_id}}
        for update in graph.stream(
            initial_state(question, chat_history), config=config, stream_mode="updates"
        ):
            for node, payload in update.items():
                if node == "__interrupt__":
                    continue
                yield {
                    "event": "step",
                    "data": {
                        "node": node,
                        "label": NODE_LABELS.get(node, node),
                        **_step_summary(node, payload),
                    },
                }
        state = graph.get_state(config).values
        response = self._finish(state, thread_id, question, started, usage, tracer)
        yield {"event": "answer", "data": response.model_dump(mode="json")}

    # ---- ghi vận hành ------------------------------------------------------------

    def _finish(
        self,
        state: State,
        thread_id: str,
        question: str,
        started: float,
        usage: UsageCounter | None = None,
        tracer: LangfuseTracer | None = None,
    ) -> AnswerResponse:
        latency_ms = int((time.perf_counter() - started) * 1000)
        interrupt_q = _interrupt_question(state, self.graph(), thread_id)
        if tracer is not None:
            tracer.finish(dict(state), interrupted=interrupt_q)
        response = _to_response(state, thread_id, latency_ms, interrupt_q)
        tokens = usage.totals() if usage else {}
        response.llm_calls = tokens.get("llm_calls", 0)
        response.prompt_tokens = tokens.get("prompt_tokens", 0)
        response.completion_tokens = tokens.get("completion_tokens", 0)
        if interrupt_q is None:
            response.query_log_id = self._record_query(
                state,
                question,
                latency_ms,
                tracer.trace_id if tracer else thread_id,
                tokens,
                thread_id=thread_id,
            )
        return response

    def _record_query(
        self,
        state: State,
        question: str,
        latency_ms: int,
        trace_id: str,
        tokens: dict[str, int] | None = None,
        *,
        thread_id: str,
    ) -> int | None:
        if self.session_factory is None:
            return None
        tokens = tokens or {}
        with self.session_factory() as session:
            row = QueryLog(
                question=question,
                standalone_question=state.get("standalone_question"),
                route_label=state.get("route_label"),
                outcome=state.get("outcome") or "no_basis",
                iterations=state.get("iteration", 0),
                tool_calls=state.get("tool_call_count", 0),
                llm_calls=tokens.get("llm_calls", 0),
                prompt_tokens=tokens.get("prompt_tokens", 0),
                completion_tokens=tokens.get("completion_tokens", 0),
                latency_ms=latency_ms,
                citation_count=len(state.get("citations", [])),
                trace_id=trace_id,
            )
            session.add(row)
            session.flush()
            log_id = row.id
            # Leo thang được ghi trong lúc graph chạy, chưa biết query_log_id; nối lại ở đây
            pending = self._pending_log.pop(thread_id, None) or self._pending_log.pop("", None)
            if pending is not None:
                esc = session.get(Escalation, pending)
                if esc is not None:
                    esc.query_log_id = log_id
            session.commit()
            return log_id

    def record_escalation(self, payload: dict[str, Any]) -> None:
        """Hàm truyền vào `AgentDeps.escalate`; ghi bảng `escalations` ngay khi graph kết thúc no_basis."""
        if self.session_factory is None:
            return
        with self.session_factory() as session:
            row = Escalation(
                question=payload.get("question", ""),
                reason=payload.get("reason", "retrieval_miss"),
                missing_doc_ref=payload.get("missing_doc_ref"),
                retrieved_context=payload.get("retrieved_context"),
                tool_trace=payload.get("tool_trace"),
            )
            session.add(row)
            session.commit()
            self._pending_log[""] = row.id


# ---- tiện ích ------------------------------------------------------------------


class UsageCounter(UsageMetadataCallbackHandler):
    """Đếm số lượt LLM và token của một lần chạy; mô hình không báo usage thì token bằng 0."""

    def __init__(self) -> None:
        super().__init__()
        self.llm_calls = 0

    def on_llm_end(self, response: Any, **kwargs: Any) -> None:  # noqa: ANN401 - chữ ký callback
        self.llm_calls += 1
        super().on_llm_end(response, **kwargs)

    def totals(self) -> dict[str, int]:
        prompt = completion = 0
        for meta in self.usage_metadata.values():
            prompt += int(meta.get("input_tokens", 0) or 0)
            completion += int(meta.get("output_tokens", 0) or 0)
        return {
            "llm_calls": self.llm_calls,
            "prompt_tokens": prompt,
            "completion_tokens": completion,
        }


def _step_summary(node: str, payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    out: dict[str, Any] = {}
    if node == "intake":
        out["route_label"] = payload.get("route_label")
        out["standalone_question"] = payload.get("standalone_question")
    elif node in ("agent_retrieve", "baseline_retrieve"):
        out["tools"] = [t.summary for t in payload.get("tool_trace", [])]
        out["passages"] = len(payload.get("retrieved", []) or [])
    elif node in ("filter_validity", "rerank"):
        out["kept"] = len(payload.get("context", []) or [])
    elif node == "grade_context":
        out["level"] = payload.get("retrieval_eval")
        out["reason"] = payload.get("grade_reason")
    elif node == "verify_citations":
        out["verified"] = len(payload.get("citations", []) or [])
        out["rejected"] = len(payload.get("rejected_citations", []) or [])
    elif node == "finalize":
        out["outcome"] = payload.get("outcome")
    return out


def _interrupt_question(state: State, graph: Any, thread_id: str) -> str | None:
    """Câu hỏi lại nếu graph đang dừng ở interrupt; đọc từ kết quả invoke hoặc từ checkpoint."""
    items = state.get("__interrupt__") if isinstance(state, dict) else None
    if not items:
        try:
            snapshot = graph.get_state({"configurable": {"thread_id": thread_id}})
        except Exception:  # noqa: BLE001 - không có checkpointer thì không có interrupt
            return None
        items = getattr(snapshot, "interrupts", None) or []
    for item in items:
        value = getattr(item, "value", item)
        if isinstance(value, dict) and value.get("question"):
            return str(value["question"])
    return None


def _to_response(
    state: State, thread_id: str, latency_ms: int, interrupt_q: str | None
) -> AnswerResponse:
    by_id = {p.chunk_id: p for p in state.get("context", [])}
    citations = [
        CitationOut(
            chunk_id=c.chunk_id,
            citation=c.citation,
            quote=c.quote,
            doc_id=c.doc_id,
            source_url=c.source_url,
            effective_status=c.effective_status,
            text=by_id[c.chunk_id].text if c.chunk_id in by_id else "",
        )
        for c in state.get("citations", [])
    ]
    return AnswerResponse(
        thread_id=thread_id,
        outcome=None if interrupt_q else state.get("outcome"),
        answer=state.get("final_answer", "") if not interrupt_q else "",
        interrupt=interrupt_q,
        standalone_question=state.get("standalone_question"),
        route_label=state.get("route_label"),
        citations=citations,
        warnings=list(state.get("warnings", [])),
        related_docs=list(state.get("related_docs", [])),
        trace=[
            ToolStep(
                name=t.name, args=t.args, cached=t.cached, iteration=t.iteration, summary=t.summary
            )
            for t in state.get("tool_trace", [])
        ],
        iterations=state.get("iteration", 0),
        tool_calls=state.get("tool_call_count", 0),
        latency_ms=latency_ms,
    )
