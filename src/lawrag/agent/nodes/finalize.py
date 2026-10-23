"""Bước kết thúc (tất định): ghi `outcome`, `final_answer`, `related_docs`.

Không phải một trong 11 node của đề cương mà là điểm hội tụ của mọi nhánh kết thúc (deviation ghi
nhận). `outcome` chỉ ghi ở đây, sau khi sinh và kiểm xong. Không đủ căn cứ thì không trả lời bằng
kiến thức nội tại: đưa cảnh báo, phần mô hình nói ngữ cảnh thiếu gì, và văn bản liên quan.
Khi không còn trích dẫn nào kiểm chứng được, bản nháp không có căn cứ nên không đưa vào
`final_answer`; chỉ có cảnh báo và văn bản liên quan.
Nhánh `refuse` → `refused` (lời từ chối cố định), nhánh `clarify` → `clarify` (câu hỏi lại); bản cơ sở
không có `route_label` nên không đi hai nhánh này.
Mọi nhánh đều nối câu hỏi và `final_answer` vào `chat_history` (giữ `MAX_HISTORY_TURNS` lượt cuối),
để câu nối tiếp trên cùng thread, kể cả câu trả lời cho một câu hỏi lại, có ngữ cảnh.
"""

from __future__ import annotations

from typing import Any

from lawrag.agent.nodes.intake import refusal_message
from lawrag.agent.state import MAX_HISTORY_TURNS, ChatTurn, State

NO_BASIS_NOTE = "Chưa đủ căn cứ trong kho văn bản hiện có để trả lời chắc chắn câu hỏi này."
_UNVERIFIED = "không còn trích dẫn nào kiểm chứng được"


def _no_basis_reason(state: State, *, verify: bool) -> str | None:
    if not state.get("context"):
        return "không truy xuất được đoạn nào"
    if state.get("has_basis") is False:
        return "mô hình báo ngữ cảnh không đủ căn cứ"
    if verify and not any(c.verified for c in state.get("citations") or []):
        return _UNVERIFIED
    return None


def finalize(state: State, *, verify: bool) -> dict[str, Any]:
    """Ghi `outcome`, `final_answer`, `related_docs`, `escalation_reason` và nối lượt hội thoại vào
    `chat_history` (tất định, không gọi LLM)."""
    out = _finish(state, verify=verify)
    history = state.get("chat_history") or []
    turns = [
        *history,
        ChatTurn(role="user", content=state["question"]),
        ChatTurn(role="assistant", content=out["final_answer"]),
    ]
    return {**out, "chat_history": turns[-MAX_HISTORY_TURNS:]}


def _finish(state: State, *, verify: bool) -> dict[str, Any]:
    route = state.get("route_label")
    if route == "refuse":
        kind = state.get("refuse_kind") or "out_of_scope"
        return {
            "outcome": "refused",
            "final_answer": refusal_message(kind),
            "related_docs": [],
            "escalation_reason": "out_of_scope" if kind == "out_of_scope" else None,
        }
    if route == "clarify":
        return {
            "outcome": "clarify",
            "final_answer": state.get("clarify_question") or refusal_message("clarify_default"),
        }
    draft = (state.get("draft_answer") or "").strip()
    reason = _no_basis_reason(state, verify=verify)
    if reason is None:
        return {"outcome": "answered", "final_answer": draft}
    related = list(dict.fromkeys(p.doc_num or p.doc_title for p in state.get("context") or []))
    parts = [NO_BASIS_NOTE]
    if draft and reason != _UNVERIFIED:
        parts.append(draft)
    if related:
        parts.append("Văn bản liên quan trong kho: " + "; ".join(related))
    return {
        "outcome": "no_basis",
        "final_answer": "\n\n".join(parts),
        "related_docs": related,
        "escalation_reason": reason,
    }
