"""Bước `record_escalation` (tất định): ghi câu hỏi không trả lời được vào bảng `escalations`.

Đề cương "Hàng đợi leo thang": câu hỏi kết thúc ở nhánh thiếu văn bản, truy xuất trượt hay ngoài
phạm vi được lưu cùng ngữ cảnh đã truy xuất, chuỗi tool đã gọi và lý do, để trang quản trị xem và để
phân tích lỗi. Chạy sau `finalize`; không có `escalation_reason` hoặc không có
`deps.escalation_engine` thì không làm gì. Ghi lỗi chỉ log cảnh báo: hàng đợi hỏng không được làm
mất câu trả lời của người dùng.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from lawrag.agent.deps import AgentDeps
from lawrag.agent.state import State
from lawrag.storage.models import Escalation

log = logging.getLogger(__name__)

MAX_CONTEXT_CHARS = 1000


def utcnow() -> datetime:
    # Giờ UTC không kèm múi giờ, cùng kiểu cột DateTime (như lawrag.api.deps.utcnow; agent không phụ
    # thuộc gói api)
    return datetime.now(UTC).replace(tzinfo=None)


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


def question_key(question: str) -> str:
    """Khóa gộp câu trùng: SHA-256 của câu hỏi đã gộp khoảng trắng và viết thường."""
    normalized = " ".join(question.split()).lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def record_escalation(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Ghi hàng đợi leo thang nếu câu hỏi có `escalation_reason`; không đổi state.

    Đã có dòng chưa xử lý cùng câu hỏi (chuẩn hóa) và cùng lý do thì tăng `occurrences`, cập nhật lần
    gặp gần nhất và thay ngữ cảnh, chuỗi tool bằng lần mới (để xem lần gần đây nhất); không thêm dòng
    trùng. Dòng đã xử lý mà câu hỏi lại thất bại thì mở dòng mới: lần xử lý trước chưa đủ."""
    if not state.get("escalation_reason") or deps.escalation_engine is None:
        return {}
    row = escalation_row(state)
    row.question_key = question_key(row.question)
    row.last_seen_at = utcnow()
    try:
        with Session(deps.escalation_engine) as session:
            existing = session.scalar(
                select(Escalation)
                .where(
                    Escalation.question_key == row.question_key,
                    Escalation.reason == row.reason,
                    Escalation.resolved.is_(False),
                )
                .order_by(Escalation.id.desc())
                .limit(1)
            )
            if existing is None:
                session.add(row)
            else:
                existing.occurrences = (existing.occurrences or 1) + 1
                existing.last_seen_at = row.last_seen_at
                existing.missing_doc_ref = row.missing_doc_ref
                existing.retrieved_context = row.retrieved_context
                existing.tool_trace = row.tool_trace
            session.commit()
    except Exception:  # lỗi ghi hàng đợi không được làm hỏng câu trả lời
        log.warning("không ghi được hàng đợi leo thang", exc_info=True)
        return {"warnings": ["không ghi được hàng đợi leo thang"]}
    return {}
