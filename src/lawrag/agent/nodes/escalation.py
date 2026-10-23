"""Bước `record_escalation` (tất định): ghi câu hỏi không trả lời được vào bảng `escalations`.

Đề cương "Hàng đợi leo thang": câu hỏi kết thúc ở nhánh thiếu văn bản, truy xuất trượt hay ngoài
phạm vi được lưu cùng ngữ cảnh đã truy xuất, chuỗi tool đã gọi và lý do, để trang quản trị xem và để
phân tích lỗi. Chạy sau `finalize`; không có `escalation_reason` hoặc không có
`deps.escalation_engine` thì không làm gì. Ghi lỗi chỉ log cảnh báo: hàng đợi hỏng không được làm
mất câu trả lời của người dùng.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy.orm import Session

from lawrag.agent.deps import AgentDeps
from lawrag.agent.state import State
from lawrag.storage.models import Escalation

log = logging.getLogger(__name__)

MAX_CONTEXT_CHARS = 1000


def escalation_row(state: State) -> Escalation:
    """Một dòng `escalations` từ state đã kết thúc."""
    missing = state.get("missing_docs") or []
    context = [
        {
            "passage_id": p.passage_id,
            "citation": p.citation,
            "score": p.score,
            "text": p.text[:MAX_CONTEXT_CHARS],
        }
        for p in state.get("context") or []
    ]
    trace = [r.model_dump(mode="json") for r in state.get("tool_trace") or []]
    return Escalation(
        question=state.get("standalone_question") or state["question"],
        reason=state["escalation_reason"],
        missing_doc_ref=", ".join(m.doc_num or m.ref for m in missing)[:200] or None,
        retrieved_context=json.dumps(context, ensure_ascii=False),
        tool_trace=json.dumps(trace, ensure_ascii=False),
    )


def record_escalation(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Ghi hàng đợi leo thang nếu câu hỏi có `escalation_reason`; không đổi state."""
    if not state.get("escalation_reason") or deps.escalation_engine is None:
        return {}
    try:
        with Session(deps.escalation_engine) as session:
            session.add(escalation_row(state))
            session.commit()
    except Exception:  # lỗi ghi hàng đợi không được làm hỏng câu trả lời
        log.warning("không ghi được hàng đợi leo thang", exc_info=True)
        return {"warnings": ["không ghi được hàng đợi leo thang"]}
    return {}
