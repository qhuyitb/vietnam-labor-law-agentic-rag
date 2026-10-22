"""Node `intake`: contextualize + route + plan gộp một lượt LLM (đề cương 3.3 node 1–3).

Ba bước giữ nguyên về logic: viết lại câu hỏi nối tiếp thành câu độc lập, phân loại ba nhánh
(`retrieve` / `refuse` / `clarify`), tách tối đa 3 câu hỏi con; chỉ tốn một lượt gọi LLM trên đường
đi của mọi câu hỏi ("Tối ưu độ trễ"). Thinking tắt (`chat_model` mặc định tắt).

Thời điểm áp dụng: regex `extract_as_of_detail` là nguồn chính; LLM chỉ điền khi regex không thấy,
và chỉ nhận khi năm đó có trong câu hỏi mà không phải năm của tên hay số hiệu văn bản. Structured
output hỏng thì đi đường dự phòng: truy xuất câu gốc, không bao giờ trả lời bằng kiến thức nội tại.
Lỗi kết nối LLM thì để nổi lên cho lớp gọi xử lý.
"""

from __future__ import annotations

import logging
import re
from datetime import date
from functools import cache
from importlib.resources import files
from typing import Any, Literal

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from openai import APIError
from pydantic import BaseModel, ConfigDict, Field

from lawrag.agent.as_of import Precision, extract_as_of_detail, precision_warning
from lawrag.agent.deps import AgentDeps
from lawrag.agent.llm import invoke_structured, load_prompt
from lawrag.agent.state import ChatTurn, State

log = logging.getLogger(__name__)

MAX_SUB_QUESTIONS = 3
HISTORY_TURNS = 6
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

    standalone_question: str = Field(min_length=3)
    route_label: Literal["retrieve", "refuse", "clarify"]
    refuse_kind: Literal["out_of_scope", "chitchat"] | None = None
    sub_questions: list[str] = Field(default_factory=list)
    clarify_question: str | None = None
    as_of: str | None = None
    reason: str = ""


@cache
def _refusals() -> dict[RefusalKind, str]:
    text = files("lawrag.agent").joinpath("prompts/refuse.md").read_text(encoding="utf-8")
    blocks: dict[RefusalKind, str] = {}
    for part in re.split(r"(?m)^## ", text)[1:]:
        heading, _, body = part.partition("\n")
        blocks[_REFUSE_HEADINGS[heading.strip()]] = " ".join(body.split())
    missing = [k for k in _REFUSE_HEADINGS.values() if not blocks.get(k)]
    if missing:
        raise ValueError(f"prompts/refuse.md thiếu mục: {', '.join(missing)}")
    return blocks


def refusal_message(kind: RefusalKind) -> str:
    """Lời trả cố định trong `prompts/refuse.md` (không gọi LLM)."""
    return _refusals()[kind]


def build_messages(question: str, history: list[ChatTurn]) -> list[BaseMessage]:
    """Prompt của intake: system cố định, user gồm 6 lượt hội thoại cuối và câu hỏi."""
    system, user = load_prompt("intake")
    turns = "\n".join(f"{t.role}: {t.content}" for t in history[-HISTORY_TURNS:]) or "(không có)"
    return [
        SystemMessage(content=system),
        HumanMessage(content=user.format(history=turns, question=question)),
    ]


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


def _year_mentioned(text: str, year: int) -> bool:
    """Năm có trong câu mà không chỉ nằm trong số hiệu hay tên văn bản."""
    y = str(year)
    total = len(re.findall(rf"(?<!\d){y}(?!\d)", text))
    in_docs = len(re.findall(rf"\d+/{y}/", text)) + len(
        re.findall(rf"(?i)\b{_DOC_TYPES}(?:\s+[^\s\d.?!,;]+){{0,6}}\s+(?:năm\s+)?{y}(?!\d)", text)
    )
    return total > in_docs


def resolve_as_of(
    question: str, standalone: str, llm_value: str | None
) -> tuple[date | None, list[str]]:
    """Thời điểm áp dụng và cảnh báo: regex trước, LLM chỉ khi regex không thấy.

    Cảnh báo lệch regex/LLM chỉ để soát trace (không có tiền tố nên không vào prompt); cảnh báo độ
    chính xác năm/tháng thì vào prompt.
    """
    found = extract_as_of_detail(question) or extract_as_of_detail(standalone)
    llm = _parse_llm_date(llm_value)
    warnings: list[str] = []
    if found:
        if llm and llm[0] != found[0]:
            warnings.append(
                f"as_of: regex {found[0].isoformat()}, LLM {llm[0].isoformat()}; dùng regex"
            )
    elif llm and _year_mentioned(f"{question}\n{standalone}", llm[0].year):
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
    messages = build_messages(question, list(state.get("chat_history") or []))
    try:
        result = invoke_structured(deps.llm, IntakeResult, messages)
    except APIError:
        raise  # lỗi kết nối, timeout, HTTP status của LLM: để lớp gọi (run_baseline) xử lý
    except Exception as exc:  # noqa: BLE001 - structured output hỏng: vẫn truy xuất câu gốc
        log.warning("intake lỗi, dùng câu gốc", exc_info=True)
        as_of, warnings = resolve_as_of(question, question, None)
        return {
            "standalone_question": question.strip(),
            "route_label": "retrieve",
            "route_reason": None,
            "refuse_kind": None,
            "sub_questions": [],
            "clarify_question": None,
            "as_of": as_of,
            "warnings": [f"intake lỗi, dùng câu gốc: {type(exc).__name__}", *warnings],
        }
    standalone = result.standalone_question.strip()
    out: dict[str, Any] = {
        "standalone_question": standalone,
        "route_label": result.route_label,
        "route_reason": result.reason.strip() or None,
        "refuse_kind": None,
        "sub_questions": [],
        "clarify_question": None,
        "as_of": None,
    }
    if result.route_label == "refuse":
        out["refuse_kind"] = result.refuse_kind or "out_of_scope"
    elif result.route_label == "clarify":
        asked = (result.clarify_question or "").strip()
        out["clarify_question"] = asked or refusal_message("clarify_default")
    else:
        out["sub_questions"] = _clean_sub_questions(result.sub_questions, standalone)
        as_of, warnings = resolve_as_of(question, standalone, result.as_of)
        out["as_of"] = as_of
        if warnings:
            out["warnings"] = warnings
    return out


def route_after_intake(state: State) -> str:
    """Cạnh điều kiện sau intake: tên nhánh trùng nhãn route."""
    return state.get("route_label") or "retrieve"
