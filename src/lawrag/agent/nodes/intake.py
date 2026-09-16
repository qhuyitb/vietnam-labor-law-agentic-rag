"""Node gộp contextualize + route + plan: một lượt LLM, structured output.

Ba bước giữ nguyên về logic (câu hỏi độc lập, nhãn phân loại, câu hỏi con) nhưng chỉ tốn một
lượt gọi trên đường đi của mọi câu hỏi. Nhãn "out_of_scope" đi thẳng tới nhánh từ chối,
"ambiguous" tới nhánh hỏi lại; chỉ "legal" mới vào vòng truy xuất.

Khi người dùng đã trả lời câu hỏi lại (HITL), node chạy lại với `clarification` để viết lại câu
hỏi độc lập có thêm chi tiết đó; nếu vẫn "ambiguous" lần hai thì graph không hỏi nữa mà kết
thúc với outcome = clarify, tránh vòng hỏi vô hạn.

Thời điểm áp dụng: LLM trả `as_of` dạng chuỗi "YYYY-MM-DD", "YYYY-MM" hoặc "YYYY" khi câu hỏi nêu
mốc thời gian; mốc không quy được ra ngày ("trước đây", "luật cũ") thì để trống. Node đổi thành
ngày: chỉ có năm thì lấy 01/01, chỉ có tháng thì lấy ngày 01, và ghi cảnh báo để câu trả lời nói
rõ cách hiểu. Có `as_of` thì bật `needs_history`.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from lawrag.agent.deps import AgentDeps
from lawrag.agent.llm import invoke_structured
from lawrag.agent.prompts import intake as prompt
from lawrag.agent.state import State

MAX_SUB_QUESTIONS = 3


class IntakeResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    standalone_question: str = Field(min_length=3)
    route_label: Literal["legal", "out_of_scope", "ambiguous", "chitchat"]
    sub_questions: list[str] = Field(default_factory=list)
    needs_history: bool = False
    clarify_question: str | None = None
    as_of: str | None = Field(
        default=None,
        description="ngày áp dụng YYYY-MM-DD / YYYY-MM / YYYY nếu câu hỏi nêu thời điểm",
    )
    reason: str = ""


_AS_OF_RE = re.compile(r"^\s*(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?\s*$")


def parse_as_of(value: str | None) -> tuple[date | None, str | None]:
    """Chuỗi ngày LLM trả về -> (ngày, cảnh báo cách hiểu). Sai định dạng thì bỏ qua, không đoán."""
    if not value:
        return None, None
    match = _AS_OF_RE.match(value)
    if not match:
        return None, None
    year, month, day = match.groups()
    try:
        parsed = date(int(year), int(month or 1), int(day or 1))
    except ValueError:
        return None, None
    if month is None:
        return parsed, (
            f"Câu hỏi chỉ nêu năm {year}; hệ thống áp dụng quy định có hiệu lực ngày 01/01/{year}. "
            "Nếu quy định thay đổi trong năm, cần nêu ngày cụ thể."
        )
    if day is None:
        return parsed, f"Hệ thống áp dụng quy định có hiệu lực ngày 01/{int(month):02d}/{year}."
    return parsed, None


def intake(state: State, deps: AgentDeps) -> State:
    result = invoke_structured(
        deps.llm,
        IntakeResult,
        prompt.build_messages(
            state["question"], state.get("chat_history", []), state.get("clarification")
        ),
    )
    label = result.route_label
    # Đã hỏi lại một lần mà vẫn mơ hồ: không hỏi nữa, để nhánh clarify kết thúc
    if label == "ambiguous" and state.get("clarification"):
        label = "legal"
    as_of, as_of_note = parse_as_of(result.as_of) if label == "legal" else (None, None)
    return State(
        as_of=as_of,
        warnings=[as_of_note] if as_of_note else [],
        standalone_question=result.standalone_question.strip(),
        route_label=label,
        route_reason=result.reason,
        sub_questions=[q.strip() for q in result.sub_questions if q.strip()][:MAX_SUB_QUESTIONS],
        needs_history=result.needs_history or as_of is not None,
        clarify_question=result.clarify_question if label == "ambiguous" else None,
    )


def route_after_intake(state: State) -> str:
    """Cạnh điều kiện sau intake: refuse / chitchat / clarify / retrieve."""
    label = state.get("route_label")
    if label == "out_of_scope":
        return "refuse"
    if label == "chitchat":
        return "chitchat"
    if label == "ambiguous":
        return "clarify"
    return "retrieve"
