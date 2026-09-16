"""Node gộp contextualize + route + plan: một lượt LLM, structured output.

Ba bước giữ nguyên về logic (câu hỏi độc lập, nhãn phân loại, câu hỏi con) nhưng chỉ tốn một
lượt gọi trên đường đi của mọi câu hỏi. Nhãn "out_of_scope" đi thẳng tới nhánh từ chối,
"ambiguous" tới nhánh hỏi lại; chỉ "legal" mới vào vòng truy xuất.

Khi người dùng đã trả lời câu hỏi lại (HITL), node chạy lại với `clarification` để viết lại câu
hỏi độc lập có thêm chi tiết đó; nếu vẫn "ambiguous" lần hai thì graph không hỏi nữa mà kết
thúc với outcome = clarify, tránh vòng hỏi vô hạn.
"""

from __future__ import annotations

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
    reason: str = ""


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
    return State(
        standalone_question=result.standalone_question.strip(),
        route_label=label,
        route_reason=result.reason,
        sub_questions=[q.strip() for q in result.sub_questions if q.strip()][:MAX_SUB_QUESTIONS],
        needs_history=result.needs_history,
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
