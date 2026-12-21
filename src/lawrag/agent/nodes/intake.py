"""Node `intake`: contextualize + route + plan gộp một lượt LLM (đề cương 3.3 node 1–3).

Ba bước giữ nguyên về logic: viết lại câu hỏi nối tiếp thành câu độc lập, phân loại ba nhánh
(`retrieve` / `refuse` / `clarify`), tách tối đa 3 câu hỏi con; chỉ tốn một lượt gọi LLM trên đường
đi của mọi câu hỏi ("Tối ưu độ trễ"). Thinking tắt (`chat_model` mặc định tắt).

Thời điểm áp dụng: regex `extract_as_of_detail` trên câu hỏi là nguồn chính. Ngày chỉ thấy trong câu
độc lập, hay ngày LLM điền, đều do LLM viết ra nên chỉ nhận khi năm đó có trong chữ người dùng gõ
(câu hỏi và các lượt user trong lịch sử), không phải năm của tên, số hiệu văn bản hay năm ký, năm
sinh. Chỉ structured output hỏng (`StructuredOutputError`, `ValidationError`) mới đi đường dự phòng:
truy xuất câu gốc, không bao giờ trả lời bằng kiến thức nội tại. Lỗi API của LLM (kết nối, timeout,
HTTP) để lớp gọi xử lý; lỗi khác (lỗi code) cũng để nổi lên.
"""

from __future__ import annotations

import logging
import re
from datetime import date
from functools import cache
from importlib.resources import files
from typing import Any, Literal

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from lawrag.agent.as_of import (
    Precision,
    extract_as_of_detail,
    precision_warning,
    year_has_excluded_cue,
)
from lawrag.agent.deps import AgentDeps
from lawrag.agent.llm import StructuredOutputError, invoke_structured, load_prompt
from lawrag.agent.state import ChatTurn, State

log = logging.getLogger(__name__)

MAX_SUB_QUESTIONS = 3
HISTORY_TURNS = 6
MAX_ASSISTANT_CHARS = 500  # cắt mỗi lượt assistant trong prompt: câu trả lời dài chỉ cần ý chính
RefusalKind = Literal["out_of_scope", "chitchat", "clarify_default"]
_REFUSE_HEADINGS: dict[str, RefusalKind] = {
    "Out of scope": "out_of_scope",
    "Chitchat": "chitchat",
    "Clarify default": "clarify_default",
}
_LLM_DATE = re.compile(r"^\s*(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?\s*$")
_DOC_TYPES = r"(?:bộ\s+luật|luật|nghị\s+định|thông\s+tư|nghị\s+quyết|quyết\s+định|pháp\s+lệnh)"


class IntakeResult(BaseModel):
    """Structured output của node intake."""

    model_config = ConfigDict(extra="forbid")

    standalone_question: str = Field(min_length=1)
    route_label: Literal["retrieve", "refuse", "clarify"]
    refuse_kind: Literal["out_of_scope", "chitchat"] | None = None
    chitchat_reply: str | None = None
    is_followup: bool = False
    sub_questions: list[str] = Field(default_factory=list)
    clarify_question: str | None = None
    as_of: str | None = None
    reason: str = ""

    @field_validator("sub_questions", mode="before")
    @classmethod
    def _none_is_empty(cls, value: Any) -> Any:
        """Mô hình hay trả `null` thay cho danh sách rỗng."""
        return [] if value is None else value


def parse_refusals(text: str) -> dict[RefusalKind, str]:
    """Tách `prompts/refuse.md` thành ba lời trả theo tiêu đề `## ...`; tiêu đề lạ hoặc thiếu mục
    thì báo lỗi ngay."""
    blocks: dict[RefusalKind, str] = {}
    for part in re.split(r"(?m)^## ", text)[1:]:
        heading, _, body = part.partition("\n")
        kind = _REFUSE_HEADINGS.get(heading.strip())
        if kind is None:
            raise ValueError(f"prompts/refuse.md có mục lạ: {heading.strip()!r}")
        blocks[kind] = " ".join(body.split())
    missing = [k for k in _REFUSE_HEADINGS.values() if not blocks.get(k)]
    if missing:
        raise ValueError(f"prompts/refuse.md thiếu mục: {', '.join(missing)}")
    return blocks


