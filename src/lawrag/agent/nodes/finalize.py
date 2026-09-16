"""Ba node kết thúc: `refuse` (ngoài phạm vi), `clarify` (hỏi lại, HITL nhẹ), `finalize` (ghép câu trả lời).

`outcome` là một trong bốn loại mà bảng đánh giá tách ra: answered / clarify / refused /
no_basis. Nhánh không có căn cứ **không** để LLM trả lời bằng kiến thức nội tại: trả lời kèm cảnh
báo và liệt kê văn bản liên quan đã gặp, đồng thời ghi vào hàng đợi leo thang (bảng
`escalations`) với lý do `missing_document` nếu `check_source` từng báo văn bản tồn tại nhưng chưa
nạp, không thì `retrieval_miss`.

HITL: `clarify` gọi `interrupt()` khi `HITL_ENABLED=true`; graph dừng, UI hỏi người dùng, resume
bằng `Command(resume=<câu trả lời>)`. Khi tắt (chạy đánh giá), node kết thúc với outcome =
clarify và câu hỏi lại nằm trong `final_answer`.
"""

from __future__ import annotations

import json
from typing import Any

from langgraph.types import interrupt

from lawrag.agent.deps import AgentDeps
from lawrag.agent.state import State

DISCLAIMER = (
    "Thông tin trên tổng hợp từ văn bản pháp luật trong kho tính đến ngày snapshot, "
    "không thay thế tư vấn của luật sư."
)
MAX_RELATED = 8


def refuse(state: State, deps: AgentDeps) -> State:
    reason = state.get("route_reason") or "câu hỏi không thuộc pháp luật lao động Việt Nam"
    answer = (
        "Xin lỗi, hệ thống chỉ hỗ trợ tra cứu pháp luật lao động Việt Nam (Bộ luật Lao động, bảo "
        f"hiểm xã hội, việc làm, an toàn lao động, công đoàn) nên không trả lời câu hỏi này: {reason}."
    )
    return State(final_answer=answer, outcome="refused", escalation_reason="out_of_scope")


CHITCHAT_REPLY = (
    "Chào bạn. Tôi là trợ lý tra cứu pháp luật lao động Việt Nam: Bộ luật Lao động, bảo hiểm xã "
    "hội, việc làm, an toàn lao động, công đoàn. Bạn mô tả tình huống hoặc đặt câu hỏi, tôi sẽ "
    "trả lời kèm điều luật làm căn cứ."
)


def chitchat(state: State, deps: AgentDeps) -> State:
    """Câu xã giao: trả lời cố định, không truy xuất, không ghi leo thang.

    `outcome` vẫn là `refused` để giữ đúng bốn loại kết quả của đề cương (không phải câu hỏi pháp
    lý được trả lời), nhưng `escalation_reason` để None để hàng đợi leo thang không nhận rác.
    """
    return State(final_answer=CHITCHAT_REPLY, outcome="refused", escalation_reason=None)


def clarify(state: State, deps: AgentDeps) -> State:
    question = state.get("clarify_question") or (
        "Bạn có thể nói rõ hơn tình huống (loại hợp đồng, ai chấm dứt, mốc thời gian) không?"
    )
    if not deps.settings.hitl_enabled:
        return State(final_answer=question, outcome="clarify", escalation_reason=None)
    reply = interrupt({"type": "clarify", "question": question})
    reply_text = str(reply).strip() if reply is not None else ""
    if not reply_text:
        return State(final_answer=question, outcome="clarify")
    return State(clarification=reply_text, outcome=None)


def route_after_clarify(state: State) -> str:
    """Có câu trả lời của người dùng thì chạy tiếp; hỏi ở đầu thì về intake, hỏi cuối thì về retrieve."""
    if state.get("outcome") == "clarify" or not state.get("clarification"):
        return "end"
    return "retrieve" if state.get("retrieval_eval") else "intake"


def _related_docs(state: State) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    for p in [*state.get("retrieved", []), *state.get("context", [])]:
        seen.setdefault(
            p.doc_id,
            {
                "doc_id": p.doc_id,
                "doc_num": p.doc_num,
                "title": p.doc_title,
                "eff_effect": p.eff_effect,
                "source_url": p.source_url,
            },
        )
    return list(seen.values())[:MAX_RELATED]


def _missing_ref(state: State) -> str | None:
    for t in state.get("tool_trace", []):
        if t.name == "check_source" and "exists_not_loaded" in t.summary:
            return str(t.args.get("ref"))
    return None


def finalize(state: State, deps: AgentDeps) -> State:
    warnings = list(dict.fromkeys(state.get("warnings", [])))
    citations = state.get("citations", [])
    related = _related_docs(state)
    outcome = state.get("outcome")

    if outcome is None:
        outcome = "answered" if state.get("draft_answer") and citations else "no_basis"

    if outcome == "answered":
        parts = [state["draft_answer"], ""]
        parts.append("Căn cứ:")
        parts.extend(
            f"- {c.citation}" + (f" — {c.source_url}" if c.source_url else "") for c in citations
        )
    else:
        missing = _missing_ref(state)
        parts = [
            "Hệ thống chưa tìm được căn cứ pháp lý đủ trong kho để trả lời câu hỏi này, nên không "
            "đưa ra kết luận."
        ]
        if missing:
            parts.append(
                f"Văn bản {missing} có trên vbpl.vn nhưng kho chưa nạp; đã ghi nhận để bổ sung."
            )
        if state.get("draft_answer"):
            parts += ["", state["draft_answer"]]
        if related:
            parts += ["", "Văn bản liên quan đã tìm thấy:"]
            parts.extend(
                f"- {d['title']} {d['doc_num'] or ''}".rstrip()
                + (f" — {d['source_url']}" if d.get("source_url") else "")
                for d in related
            )
    if warnings:
        parts += ["", "Lưu ý:"]
        parts.extend(f"- {w}" for w in warnings)
    parts += ["", DISCLAIMER]

    escalation_reason = state.get("escalation_reason")
    if outcome == "no_basis":
        escalation_reason = "missing_document" if _missing_ref(state) else "retrieval_miss"
        deps.escalate(
            {
                "question": state["question"],
                "standalone_question": state.get("standalone_question"),
                "reason": escalation_reason,
                "missing_doc_ref": _missing_ref(state),
                "retrieved_context": "\n\n".join(
                    f"{p.citation}\n{p.text[:500]}" for p in state.get("context", [])
                ),
                "tool_trace": json.dumps(
                    [t.model_dump() for t in state.get("tool_trace", [])], ensure_ascii=False
                ),
            }
        )

    return State(
        final_answer="\n".join(parts).strip(),
        outcome=outcome,
        escalation_reason=escalation_reason,
        related_docs=related,
        warnings=[],
    )
