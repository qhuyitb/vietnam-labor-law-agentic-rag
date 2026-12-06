"""Bước kết thúc (tất định): ghi `outcome`, `final_answer`, `related_docs`, `escalation_reason`.

Không phải một trong 11 node của đề cương mà là điểm hội tụ của mọi nhánh kết thúc (deviation ghi
nhận). `outcome` chỉ ghi ở đây, sau khi sinh và kiểm xong. Không đủ căn cứ thì không trả lời bằng
kiến thức nội tại: đưa cảnh báo, phần mô hình nói ngữ cảnh thiếu gì, và văn bản liên quan.
Khi không còn trích dẫn nào kiểm chứng được, bản nháp không có căn cứ nên không đưa vào
`final_answer`; chỉ có cảnh báo và văn bản liên quan.

Các nhánh (đề cương "Kết thúc"):
- `refuse` → `refused`: ngoài phạm vi dùng lời từ chối cố định; câu xã giao dùng `chitchat_reply` của
  intake, rỗng, dài quá `MAX_CHITCHAT_CHARS` hay có nội dung quy định (số Điều/Khoản, số hiệu,
  tiền, tỷ lệ) thì quay về câu cố định. `clarify` của intake →
  `clarify` (câu hỏi lại). Bản cơ sở không có `route_label` nên không đi hai nhánh này.
- Ngữ cảnh vẫn mơ hồ sau vòng cuối mà không dừng hỏi được (HITL tắt) → `clarify` với câu hỏi lại của
  `grade_context`; đã hỏi lại một lần mà vẫn mơ hồ → `no_basis`.
- (b) `check_source` thấy văn bản có trên vbpl.vn nhưng kho chưa nạp → `no_basis`, câu trả lời nói rõ
  kho còn thiếu kèm link, lý do `missing_document`.
- (c) còn lại không đủ căn cứ → `no_basis`, lý do `retrieval_miss`.
- self_critique không đạt sau khi đã sửa hết cách: không bám ngữ cảnh → `no_basis`; bám một phần hay
  chưa đủ ý → `answered` kèm cảnh báo trong `warnings` (`final_answer` giữ sạch).

`escalation_reason` là mã của bảng `escalations` (`missing_document`, `retrieval_miss`,
`out_of_scope`), chi tiết vì sao nằm trong `warnings`. Mọi nhánh đều nối câu hỏi và `final_answer`
vào `chat_history` (giữ `MAX_HISTORY_TURNS` lượt cuối), để câu nối tiếp trên cùng thread, kể cả câu
trả lời cho một câu hỏi lại, có ngữ cảnh.
"""

from __future__ import annotations

import re
from typing import Any

from lawrag.agent.nodes.ask_user import clarify_text
from lawrag.agent.nodes.intake import refusal_message
from lawrag.agent.state import MAX_HISTORY_TURNS, MAX_SESSION_CONTEXT, ChatTurn, State

NO_BASIS_NOTE = "Chưa đủ căn cứ trong kho văn bản hiện có để trả lời chắc chắn câu hỏi này."
MISSING_NOTE = "Kho văn bản hiện chưa nạp văn bản cần cho câu hỏi này (có trên vbpl.vn):"
_UNVERIFIED = "không còn trích dẫn nào kiểm chứng được"
_UNGROUNDED = "self_critique: câu trả lời không bám ngữ cảnh"
# Câu xã giao do LLM viết không qua bước kiểm nào: dài quá mức này (câu mẫu dài nhất trong intake.md
# khoảng 480 ký tự) thì coi là lạc đề và dùng câu cố định
MAX_CHITCHAT_CHARS = 600
# Dấu hiệu câu xã giao đang nêu nội dung quy định: số Điều/Khoản/Điểm, số hiệu văn bản, số tiền, tỷ
# lệ. Có thì dùng câu cố định: không có nhánh nào trả lời luật bằng kiến thức nội tại (CLAUDE.md)
_LEGAL_CONTENT_RE = re.compile(
    r"(?i)\b(?:điều|khoản|điểm)\s+\d+"
    r"|\d+/(?:\d{4}/)?[A-ZĐ]"
    r"|\d[\d.,]*\s*(?:đồng|vnđ|vnd|triệu|nghìn|ngàn)\b"
    r"|\d+(?:[.,]\d+)?\s*%"
)