@cache
def _refusals() -> dict[RefusalKind, str]:
    return parse_refusals(
        files("lawrag.agent").joinpath("prompts/refuse.md").read_text(encoding="utf-8")
    )


def refusal_message(kind: RefusalKind) -> str:
    """Lời trả cố định trong `prompts/refuse.md` (không gọi LLM)."""
    return _refusals()[kind]


def build_messages(question: str, history: list[ChatTurn]) -> list[BaseMessage]:
    """Prompt của intake: system cố định, user gồm 6 lượt hội thoại cuối (lượt assistant cắt còn
    `MAX_ASSISTANT_CHARS` ký tự) và câu hỏi."""
    system, user = load_prompt("intake")
    turns = (
        "\n".join(f"{t.role}: {_turn_text(t)}" for t in history[-HISTORY_TURNS:]) or "(không có)"
    )
    return [
        SystemMessage(content=system),
        HumanMessage(content=user.format(history=turns, question=question)),
    ]


def _turn_text(turn: ChatTurn) -> str:
    if turn.role == "assistant" and len(turn.content) > MAX_ASSISTANT_CHARS:
        return turn.content[:MAX_ASSISTANT_CHARS] + "…"
    return turn.content


def user_history_text(history: list[ChatTurn]) -> str:
    """Chữ người dùng đã gõ trong 6 lượt hội thoại cuối (bỏ lượt assistant, vốn do hệ thống viết)."""
    return "\n".join(t.content for t in history[-HISTORY_TURNS:] if t.role == "user")


def _parse_llm_date(value: str | None) -> tuple[date, Precision] | None:
    match = _LLM_DATE.match(value or "")
    if not match:
        return None
    year, month, day = match.groups()
    try:
        parsed = date(int(year), int(month or 1), int(day or 1))
    except ValueError:
        return None
    return parsed, "day" if day else "month" if month else "year"


def _doc_year_spans(text: str, y: str) -> list[tuple[int, int]]:
    """Các khoảng chữ là số hiệu hoặc tên văn bản có chứa năm `y`."""
    patterns = (
        rf"\d+/{y}/",
        rf"(?i)\b{_DOC_TYPES}(?:\s+[^\s\d.?!,;]+){{0,6}}\s+(?:năm\s+)?{y}(?!\d)",
        rf"(?i)\b{_DOC_TYPES}\s+(?:số\s+)?\d+/\S*\s+(?:năm\s+)?{y}(?!\d)",
    )
    return [m.span() for pattern in patterns for m in re.finditer(pattern, text)]


def _year_mentioned(text: str, year: int) -> bool:
    """Năm có trong `text` ở ít nhất một chỗ không phải số hiệu, tên văn bản ("Quyết định
    1234/QĐ năm 2020") hay năm ký, năm sinh, năm ban hành, năm vào làm."""
    y = str(year)
    docs = _doc_year_spans(text, y)
    for m in re.finditer(rf"(?<!\d){y}(?!\d)", text):
        if any(a <= m.start() < b for a, b in docs) or year_has_excluded_cue(text, m.start()):
            continue
        return True
    return False


