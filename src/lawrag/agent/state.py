"""State của graph Agentic RAG: mọi node đọc và ghi qua đây, không giữ trạng thái riêng.

Một câu hỏi đi qua graph như sau, mỗi bước ghi vào trường tương ứng:

    contextualize / route / plan   standalone_question, route_label, sub_questions, clarify_question,
                                   refuse_kind, route_reason, as_of
    agent_retrieve (ReAct)         retrieved, tool_trace, tool_cache, tool_call_count, truncated,
                                   passage_query, calculations, missing_docs
    filter_validity                validated, validity_notes, warnings
    rerank                         context (bản cơ sở xếp lại từ retrieved; graph agentic từ validated)
    grade_context                  retrieval_eval, grade_feedback, grade_skipped, clarify_question,
                                   grade_log
    expand_or_rewrite              missing_kind, retrieval_tasks, iteration (mỗi vòng ngoài cộng 1)
    ask_user (HITL)                standalone_question, retrieval_tasks, clarifications
    generate                       draft_answer, has_basis, citations, regenerations (mỗi lần sinh lại cộng 1)
                                   calc_table, calculations (bước bảng trường hợp, cờ calc_table)
    verify_citations               citations, rejected_citations, warnings
    self_critique                  critique, critique_rounds
    mọi nhánh kết thúc             outcome, final_answer, escalation_reason, related_docs, chat_history

Hai danh sách đoạn văn tách riêng: `retrieved` cộng dồn mọi đoạn các tool trả về (giữ dấu vết đã
truy xuất những gì), còn `context` là danh sách sau lọc hiệu lực và rerank, node nào ghi thì ghi
cả danh sách. Vì vậy chỉ `retrieved`, `tool_trace`, `grade_log`, `warnings` dùng reducer cộng dồn;
trả `None` cho chúng là xóa (dùng khi bỏ ngữ cảnh không dùng được rồi truy xuất lại).
`validity_notes` là ghi chú hiệu lực cấp đoạn của filter_validity (khóa `doc_id` hoặc
`doc_id:article_number`); `generate` chỉ đưa vào prompt ghi chú của đoạn còn trong ngữ cảnh.

Một thread của checkpointer giữ state qua nhiều câu hỏi trong cùng phiên, nên `new_state` phải ghi
đè mọi trường riêng của một câu hỏi: danh sách cộng dồn nhận `None` (reducer hiểu là xóa, list rỗng
thì chỉ nối thêm rỗng), các trường kết quả nhận `None` để câu sau không đọc nhầm kết quả câu trước.
Riêng `chat_history` là của cả phiên: `finalize` nối lượt hỏi và lượt trả lời vào cuối mọi nhánh
(giữ `MAX_HISTORY_TURNS` lượt cuối), còn `new_state` không ghi khóa này trừ khi được truyền lịch sử,
để giá trị trong checkpoint của thread sống qua câu sau.

Giá trị phải tuần tự hóa được để PostgresSaver lưu checkpoint, nên chỉ dùng kiểu cơ bản và
pydantic model. Ngân sách gọi tool (4 / 3 vòng / 12) nằm trong `config.py`; state chỉ giữ bộ đếm.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field

from lawrag.tools.base import Passage

# Nhãn của node route, cùng bộ giá trị với `expected_route` trong bộ kiểm thử (đề cương mục 3.5)
RouteLabel = Literal["retrieve", "refuse", "clarify"]

# Kết quả chấm ngữ cảnh ba mức kiểu CRAG: đủ để trả lời / mơ hồ / không dùng được
RetrievalEval = Literal["correct", "ambiguous", "incorrect"]

# Ngữ cảnh thiếu vì đâu, để expand_or_rewrite chọn hướng: đi multi-hop theo tham chiếu chéo, viết
# lại truy vấn khi diễn đạt lệch, hay đổi chiến lược (đổi tool, nới lọc, mở rộng phạm vi văn bản)
MissingKind = Literal["none", "cross_reference", "phrasing", "scope"]

# Bốn loại kết quả đầu ra; bảng kết quả đánh giá tách theo bốn loại này
Outcome = Literal["answered", "clarify", "refused", "no_basis"]

# Lý do ghi vào hàng đợi leo thang, cùng bộ mã với cột `escalations.reason`
EscalationReason = Literal["missing_document", "retrieval_miss", "out_of_scope"]

# Số lượt hội thoại cuối giữ trong `chat_history` của thread (một câu hỏi thêm hai lượt)
MAX_HISTORY_TURNS = 12
# Số đoạn ngữ cảnh tối đa giữ từ lượt trả lời thành công gần nhất cho câu hỏi tiếp nối
MAX_SESSION_CONTEXT = 8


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
    # passage_id của các đoạn đó theo thứ tự tool trả, để soát văn bản đúng có được tìm ra rồi bị lọc
    # ở node sau hay chưa từng được tìm ra
    passage_ids: list[str] = Field(default_factory=list)
    summary: str = ""
    found: bool | None = None  # get_document có thấy văn bản không (điều kiện gọi check_source)


class GradeRecord(BaseModel):
    """Một lần grade_context chấm ngữ cảnh, giữ mọi vòng để soát vì sao câu đi nhánh hỏi lại hay
    không đủ căn cứ (`retrieval_eval` trong state chỉ giữ lần chấm cuối)."""

    model_config = ConfigDict(extra="forbid")

    iteration: int
    retrieval_eval: RetrievalEval
    missing: str = ""
    clarify_question: str | None = None
    skipped: bool = False  # True khi chấm theo ngưỡng điểm rerank, không gọi LLM
    top_score: float | None = None
    truncated: bool = False  # vòng truy xuất vừa rồi bị cắt vì ngân sách


class MissingDoc(BaseModel):
    """Văn bản `check_source` thấy trên vbpl.vn nhưng kho chưa nạp (đề cương "Kết thúc (b)")."""

    model_config = ConfigDict(extra="forbid")

    ref: str  # chuỗi Agent đã tra
    doc_num: str | None = None
    title: str | None = None
    url: str


class Calculation(BaseModel):
    """Một phép tính của tool calculate, để generate chép kết quả và trích đoạn chứa công thức."""

    model_config = ConfigDict(extra="forbid")

    expression: str
    variables: dict[str, float]
    passage_id: str
    doc_id: str
    result_text: str
    steps: list[str] = Field(default_factory=list)
    # Lời nhắc của `calc_check` cho phép tính này (bỏ sót số của câu hỏi, tỷ lệ không có trong đoạn).
    # Mô hình có thể gọi lại y hệt (trùng cache, kết thúc lần chạy) mà không sửa; ghi lại để generate
    # và self_critique thấy phép tính còn đáng ngờ (buổi đo 01/11, q5-08)
    notes: list[str] = Field(default_factory=list)


class CalcFact(BaseModel):
    """Một dữ kiện mô hình trích từ câu hỏi cho bảng trường hợp; điều kiện có/không ghi 1 hoặc 0."""

    model_config = ConfigDict(extra="forbid")

    name: str
    value: float
    quote: str = ""  # chép nguyên văn từ câu hỏi; chỉ được rỗng khi giá trị là 0


class CalcCase(BaseModel):
    """Một trường hợp của quy tắc tính, mô hình chép từ điều luật: điều kiện và công thức."""

    model_config = ConfigDict(extra="forbid")

    passage_id: str
    quotes: list[str]  # nguyên văn câu luật nêu trường hợp này, có thể nhiều đoạn rời
    when: str = ""  # điều kiện trên tên dữ kiện; rỗng là luôn áp dụng
    formula: str


class CalcTable(BaseModel):
    """Structured output của bước bảng trường hợp trong generate (`agent/calc_table.py`)."""

    model_config = ConfigDict(extra="forbid")

    needs_calculation: bool
    asked: str = ""  # đại lượng câu hỏi cần tính
    unit: str = ""
    facts: list[CalcFact] = Field(default_factory=list)
    cases: list[CalcCase] = Field(default_factory=list)


# verified: qua mọi phép kiểm, có con số; withheld: còn lỗi sau lượt làm lại, không đưa con số;
# skipped: mô hình báo câu không cần tính hoặc structured output hỏng, giữ cách cũ
CalcStatus = Literal["verified", "withheld", "skipped"]


class CalcTableResult(BaseModel):
    """Kết quả bước bảng trường hợp của một câu hỏi, ghi vào state và dòng kết quả đánh giá."""

    model_config = ConfigDict(extra="forbid")

    status: CalcStatus
    attempts: int = 0  # số lượt gọi LLM
    problems: list[str] = Field(default_factory=list)  # lỗi của lượt cuối
    table: CalcTable | None = None
    chosen: int | None = None  # chỉ số (từ 0) trường hợp được chọn
    calculation: Calculation | None = None
    unit: str = ""
    # Id các đoạn ngữ cảnh lúc tính, để generate biết khi nào ngữ cảnh đổi và phải tính lại
    context_ids: list[str] = Field(default_factory=list)
    # Nguồn của bảng: `card` là bảng dựng từ thẻ công thức (deviation #90), `llm` là mô hình tự chép
    source: Literal["llm", "card"] = "llm"
    card_id: str | None = None  # thẻ mô hình chọn (kể cả khi thẻ không đạt và về bảng tự chép)
    card_problems: list[str] = Field(default_factory=list)  # lỗi của lượt thẻ cuối, nếu có


class CardFacts(BaseModel):
    """Structured output của bước chọn thẻ công thức: thẻ khớp câu hỏi và dữ kiện trích từ câu hỏi."""

    model_config = ConfigDict(extra="forbid")

    card_id: str = ""  # rỗng: không thẻ nào đúng đại lượng câu hỏi cần tính
    facts: list[CalcFact] = Field(default_factory=list)


def passage_id_prefixes(passage_id: str) -> list[str]:
    """Id đoạn và các id cha, từ cụ thể tới chung: `139264:98:1` → `139264:98:1`, `139264:98`.

    Dừng ở cấp `doc_id:Điều`; không trả `doc_id` trơn vì đó không phải một đoạn.
    """
    parts = passage_id.split(":")
    return [":".join(parts[:n]) for n in range(len(parts), 1, -1)]


class Citation(BaseModel):
    """Một trích dẫn trong câu trả lời, trỏ về đúng đoạn đã đưa cho LLM.

    `quote` là đoạn nguyên văn câu trả lời dựa vào; node verify_citations kiểm `passage_id` có
    trong ngữ cảnh và `quote` có nằm trong đoạn đó, không cần LLM, rồi đặt `verified`. Trích dẫn bị
    loại mang `reject_reason` để lượt sinh lại biết phải sửa gì.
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
    reject_reason: str | None = None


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
    # Đầu vào và trạng thái sống qua các câu hỏi trong cùng phiên (checkpoint)
    question: str
    chat_history: list[ChatTurn]
    session_context: list[Passage]

    # contextualize / route / plan (một lượt gọi LLM)
    standalone_question: str | None
    route_label: RouteLabel | None
    sub_questions: list[str]
    clarify_question: str | None
    refuse_kind: Literal["out_of_scope", "chitchat"] | None  # chỉ khi route_label == "refuse"
    chitchat_reply: str | None  # câu trả lời tự nhiên cho chitchat / hỏi về hệ thống
    is_followup: bool  # câu nối tiếp cùng chủ đề lượt trước (tái sử dụng session_context)
    route_reason: str | None  # lý do intake ghi, để soát lỗi phân loại

    # Truy xuất
    retrieved: Annotated[list[Passage], _extend]
    context: list[Passage]
    as_of: date | None  # thời điểm áp dụng câu hỏi nêu (agent/as_of.py)
    validated: list[Passage]  # filter_validity ghi, rerank của graph agentic đọc
    # Ghi chú hiệu lực cấp đoạn: khóa doc_id (văn bản) hoặc "doc_id:article_number" (Điều)
    validity_notes: dict[str, str]
    tool_trace: Annotated[list[ToolCallRecord], _extend]
    # passage_id → chỉ số truy vấn đầu tiên tìm ra đoạn (0 = câu độc lập, ≥ 1 = câu hỏi con)
    passage_query: dict[str, int]
    tool_cache: dict[str, str]
    tool_call_count: int
    iteration: int
    truncated: bool  # một vòng bị cắt vì chạm ngân sách tool
    # Việc truy xuất của lần chạy agent_retrieve kế tiếp (câu hỏi con, truy vấn viết lại, chỉ dẫn
    # multi-hop); rỗng thì agent_retrieve dùng câu hỏi con hoặc câu độc lập
    retrieval_tasks: list[str]
    calculations: list[Calculation]
    missing_docs: list[MissingDoc]
    calc_table: CalcTableResult | None  # bước bảng trường hợp của generate (cờ calc_table)

    # Chấm ngữ cảnh
    retrieval_eval: RetrievalEval | None
    grade_feedback: str | None  # grade_context nói ngữ cảnh thiếu gì
    grade_skipped: bool | None  # True khi điểm rerank đủ rõ, không gọi LLM
    missing_kind: MissingKind | None
    clarifications: int  # số lần đã hỏi lại người dùng (HITL) trong câu hỏi này
    grade_log: Annotated[list[GradeRecord], _extend]  # mọi lần chấm, theo thứ tự
    warnings: Annotated[list[str], _extend]

    # Sinh và kiểm tra câu trả lời
    draft_answer: str | None
    has_basis: bool | None  # generate báo ngữ cảnh có đủ căn cứ không
    citations: list[Citation]
    rejected_citations: list[Citation]
    regenerations: int
    critique: Critique | None
    critique_rounds: int  # số lần self_critique gửi về generate
    final_answer: str | None

    # Kết thúc
    outcome: Outcome | None
    escalation_reason: EscalationReason | None
    # Văn bản liên quan liệt kê khi không đủ căn cứ (CLAUDE.md: không trả lời bằng kiến thức nội tại)
    related_docs: list[str]


