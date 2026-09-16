"""Hợp đồng JSON của API: yêu cầu hỏi / resume, và câu trả lời trả về UI.

Câu trả lời mang đủ để UI hiển thị trích dẫn có nguyên văn, link vbpl.vn và trạng thái hiệu lực
(đề cương GĐ 5), cùng `trace` các bước để minh bạch với người dùng. `interrupt` khác None nghĩa là
Agent đang hỏi lại: UI hiện câu hỏi đó và gọi `/resume` với cùng `thread_id`.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ChatTurnIn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=2, max_length=2000)
    thread_id: str | None = Field(default=None, description="để trống thì tạo mới")
    chat_history: list[ChatTurnIn] = Field(default_factory=list)


class ResumeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thread_id: str
    answer: str = Field(min_length=1, max_length=2000)


class CitationOut(BaseModel):
    chunk_id: str
    citation: str
    quote: str = ""
    doc_id: str = ""
    source_url: str | None = None
    effective_status: str | None = None
    text: str = Field(default="", description="nguyên văn đoạn được trích, để UI hiển thị")


class ToolStep(BaseModel):
    name: str
    args: dict[str, Any]
    cached: bool
    iteration: int
    summary: str


class AnswerResponse(BaseModel):
    thread_id: str
    outcome: Literal["answered", "clarify", "refused", "no_basis"] | None
    answer: str
    interrupt: str | None = Field(
        default=None, description="câu hỏi lại khi Agent dừng chờ người dùng"
    )
    standalone_question: str | None = None
    route_label: str | None = None
    citations: list[CitationOut] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    related_docs: list[dict[str, Any]] = Field(default_factory=list)
    trace: list[ToolStep] = Field(default_factory=list)
    iterations: int = 0
    tool_calls: int = 0
    latency_ms: int = 0
    llm_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    query_log_id: int | None = None


class EscalationOut(BaseModel):
    id: int
    question: str
    reason: str
    missing_doc_ref: str | None = None
    retrieved_context: str | None = None
    tool_trace: str | None = None
    resolved: bool
    created_at: str | None = None


class CorpusStatus(BaseModel):
    snapshot_date: str | None = None
    documents: int = 0
    articles: int = 0
    clauses: int = 0
    chunks: int | None = Field(
        default=None, description="số point trong Qdrant, None nếu không nối được"
    )
    validity_conflicts: int = 0
    escalations_open: int = 0
    llm_ready: bool = False
    llm_error: str | None = None