def _no_basis_reason(state: State, *, verify: bool) -> str | None:
    if state.get("retrieval_eval") == "incorrect" and state.get("draft_answer") is None:
        return f"ngữ cảnh không dùng được sau {state.get('iteration', 0) + 1} vòng truy xuất"
    if state.get("retrieval_eval") == "ambiguous" and state.get("draft_answer") is None:
        return "ngữ cảnh vẫn mơ hồ sau khi đã hỏi lại người dùng"
    if not state.get("context"):
        return "không truy xuất được đoạn nào"
    if state.get("has_basis") is False:
        return "mô hình báo ngữ cảnh không đủ căn cứ"
    if verify and not any(c.verified for c in state.get("citations") or []):
        return _UNVERIFIED
    return None


def finalize(state: State, *, verify: bool) -> dict[str, Any]:
    """Ghi `outcome`, `final_answer`, `related_docs`, `escalation_reason`, nối lượt hội thoại vào
    `chat_history` và lưu `session_context` khi trả lời có căn cứ (tất định, không gọi LLM)."""
    out = _finish(state, verify=verify)
    history = state.get("chat_history") or []
    turns = [
        *history,
        ChatTurn(role="user", content=state["question"]),
        ChatTurn(role="assistant", content=out["final_answer"]),
    ]
    result: dict[str, Any] = {**out, "chat_history": turns[-MAX_HISTORY_TURNS:]}
    if out.get("outcome") == "answered" and state.get("context"):
        result["session_context"] = list((state.get("context") or [])[:MAX_SESSION_CONTEXT])
    return result


def _finish(state: State, *, verify: bool) -> dict[str, Any]:
    route = state.get("route_label")
    if route == "refuse":
        kind = state.get("refuse_kind") or "out_of_scope"
        reply = (state.get("chitchat_reply") or "").strip() if kind == "chitchat" else ""
        if len(reply) > MAX_CHITCHAT_CHARS or _LEGAL_CONTENT_RE.search(reply):
            reply = ""
        return {
            "outcome": "refused",
            "final_answer": reply or refusal_message(kind),
            "related_docs": [],
            "escalation_reason": "out_of_scope" if kind == "out_of_scope" else None,
        }
    if route == "clarify":
        return {
            "outcome": "clarify",
            "final_answer": state.get("clarify_question") or refusal_message("clarify_default"),
        }
    if (
        state.get("retrieval_eval") == "ambiguous"
        and state.get("draft_answer") is None
        and state.get("clarifications", 0) == 0
    ):
        # Hết vòng mà vẫn mơ hồ, không dừng hỏi được (HITL tắt): hỏi lại là kết quả của lượt này
        return {"outcome": "clarify", "final_answer": clarify_text(state)}
    draft = (state.get("draft_answer") or "").strip()
    reason = _no_basis_reason(state, verify=verify)
    critique = state.get("critique")
    if reason is None and critique is not None and critique.grounded == "none":
        reason = _UNGROUNDED
    if reason is None:
        out: dict[str, Any] = {"outcome": "answered", "final_answer": draft}
        if critique is not None and not (critique.grounded == "full" and critique.complete):
            note = critique.feedback or "có ý chưa kiểm được trong ngữ cảnh"
            out["warnings"] = [f"câu trả lời có thể chưa đầy đủ: {note}"]
        return out
    return _no_basis(state, draft, reason)


def _no_basis(state: State, draft: str, reason: str) -> dict[str, Any]:
    related = list(dict.fromkeys(p.doc_num or p.doc_title for p in state.get("context") or []))
    missing = state.get("missing_docs") or []
    parts = [NO_BASIS_NOTE]
    if missing:
        lines = [
            f"- {' '.join(x for x in (m.doc_num or m.ref, m.title) if x)} ({m.url})"
            for m in missing
        ]
        parts.append(MISSING_NOTE + "\n" + "\n".join(lines))
    if draft and reason not in (_UNVERIFIED, _UNGROUNDED):
        parts.append(draft)
    if related:
        parts.append("Văn bản liên quan trong kho: " + "; ".join(related))
    return {
        "outcome": "no_basis",
        "final_answer": "\n\n".join(parts),
        "related_docs": related,
        "escalation_reason": "missing_document" if missing else "retrieval_miss",
        "warnings": [f"không đủ căn cứ: {reason}"],
    }