def resolve_as_of(
    question: str, standalone: str, llm_value: str | None, history_text: str = ""
) -> tuple[date | None, list[str]]:
    """Thời điểm áp dụng và cảnh báo.

    Thứ tự: regex trên câu hỏi; regex trên câu độc lập, chỉ nhận khi năm có trong chữ người dùng
    (câu hỏi + `history_text`, các lượt user gần đây); cuối cùng giá trị LLM, chỉ giữ năm và cũng
    chỉ khi năm có trong chữ người dùng. Câu độc lập và giá trị LLM do mô hình viết nên không tự
    làm bằng chứng cho chính nó. Cảnh báo lệch regex/LLM chỉ để soát trace (không có tiền tố nên
    không vào prompt); cảnh báo độ chính xác năm/tháng thì vào prompt.
    """
    user_text = f"{question}\n{history_text}"
    found = extract_as_of_detail(question)
    if found is None:
        candidate = extract_as_of_detail(standalone)
        if candidate and _year_mentioned(user_text, candidate[0].year):
            found = candidate
    llm = _parse_llm_date(llm_value)
    warnings: list[str] = []
    if found:
        if llm and llm[0] != found[0]:
            warnings.append(
                f"as_of: regex {found[0].isoformat()}, LLM {llm[0].isoformat()}; dùng regex"
            )
    elif llm and _year_mentioned(user_text, llm[0].year):
        # Chỉ tin năm: LLM không được tự bịa tháng hoặc ngày
        found = (date(llm[0].year, 1, 1), "year")
    if not found:
        return None, warnings
    note = precision_warning(*found)
    return found[0], [*([note] if note else []), *warnings]


def _clean_sub_questions(items: list[str], standalone: str) -> list[str]:
    seen = {standalone.strip().casefold()}
    out: list[str] = []
    for item in items:
        text = item.strip()
        key = text.casefold()
        if text and key not in seen:
            seen.add(key)
            out.append(text)
    return out[:MAX_SUB_QUESTIONS]


def intake(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Ghi câu độc lập, nhãn route, câu hỏi con, câu hỏi lại, `as_of` (một lượt LLM)."""
    question = state["question"]
    history = list(state.get("chat_history") or [])
    history_text = user_history_text(history)
    messages = build_messages(question, history)
    try:
        result = invoke_structured(deps.llm, IntakeResult, messages)
    except (StructuredOutputError, ValidationError) as exc:
        # Chỉ structured output hỏng mới đi đường dự phòng: vẫn truy xuất câu gốc. Lỗi API của
        # LLM (openai.APIError) và lỗi code khác để nổi lên cho lớp gọi.
        log.warning("intake lỗi, dùng câu gốc", exc_info=True)
        as_of, warnings = resolve_as_of(question, question, None, history_text)
        return {
            "standalone_question": question.strip(),
            "route_label": "retrieve",
            "route_reason": None,
            "refuse_kind": None,
            "chitchat_reply": None,
            "is_followup": False,
            "sub_questions": [],
            "clarify_question": None,
            "as_of": as_of,
            "warnings": [f"intake lỗi, dùng câu gốc: {type(exc).__name__}", *warnings],
        }
    standalone = result.standalone_question.strip()
    if not deps.settings.adaptive_enabled:
        # Bỏ Adaptive RAG (deviation #62): bỏ nhãn route và câu con, mọi câu truy xuất câu độc lập
        result.route_label = "retrieve"
        result.sub_questions = []
    out: dict[str, Any] = {
        "standalone_question": standalone,
        "route_label": result.route_label,
        "route_reason": result.reason.strip() or None,
        "refuse_kind": None,
        "chitchat_reply": None,
        "is_followup": bool(history) and result.is_followup,
        "sub_questions": [],
        "clarify_question": None,
        "as_of": None,
    }
    if result.route_label == "refuse":
        kind = result.refuse_kind or "out_of_scope"
        out["refuse_kind"] = kind
        if kind == "chitchat":
            out["chitchat_reply"] = (result.chitchat_reply or "").strip() or None
        out["is_followup"] = False
    elif result.route_label == "clarify":
        asked = (result.clarify_question or "").strip()
        out["clarify_question"] = asked or refusal_message("clarify_default")
    else:
        if deps.settings.multihop_enabled:
            # Cấu hình 5c (bỏ multi-hop, deviation #62): không tách câu con, truy xuất câu độc lập
            out["sub_questions"] = _clean_sub_questions(result.sub_questions, standalone)
        as_of, warnings = resolve_as_of(question, standalone, result.as_of, history_text)
        out["as_of"] = as_of
        if warnings:
            out["warnings"] = warnings
    return out


def route_after_intake(state: State) -> str:
    """Cạnh điều kiện sau intake: tên nhánh trùng nhãn route."""
    return state.get("route_label") or "retrieve"
