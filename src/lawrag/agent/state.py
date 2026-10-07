"""State của graph Agentic RAG: mọi node đọc và ghi qua đây.

Một câu hỏi đi qua graph như sau, mỗi bước ghi vào trường tương ứng:

    contextualize / route / plan   standalone_question, route_label, sub_questions
    agent_retrieve (ReAct)         retrieved_chunks, tool_call_count
    filter_validity, rerank        retrieved_chunks (lọc và xếp lại, thay cả danh sách)
    grade_context                  retrieval_eval
    expand_or_rewrite              iteration (mỗi vòng truy xuất ngoài cộng 1)
    generate                       draft_answer, citations
    verify_citations               citations (bỏ trích dẫn không đối chiếu được)
    self_critique                  critique, final_answer
    mọi nhánh kết thúc             outcome, escalation_reason

`State` là `TypedDict` vì LangGraph ghép bản cập nhật từ node theo từng khóa: node chỉ trả về những
khóa nó đổi. Không khóa nào dùng reducer cộng dồn: `retrieved_chunks` bị node lọc và rerank thay cả
danh sách, nên node nào ghi thì ghi cả danh sách. Giá trị phải tuần tự hóa được để PostgresSaver lưu
checkpoint, nên chỉ dùng kiểu cơ bản, pydantic model và dataclass (`Hit`).

Ngân sách gọi tool (4 / 3 vòng / 12) nằm trong `config.py`; state chỉ giữ bộ đếm.
"""

from __future__ import annotations

from typing import Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field

from lawrag.retrieval.hit import Hit

# Nhãn của node route, cùng bộ giá trị với `expected_route` trong bộ kiểm thử (đề cương mục 3.5)
RouteLabel = Literal["retrieve", "refuse", "clarify"]

# Kết quả chấm ngữ cảnh ba mức kiểu CRAG: đủ để trả lời / mơ hồ / không dùng được
RetrievalEval = Literal["correct", "ambiguous", "incorrect"]

# Bốn loại kết quả đầu ra; bảng kết quả đánh giá tách theo bốn loại này
Outcome = Literal["answered", "clarify", "refused", "no_basis"]


class ChatTurn(BaseModel):
    """Một lượt trong lịch sử hội thoại, đủ để node contextualize viết lại câu hỏi nối tiếp."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    role: Literal["user", "assistant"]
    content: str


class Citation(BaseModel):
    """Một trích dẫn trong câu trả lời, trỏ về đúng chunk đã truy xuất.

    `quote` là đoạn nguyên văn câu trả lời dựa vào; node verify_citations kiểm `chunk_id` có trong
    ngữ cảnh và `quote` có nằm trong chunk đó, không cần LLM.
    """

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    doc_id: str
    doc_num: str | None = None
    article_number: str | None = None
    clause_number: str | None = None
    quote: str = ""


class Critique(BaseModel):
    """Kết quả node self_critique: câu trả lời có bám ngữ cảnh và trả lời đủ câu hỏi không."""

    model_config = ConfigDict(extra="forbid")

    grounded: Literal["full", "partial", "none"]
    complete: bool
    feedback: str = Field(default="", description="điều cần sửa, để trống nếu đạt")


class State(TypedDict, total=False):
    # Đầu vào
    question: str
    chat_history: list[ChatTurn]

    # contextualize / route / plan (một lượt gọi LLM)
    standalone_question: str
    route_label: RouteLabel
    sub_questions: list[str]

    # Truy xuất và kiểm soát ngữ cảnh
    retrieved_chunks: list[Hit]
    iteration: int
    tool_call_count: int
    retrieval_eval: RetrievalEval

    # Sinh và kiểm tra câu trả lời
    draft_answer: str
    citations: list[Citation]
    critique: Critique
    final_answer: str

    # Kết thúc
    outcome: Outcome
    escalation_reason: str | None


def new_state(question: str, chat_history: list[ChatTurn] | None = None) -> State:
    """State ban đầu của một câu hỏi: bộ đếm về 0, danh sách rỗng, chưa có kết quả."""
    return State(
        question=question,
        chat_history=list(chat_history or []),
        sub_questions=[],
        retrieved_chunks=[],
        iteration=0,
        tool_call_count=0,
        citations=[],
        escalation_reason=None,
    )
