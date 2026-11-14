"""Hợp đồng request/response của API, cũng là hợp đồng với giao diện Next.js (issue #119).

Một phiên hội thoại là một `session_id`, cũng là `thread_id` của checkpointer: các câu hỏi trong
phiên dùng chung lịch sử hội thoại. Kết quả của `/invoke`, `/resume` và sự kiện `result` cuối của
`/stream` cùng một dạng `Answer`.

`awaiting_reply` phân biệt hai kiểu hỏi lại, cả hai đều có `outcome="clarify"`:
- `True`: graph đang dừng ở `ask_user` (HITL); câu người dùng trả lời gửi vào `POST /resume`.
- `False`: graph đã kết thúc bằng một câu hỏi lại (intake thấy câu hỏi thiếu ý); câu người dùng trả
  lời là một câu hỏi mới gửi vào `POST /invoke` cùng `session_id`.
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from lawrag.agent.as_of import Precision, extract_as_of_detail
from lawrag.agent.nodes.generate import validity_label
from lawrag.agent.state import Calculation, Citation, Outcome, State, passage_id_prefixes
from lawrag.tools.base import Passage

MAX_QUESTION_CHARS = 2000
# Khớp cột `sessions.session_id` (String(64)); chỉ ký tự an toàn cho khóa Redis và log
SESSION_ID_PATTERN = r"^[A-Za-z0-9_.:-]{1,64}$"


def _not_blank(value: str) -> str:
    """Bỏ khoảng trắng đầu cuối; chỉ toàn khoảng trắng thì 422 (không chạy Agent trên câu rỗng)."""
    text = value.strip()
    if not text:
        raise ValueError("nội dung không được để trống")
    return text


def new_session_id() -> str:
    return uuid.uuid4().hex


class AskRequest(BaseModel):
    """Một câu hỏi. Không gửi `session_id` thì server tạo phiên mới và trả về trong `Answer`."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    session_id: str | None = Field(default=None, pattern=SESSION_ID_PATTERN)

    @field_validator("question")
    @classmethod
    def _question(cls, value: str) -> str:
        return _not_blank(value)


class ResumeRequest(BaseModel):
    """Câu người dùng trả lời cho câu hỏi lại của một phiên đang dừng (`awaiting_reply=True`)."""

    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(pattern=SESSION_ID_PATTERN)
    reply: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)

    @field_validator("reply")
    @classmethod
    def _reply(cls, value: str) -> str:
        return _not_blank(value)


class CitationOut(BaseModel):
    """Một trích dẫn đã qua verify_citations, đủ để giao diện hiển thị và dẫn link vbpl.vn."""

    passage_id: str
    doc_id: str
    citation: str
    doc_num: str | None
    article_number: str | None
    clause_number: str | None
    quote: str
    source_url: str | None
    verified: bool
    # Hiệu lực của đoạn được trích: nhãn tiếng Việt (cùng nhãn generate đưa cho mô hình) và mã gốc
    # để giao diện tô màu. `eff_effect` của văn bản và `article_eff_effect` của riêng Điều/Khoản
    # tách nhau vì "expired_partial" cấp văn bản nghĩa là Điều này vẫn áp dụng. None khi không tìm
    # thấy đoạn trong ngữ cảnh.
    validity: str | None = None
    eff_effect: str | None = None
    article_eff_effect: str | None = None
    superseded: bool = False

    @classmethod
    def from_citation(
        cls, c: Citation, passage: Passage | None = None, as_of: date | None = None
    ) -> CitationOut:
        out = cls(**c.model_dump(exclude={"reject_reason"}))
        if passage is not None:
            out.validity = validity_label(passage, as_of)
            out.eff_effect = passage.eff_effect
            out.article_eff_effect = passage.article_eff_effect
            out.superseded = passage.superseded_by_doc_id is not None
        return out


def _passage_of(passage_id: str, by_id: dict[str, Passage]) -> Passage | None:
    """Đoạn ngữ cảnh mà trích dẫn trỏ tới; trích dẫn cấp Khoản khớp được Điều cha."""
    for pid in passage_id_prefixes(passage_id):
        if pid in by_id:
            return by_id[pid]
    return None