def new_state(question: str, chat_history: list[ChatTurn] | None = None) -> State:
    """State ban đầu của một câu hỏi: bộ đếm về 0, danh sách rỗng, chưa có kết quả.

    Ghi đè đủ mọi trường để chạy lại trên thread cũ không mang theo gì của câu trước. Bốn danh sách
    cộng dồn nhận `None` để reducer xóa; sau khi vào graph chúng là list rỗng.

    `chat_history=None` (mặc định) thì không đặt khóa `chat_history`, để lịch sử trong checkpoint
    của thread được giữ; truyền một list (kể cả rỗng) thì ghi đè bằng bản sao của list đó.
    """
    state = State(
        question=question,
        standalone_question=None,
        route_label=None,
        sub_questions=[],
        clarify_question=None,
        refuse_kind=None,
        chitchat_reply=None,
        is_followup=False,
        route_reason=None,
        retrieved=None,  # type: ignore[typeddict-item]
        context=[],
        as_of=None,
        validated=[],
        validity_notes={},
        tool_trace=None,  # type: ignore[typeddict-item]
        passage_query={},
        tool_cache={},
        tool_call_count=0,
        iteration=0,
        truncated=False,
        retrieval_tasks=[],
        calculations=[],
        missing_docs=[],
        calc_table=None,
        retrieval_eval=None,
        grade_feedback=None,
        grade_skipped=None,
        missing_kind=None,
        clarifications=0,
        grade_log=None,  # type: ignore[typeddict-item]
        warnings=None,  # type: ignore[typeddict-item]
        draft_answer=None,
        has_basis=None,
        citations=[],
        rejected_citations=[],
        regenerations=0,
        critique=None,
        critique_rounds=0,
        final_answer=None,
        outcome=None,
        escalation_reason=None,
        related_docs=[],
    )
    if chat_history is not None:
        state["chat_history"] = list(chat_history)
    return state
