"""State của graph Agentic RAG: mọi node đọc và ghi qua đây, không giữ trạng thái riêng.

Một câu hỏi đi qua graph như sau, mỗi bước ghi vào trường tương ứng:

    contextualize / route / plan   standalone_question, route_label, sub_questions, clarify_question
    agent_retrieve (ReAct)         retrieved, tool_trace, tool_cache, tool_call_count, truncated
    filter_validity, rerank        context (lọc và xếp lại từ retrieved), warnings
    grade_context                  retrieval_eval, missing_kind
    expand_or_rewrite              iteration (mỗi vòng truy xuất ngoài cộng 1)
    generate                       draft_answer, citations
    verify_citations               citations, rejected_citations, regenerations
    self_critique                  critique, final_answer
    mọi nhánh kết thúc             outcome, escalation_reason, related_docs

Hai danh sách đoạn văn tách riêng: `retrieved` cộng dồn mọi đoạn các tool trả về (giữ dấu vết đã
truy xuất những gì), còn `context` là danh sách sau lọc hiệu lực và rerank, node nào ghi thì ghi
cả danh sách. Vì vậy chỉ `retrieved`, `tool_trace`, `warnings` dùng reducer cộng dồn; trả `None`
cho chúng là xóa (dùng khi bỏ ngữ cảnh không dùng được rồi truy xuất lại).

Giá trị phải tuần tự hóa được để PostgresSaver lưu checkpoint, nên chỉ dùng kiểu cơ bản và
pydantic model. Ngân sách gọi tool (4 / 3 vòng / 12) nằm trong `config.py`; state chỉ giữ bộ đếm.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field

from lawrag.tools.base import Passage

# Nhãn của node route, cùng bộ giá trị với `expected_route` trong bộ kiểm thử (đề cương mục 3.5)
RouteLabel = Literal["retrieve", "refuse", "clarify"]

# Kết quả chấm ngữ cảnh ba mức kiểu CRAG: đủ để trả lời / mơ hồ / không dùng được
RetrievalEval = Literal["correct", "ambiguous", "incorrect"]

# Ngữ cảnh thiếu vì đâu, để expand_or_rewrite chọn hướng: đi multi-hop theo tham chiếu chéo, viết
# lại truy vấn khi diễn đạt lệch, hay dừng vì nằm ngoài kho
MissingKind = Literal["none", "cross_reference", "phrasing", "scope"]

# Bốn loại kết quả đầu ra; bảng kết quả đánh giá tách theo bốn loại này
Outcome = Literal["answered", "clarify", "refused", "no_basis"]


class ChatTurn(BaseModel):
    """Một lượt trong lịch sử hội thoại, đủ để node contextualize viết lại câu hỏi nối tiếp."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    role: Literal["user", "assistant"]
    content: str


class ToolCallRecord(BaseModel):
    """Một lượt gọi tool: để đếm ngân sách, phát hiện lặp và lưu vào hàng đợi leo thang."""

    model_config = ConfigDict(extra="forbid")

    name: str
    args: dict[str, Any]
    iteration: int = 0
    cached: bool = False  # lượt gọi trùng, trả từ cache
    passages: int = 0  # số đoạn văn tool trả về
    summary: str = ""


class Citation(BaseModel):
    """Một trích dẫn trong câu trả lời, trỏ về đúng đoạn đã đưa cho LLM.

    `quote` là đoạn nguyên văn câu trả lời dựa vào; node verify_citations kiểm `passage_id` có
    trong ngữ cảnh và `quote` có nằm trong đoạn đó, không cần LLM, rồi đặt `verified`.
    """

    model_config = ConfigDict(extra="forbid")

    passage_id: str
    doc_id: str
    citation: str = Field(
        default="",
        description="dạng hiển thị, ví dụ 'Khoản 1 Điều 98 Bộ luật Lao động 45/2019/QH14'",
    )
    doc_num: str | None = None
    article_number: str | None = None
    clause_number: str | None = None
    quote: str = ""
    source_url: str | None = None
    verified: bool = False


class Critique(BaseModel):
    """Kết quả node self_critique: câu trả lời có bám ngữ cảnh và trả lời đủ câu hỏi không."""

    model_config = ConfigDict(extra="forbid")

    grounded: Literal["full", "partial", "none"]
    complete: bool
    feedback: str = Field(default="", description="điều cần sửa, để trống nếu đạt")


def _extend(left: list[Any] | None, right: list[Any] | None) -> list[Any]:
    """Reducer nối danh sách; vế phải là None thì xóa sạch."""
    if right is None:
        return []
    return [*(left or []), *right]


class State(TypedDict, total=False):
    # Đầu vào
    question: str
    chat_history: list[ChatTurn]

    # contextualize / route / plan (một lượt gọi LLM)
    standalone_question: str
    route_label: RouteLabel
    sub_questions: list[str]
    clarify_question: str | None

    # Truy xuất
    retrieved: Annotated[list[Passage], _extend]
    context: list[Passage]
    tool_trace: Annotated[list[ToolCallRecord], _extend]
    tool_cache: dict[str, str]
    tool_call_count: int
    iteration: int
    truncated: bool  # một vòng bị cắt vì chạm ngân sách tool

    # Chấm ngữ cảnh
    retrieval_eval: RetrievalEval
    missing_kind: MissingKind
    warnings: Annotated[list[str], _extend]

    # Sinh và kiểm tra câu trả lời
    draft_answer: str
    citations: list[Citation]
    rejected_citations: list[Citation]
    regenerations: int
    critique: Critique
    final_answer: str

    # Kết thúc
    outcome: Outcome
    escalation_reason: str | None
    # Văn bản liên quan liệt kê khi không đủ căn cứ (CLAUDE.md: không trả lời bằng kiến thức nội tại)
    related_docs: list[str]


def new_state(question: str, chat_history: list[ChatTurn] | None = None) -> State:
    """State ban đầu của một câu hỏi: bộ đếm về 0, danh sách rỗng, chưa có kết quả."""
    return State(
        question=question,
        chat_history=list(chat_history or []),
        sub_questions=[],
        clarify_question=None,
        retrieved=[],
        context=[],
        tool_trace=[],
        tool_cache={},
        tool_call_count=0,
        iteration=0,
        truncated=False,
        warnings=[],
        citations=[],
        rejected_citations=[],
        regenerations=0,
        escalation_reason=None,
        related_docs=[],
    )
