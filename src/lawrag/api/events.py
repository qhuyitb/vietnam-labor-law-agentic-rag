"""Tóm gọn phần state một node vừa ghi thành sự kiện `step` của `/stream`.

Chỉ gửi tên node và vài trường đủ để giao diện hiện "đang làm gì": tool nào với tham số gì, chấm
ngữ cảnh ra sao, sinh được bao nhiêu trích dẫn. Không gửi nguyên văn đoạn luật hay cả state.
"""

from __future__ import annotations

from typing import Any

from lawrag.tools.base import Passage

TOP_PASSAGES = 5


def _top(passages: list[Passage] | None) -> list[dict[str, Any]]:
    return [
        {
            "passage_id": p.passage_id,
            "citation": p.citation,
            "score": None if p.score is None else round(p.score, 3),
        }
        for p in (passages or [])[:TOP_PASSAGES]
    ]


def _intake(u: dict[str, Any]) -> dict[str, Any]:
    as_of = u.get("as_of")
    return {
        "route_label": u.get("route_label"),
        "standalone_question": u.get("standalone_question"),
        "sub_questions": u.get("sub_questions") or [],
        "as_of": as_of.isoformat() if as_of else None,
    }


def _agent_retrieve(u: dict[str, Any]) -> dict[str, Any]:
    return {
        "tools": [
            {"name": r.name, "args": r.args, "passages": r.passages, "cached": r.cached}
            for r in u.get("tool_trace") or []
        ],
        "tool_call_count": u.get("tool_call_count"),
    }


def _grade(u: dict[str, Any]) -> dict[str, Any]:
    return {
        "retrieval_eval": u.get("retrieval_eval"),
        "grade_skipped": u.get("grade_skipped"),
        "feedback": u.get("grade_feedback"),
    }


def _verify(u: dict[str, Any]) -> dict[str, Any]:
    citations = u.get("citations") or []
    return {
        "verified": sum(c.verified for c in citations),
        "rejected": len(u.get("rejected_citations") or []),
    }


def _critique(u: dict[str, Any]) -> dict[str, Any]:
    c = u.get("critique")
    return {"grounded": c.grounded, "complete": c.complete} if c else {}


_SUMMARIES = {
    "intake": _intake,
    "agent_retrieve": _agent_retrieve,
    "filter_validity": lambda u: {"kept": len(u.get("validated") or [])},
    "rerank": lambda u: {"top": _top(u.get("context"))},
    "grade_context": _grade,
    "expand_or_rewrite": lambda u: {
        "missing_kind": u.get("missing_kind"),
        "retrieval_tasks": u.get("retrieval_tasks") or [],
    },
    "ask_user": lambda u: {"clarifications": u.get("clarifications")},
    "generate": lambda u: {
        "has_basis": u.get("has_basis"),
        "citations": len(u.get("citations") or []),
    },
    "verify_citations": _verify,
    "self_critique": _critique,
    "finalize": lambda u: {"outcome": u.get("outcome")},
}


def step_payload(node: str, update: dict[str, Any] | None) -> dict[str, Any] | None:
    """Dữ liệu sự kiện `step` của một node; None với node không cần báo (record_escalation, ...)."""
    summarize = _SUMMARIES.get(node)
    if summarize is None:
        return None
    return {"node": node, **summarize(update or {})}
