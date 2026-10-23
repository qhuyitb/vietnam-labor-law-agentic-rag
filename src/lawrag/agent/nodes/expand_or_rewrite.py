"""Node `expand_or_rewrite` (LLM, đề cương 3.3 node 8): chọn cách sửa khi ngữ cảnh chưa đủ.

Khác RAG lặp thông thường (viết lại truy vấn cho mọi trường hợp), node phân biệt nguyên nhân:
`cross_reference` → đi theo quan hệ văn bản (multi-hop qua `get_related_documents`), `phrasing` →
viết lại truy vấn, `scope` → đổi chiến lược (đổi tool, nới lọc, mở rộng phạm vi). Kết quả là
`missing_kind` (agent_retrieve đọc để gợi ý chiến lược) và `retrieval_tasks` cho lần chạy tiếp.

Được gọi từ `grade_context` (mơ hồ / không dùng được) và từ `self_critique` (câu trả lời thiếu ngữ
cảnh). `incorrect` thì bỏ ngữ cảnh cũ (xóa `retrieved`), còn lại giữ để truy xuất bổ sung. Mỗi lần
qua node là một vòng ngoài mới (`iteration` + 1); bản nháp câu trả lời của vòng trước bị xóa để
`generate` sinh mới chứ không coi là lượt sinh lại.
"""

from __future__ import annotations

import logging
from typing import Any, Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from lawrag.agent.deps import AgentDeps
from lawrag.agent.llm import StructuredOutputError, invoke_structured, load_prompt
from lawrag.agent.nodes.retrieve import query_of
from lawrag.agent.state import State

log = logging.getLogger(__name__)

MAX_TASKS = 3
MAX_TRACE = 12


class ExpandResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    missing_kind: Literal["cross_reference", "phrasing", "scope"]
    tasks: list[str] = Field(default_factory=list)
    reason: str = ""


def _verdict_and_feedback(state: State) -> tuple[str, str]:
    critique = state.get("critique")
    if critique is not None and state.get("retrieval_eval") == "correct":
        # Từ self_critique: ngữ cảnh từng được chấm đủ nhưng câu trả lời vẫn thiếu
        return "câu trả lời chưa đầy đủ", critique.feedback or "câu trả lời chưa trả lời đủ câu hỏi"
    return state.get("retrieval_eval") or "ambiguous", state.get("grade_feedback") or ""


def build_messages(state: State) -> list[SystemMessage | HumanMessage]:
    system, user = load_prompt("expand_or_rewrite")
    verdict, feedback = _verdict_and_feedback(state)
    context = state.get("context") or []
    trace = state.get("tool_trace") or []
    as_of = state.get("as_of")
    return [
        SystemMessage(content=system),
        HumanMessage(
            content=user.format(
                question=query_of(state),
                verdict=verdict,
                feedback=feedback or "(không rõ)",
                as_of=f"THỜI ĐIỂM ÁP DỤNG: {as_of:%d/%m/%Y}\n" if as_of else "",
                context="\n".join(f"- [{p.passage_id}] {p.citation}" for p in context)
                or "(không có)",
                trace="\n".join(f"- {r.name} {r.args} → {r.summary}" for r in trace[-MAX_TRACE:])
                or "(không có)",
            )
        ),
    ]


def _clean(tasks: list[str], fallback: str) -> list[str]:
    out: list[str] = []
    for task in tasks:
        text = task.strip()
        if text and text.casefold() not in {t.casefold() for t in out}:
            out.append(text)
    return out[:MAX_TASKS] or [fallback]


def expand_or_rewrite(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Ghi `missing_kind`, `retrieval_tasks`, tăng `iteration`; `incorrect` thì bỏ ngữ cảnh cũ."""
    question = query_of(state)
    warnings: list[str] = []
    try:
        result = invoke_structured(deps.llm, ExpandResult, build_messages(state))
        kind, tasks = result.missing_kind, _clean(result.tasks, question)
    except (StructuredOutputError, ValidationError) as exc:
        log.warning("expand_or_rewrite lỗi, tra lại câu độc lập", exc_info=True)
        kind, tasks = "scope", [question]
        warnings.append(f"expand_or_rewrite lỗi, tra lại câu độc lập: {type(exc).__name__}")
    out: dict[str, Any] = {
        "missing_kind": kind,
        "retrieval_tasks": tasks,
        "iteration": state.get("iteration", 0) + 1,
        # Vòng mới: bản nháp và kết quả kiểm của vòng trước không còn giá trị
        "draft_answer": None,
        "has_basis": None,
        "citations": [],
        "rejected_citations": [],
        "critique": None,
        "warnings": warnings,
    }
    if state.get("retrieval_eval") == "incorrect":
        out.update({"retrieved": None, "validated": [], "context": [], "validity_notes": {}})
    return out
