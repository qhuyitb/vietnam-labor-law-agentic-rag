"""State của graph: mọi node đọc và ghi vào đây, không giữ trạng thái riêng.

Hai nhóm trường:

- **Đầu vào và điều khiển**: câu hỏi, lịch sử hội thoại, nhãn phân loại, câu hỏi con, số vòng
  lặp, số lượt tool đã dùng, cache tool call. Ngân sách ba mức (đề cương mục 3.3) đếm ở đây.
- **Kết quả từng bước**: đoạn đã truy xuất (`retrieved`, sau lọc và rerank là `context`), mức chấm
  ngữ cảnh, bản nháp, trích dẫn đã kiểm, phê bình, câu trả lời cuối, và `outcome` — một trong bốn
  loại answered / clarify / refused / no_basis mà bảng đánh giá tách ra.

Passage giữ nguyên dạng pydantic (`tools.base.Passage`) vì checkpointer của LangGraph serialize
được pydantic; node nào cần dict thì tự `model_dump`. `tool_trace` ghi từng lời gọi để hàng đợi
leo thang và phân tích lỗi đọc lại được chuỗi tool.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field

from lawrag.tools.base import Passage

RouteLabel = Literal["legal", "out_of_scope", "ambiguous", "chitchat"]
Outcome = Literal["answered", "clarify", "refused", "no_basis"]
GradeLevel = Literal["sufficient", "ambiguous", "unusable"]
MissingKind = Literal["none", "cross_reference", "phrasing", "scope"]


class ChatTurn(TypedDict):
    role: Literal["user", "assistant"]
    content: str


class ToolCallRecord(BaseModel):
    """Một lượt gọi tool, để đếm ngân sách, phát hiện lặp và ghi vào hàng đợi leo thang."""

    model_config = ConfigDict(extra="forbid")

    name: str
    args: dict[str, Any]
    cached: bool = False
    iteration: int = 0
    summary: str = ""
    passages: int = 0


class Citation(BaseModel):
    """Trích dẫn trong câu trả lời, trỏ về đúng chunk đã đưa cho LLM; `verify_citations` kiểm."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    citation: str = Field(
        description="dạng hiển thị, ví dụ 'Khoản 1 Điều 98 Bộ luật Lao động 45/2019/QH14'"
    )
    quote: str = Field(default="", description="đoạn nguyên văn ngắn được dựa vào, nếu có")
    doc_id: str = ""
    source_url: str | None = None
    effective_status: str | None = None
    verified: bool = False


class Critique(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grounded: bool = Field(description="mọi ý trong câu trả lời đều có trong ngữ cảnh")
    complete: bool = Field(description="đã trả lời đủ các ý câu hỏi đặt ra")
    note: str = ""


def _extend(left: list[Any] | None, right: list[Any] | None) -> list[Any]:
    """Reducer nối danh sách; truyền None ở vế phải để xóa (dùng khi bỏ ngữ cảnh không dùng được)."""
    if right is None:
        return []
    return [*(left or []), *right]


def _add(left: int | None, right: int | None) -> int:
    return (left or 0) + (right or 0)


class State(TypedDict, total=False):
    # Đầu vào
    question: str
    chat_history: list[ChatTurn]
    clarification: str | None

    # Kết quả node gộp contextualize + route + plan
    standalone_question: str
    route_label: RouteLabel
    route_reason: str
    sub_questions: list[str]
    clarify_question: str | None
    needs_history: bool
    as_of: date | None

    # Truy xuất
    retrieved: Annotated[list[Passage], _extend]
    context: list[Passage]
    tool_trace: Annotated[list[ToolCallRecord], _extend]
    tool_call_count: Annotated[int, _add]
    tool_cache: dict[str, str]
    iteration: int
    retrieval_hint: str | None
    truncated: bool

    # Chấm ngữ cảnh và mở rộng
    retrieval_eval: GradeLevel | None
    grade_reason: str
    missing_kind: MissingKind
    warnings: Annotated[list[str], _extend]

    # Sinh và kiểm
    draft_answer: str
    citations: list[Citation]
    rejected_citations: list[Citation]
    regenerations: int
    generation_hint: str | None
    critique: Critique | None
    final_answer: str

    # Kết quả
    outcome: Outcome | None
    escalation_reason: str | None
    related_docs: list[dict[str, Any]]


def initial_state(question: str, chat_history: list[ChatTurn] | None = None) -> State:
    return State(
        question=question,
        chat_history=chat_history or [],
        clarification=None,
        as_of=None,
        retrieved=[],
        context=[],
        tool_trace=[],
        tool_call_count=0,
        tool_cache={},
        iteration=0,
        retrieval_hint=None,
        truncated=False,
        retrieval_eval=None,
        warnings=[],
        citations=[],
        rejected_citations=[],
        regenerations=0,
        generation_hint=None,
        critique=None,
        outcome=None,
        escalation_reason=None,
        related_docs=[],
    )