class CalculationOut(BaseModel):
    """Một phép tính của tool `calculate`, để giao diện hiện công thức, đầu vào, kết quả và Điều luật
    chứa công thức cho người dùng tự kiểm (review #129)."""

    expression: str
    inputs: dict[str, float]
    result: str
    doc_id: str
    passage_id: str
    # Tên đoạn luật chứa công thức ("Điều 98 Bộ luật Lao động 45/2019/QH14"); None khi không còn đoạn
    # đó trong ngữ cảnh
    citation: str | None = None

    @classmethod
    def from_calculation(cls, c: Calculation, passage: Passage | None = None) -> CalculationOut:
        return cls(
            expression=c.expression,
            inputs=dict(c.variables),
            result=c.result_text,
            doc_id=c.doc_id,
            passage_id=c.passage_id,
            citation=passage.citation if passage is not None else None,
        )


def as_of_precision(state: State | dict[str, Any], as_of: date | None) -> Precision | None:
    """Độ chính xác của `as_of` (ngày, tháng hay chỉ năm), để giao diện ghi "năm 2019" thay vì
    "01/01/2019". Node `intake` chỉ lưu ngày nên dò lại bằng cùng hàm regex trên câu hỏi; ngày do LLM
    điền (chỉ giữ năm) không khớp regex thì là 01/01, tính là "year"."""
    if as_of is None:
        return None
    for key in ("question", "standalone_question"):
        found = extract_as_of_detail(state.get(key) or "")
        if found and found[0] == as_of:
            return found[1]
    return "year" if (as_of.month, as_of.day) == (1, 1) else "day"


class Answer(BaseModel):
    """Kết quả một lượt chạy graph.

    `final_answer` giữ sạch (không ghép "Căn cứ:" hay lời miễn trừ), giao diện tự render
    `citations` và `warnings`. `related_docs` có khi `outcome="no_basis"`. `as_of` là thời điểm áp
    dụng luật (None: câu hỏi không nêu ngày, áp dụng quy định hiện hành), kèm độ chính xác.
    """

    session_id: str
    outcome: Outcome | None
    awaiting_reply: bool = False
    final_answer: str | None
    clarify_question: str | None = None
    citations: list[CitationOut] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    related_docs: list[str] = Field(default_factory=list)
    as_of: date | None = None
    as_of_precision: Precision | None = None
    calculations: list[CalculationOut] = Field(default_factory=list)
    latency_ms: int = 0
    # Id dòng `query_logs` của câu trả lời, dùng để đánh giá; None khi đang chờ bổ sung (chưa xong)
    # hoặc không ghi được nhật ký
    answer_id: int | None = None


def interrupt_question(result: dict[str, Any]) -> str | None:
    """Câu hỏi lại nếu graph đang dừng ở `ask_user`; None nếu đã chạy xong."""
    for item in result.get("__interrupt__") or ():
        value = getattr(item, "value", None)
        if isinstance(value, dict) and value.get("type") == "clarify":
            return str(value.get("question") or "")
    return None


def answer_from_state(
    session_id: str, state: State | dict[str, Any], *, latency_ms: int = 0
) -> Answer:
    """Dựng `Answer` từ state trả về của graph (kể cả state đang dừng ở `ask_user`)."""
    asked = interrupt_question(state)
    if asked is not None:
        return Answer(
            session_id=session_id,
            outcome="clarify",
            awaiting_reply=True,
            final_answer=asked,
            clarify_question=asked,
            latency_ms=latency_ms,
        )
    outcome = state.get("outcome")
    by_id = {p.passage_id: p for p in state.get("context") or []}
    as_of = state.get("as_of")
    return Answer(
        session_id=session_id,
        outcome=outcome,
        as_of=as_of,
        as_of_precision=as_of_precision(state, as_of),
        calculations=[
            CalculationOut.from_calculation(c, _passage_of(c.passage_id, by_id))
            for c in state.get("calculations") or []
        ],
        final_answer=state.get("final_answer"),
        clarify_question=state.get("final_answer") if outcome == "clarify" else None,
        citations=[
            CitationOut.from_citation(c, _passage_of(c.passage_id, by_id), as_of)
            for c in state.get("citations") or []
        ],
        warnings=list(state.get("warnings") or []),
        related_docs=list(state.get("related_docs") or []),
        latency_ms=latency_ms,
    )


class ErrorOut(BaseModel):
    """Thân lỗi của mọi endpoint (cũng là `data` của sự kiện `error` trên `/stream`)."""

    status: int
    detail: str
    retry_after_s: int | None = None
