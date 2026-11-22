"""Bước `ask_user` (HITL, đề cương "Kết thúc (a)"): hết vòng mà ngữ cảnh vẫn mơ hồ thì hỏi người dùng.

Không phải một trong 11 node của đề cương mà là chỗ graph tạm dừng bằng `interrupt()` của
LangGraph (cần checkpointer). Payload gửi ra là `{"type": "clarify", "question": ...}`; lớp gọi
resume bằng `Command(resume=<câu người dùng trả lời>)` (`graph.resume_question`). Khi resume, chi
tiết người dùng bổ sung được ghép vào câu độc lập, vòng lặp và ngân sách tool đặt lại, rồi truy xuất
tiếp. Mỗi câu hỏi chỉ hỏi lại một lần (`MAX_CLARIFICATIONS`).

`hitl_enabled=False` (khi đánh giá) hoặc đã hỏi đủ thì không dừng: `finalize` kết thúc với outcome
`clarify` (chưa hỏi lần nào) hoặc `no_basis` (đã hỏi mà vẫn mơ hồ).
"""

from __future__ import annotations

from typing import Any

from langgraph.types import interrupt

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.intake import refusal_message
from lawrag.agent.nodes.retrieve import query_of
from lawrag.agent.state import State

MAX_CLARIFICATIONS = 1


def clarify_text(state: State) -> str:
    return state.get("clarify_question") or refusal_message("clarify_default")


def ask_user(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Dừng graph hỏi thêm chi tiết; resume thì ghép câu trả lời vào câu hỏi và truy xuất lại."""
    if not deps.settings.hitl_enabled or state.get("clarifications", 0) >= MAX_CLARIFICATIONS:
        return {}
    reply = interrupt({"type": "clarify", "question": clarify_text(state)})
    detail = str(reply or "").strip()
    if not detail:
        return {"clarifications": state.get("clarifications", 0) + 1}
    question = f"{query_of(state)} Thông tin bổ sung từ người hỏi: {detail}"
    return {
        "standalone_question": question,
        "retrieval_tasks": [question],
        "clarifications": state.get("clarifications", 0) + 1,
        "iteration": 0,
        "tool_call_count": 0,
        "retrieval_eval": None,
        "calc_table": None,  # câu hỏi đổi nên bảng trường hợp cũ không còn đúng
        "warnings": [f"người hỏi bổ sung: {detail}"],
    }


def route_after_ask_user(state: State) -> str:
    """Đã resume với chi tiết mới (`retrieval_eval` được xóa) → truy xuất lại; còn lại → finalize."""
    return "agent_retrieve" if state.get("retrieval_eval") is None else "finalize"
