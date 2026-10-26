"""Node `grade_context` (retrieval evaluator, đề cương 3.3 node 7): chấm ngữ cảnh ba mức kiểu CRAG.

- `correct`: đủ, đi sinh câu trả lời.
- `ambiguous`: liên quan nhưng thiếu; giữ ngữ cảnh, truy xuất bổ sung. Hết vòng mà vẫn mơ hồ thì hỏi
  lại người dùng (`ask_user`, HITL).
- `incorrect`: không dùng được; `expand_or_rewrite` bỏ ngữ cảnh và đổi chiến lược. Hết vòng thì kết
  thúc không đủ căn cứ.

Bỏ qua LLM khi điểm rerank cao nhất đã rõ: ≥ `grade_skip_high` là `correct`, ≤ `grade_skip_low` là
`incorrect` (`grade_skipped=True`); chỉ gọi LLM ở vùng xám. Không có reranker thì điểm là RRF, không
so được với ngưỡng, nên luôn gọi LLM. Vòng bị cắt vì ngân sách (`truncated`) thì luôn gọi LLM và báo
cho mô hình biết. Structured output hỏng thì coi như `correct` kèm cảnh báo: chấm hỏng không được
làm câu hỏi lặp thêm vòng, `self_critique` và `verify_citations` vẫn chặn phía sau.

Mỗi lần chấm thêm một `GradeRecord` vào `grade_log` (cả khi bỏ qua LLM), để file kết quả của
`make agent-dev` cho biết vòng nào bị chấm mơ hồ và vì sao, không phải mở trace trên Langfuse.
"""

from __future__ import annotations

import logging
from typing import Any, Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict, ValidationError

from lawrag.agent.deps import AgentDeps
from lawrag.agent.llm import StructuredOutputError, invoke_structured, load_prompt
from lawrag.agent.nodes.retrieve import query_of
from lawrag.agent.state import GradeRecord, State
from lawrag.config import Settings
from lawrag.tools.base import Passage

log = logging.getLogger(__name__)

GRADE_PASSAGE_CHARS = 800


class GradeResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retrieval_eval: Literal["correct", "ambiguous", "incorrect"]
    missing: str = ""
    clarify_question: str | None = None


def can_loop(state: State, settings: Settings) -> bool:
    """Còn được truy xuất thêm một vòng ngoài: chưa hết `max_iterations`, chưa chạm ngân sách tổng."""
    return (
        state.get("iteration", 0) + 1 < settings.max_iterations
        and state.get("tool_call_count", 0) < settings.max_tool_calls_total
    )


def _format(p: Passage) -> str:
    text = " ".join(p.text.split())
    if len(text) > GRADE_PASSAGE_CHARS:
        text = text[:GRADE_PASSAGE_CHARS] + "…"
    return f"[{p.passage_id}] {p.citation}\n{text}"


def build_messages(state: State, context: list[Passage]) -> list[SystemMessage | HumanMessage]:
    system, user = load_prompt("grade_context")
    subs = state.get("sub_questions") or []
    as_of = state.get("as_of")
    return [
        SystemMessage(content=system),
        HumanMessage(
            content=user.format(
                question=query_of(state),
                sub_questions=("CÂU HỎI CON:\n" + "\n".join(f"- {s}" for s in subs) + "\n")
                if subs
                else "",
                as_of=f"THỜI ĐIỂM ÁP DỤNG: {as_of:%d/%m/%Y}\n" if as_of else "",
                truncated=(
                    "LƯU Ý: lần truy xuất vừa rồi bị cắt vì hết ngân sách gọi tool, ngữ cảnh có "
                    "thể chưa đủ.\n"
                )
                if state.get("truncated")
                else "",
                context="\n\n".join(_format(p) for p in context),
            )
        ),
    ]


def _skip(state: State, deps: AgentDeps, context: list[Passage]) -> str | None:
    if deps.reranker is None or state.get("truncated"):
        return None
    scores = [p.score for p in context if p.score is not None]
    if not scores:
        return None
    top = max(scores)
    if top >= deps.settings.grade_skip_high:
        return "correct"
    if top <= deps.settings.grade_skip_low:
        return "incorrect"
    return None


def _record(
    state: State,
    context: list[Passage],
    verdict: str,
    missing: str,
    *,
    skipped: bool,
    clarify: str | None = None,
) -> dict[str, Any]:
    """Phần trả về chung của một lần chấm, kèm một dòng `grade_log`."""
    scores = [p.score for p in context if p.score is not None]
    entry = GradeRecord(
        iteration=state.get("iteration", 0),
        retrieval_eval=verdict,  # type: ignore[arg-type]
        missing=missing,
        clarify_question=clarify,
        skipped=skipped,
        top_score=max(scores) if scores else None,
        truncated=bool(state.get("truncated")),
    )
    return {
        "retrieval_eval": verdict,
        "grade_feedback": missing,
        "grade_skipped": skipped,
        "grade_log": [entry],
    }


def grade_context(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Ghi `retrieval_eval`, `grade_feedback`, `grade_skipped`, `grade_log`, và `clarify_question`
    khi mơ hồ."""
    context = state.get("context") or []
    if not context:
        return _record(state, context, "incorrect", "không truy xuất được đoạn nào", skipped=True)
    skipped = _skip(state, deps, context)
    if skipped is not None:
        feedback = "" if skipped == "correct" else "điểm rerank cao nhất dưới ngưỡng"
        return _record(state, context, skipped, feedback, skipped=True)
    try:
        result = invoke_structured(deps.llm, GradeResult, build_messages(state, context))
    except (StructuredOutputError, ValidationError) as exc:
        log.warning("grade_context lỗi, coi như đủ", exc_info=True)
        out = _record(state, context, "correct", "", skipped=False)
        out["warnings"] = [f"grade_context lỗi, coi như ngữ cảnh đủ: {type(exc).__name__}"]
        return out
    asked = (result.clarify_question or "").strip()
    clarify = asked if result.retrieval_eval == "ambiguous" and asked else None
    out = _record(
        state,
        context,
        result.retrieval_eval,
        result.missing.strip(),
        skipped=False,
        clarify=clarify,
    )
    if clarify:
        out["clarify_question"] = clarify
    return out


def route_after_grade(state: State, settings: Settings) -> str:
    """Đủ → generate; còn vòng → expand_or_rewrite; hết vòng: mơ hồ → ask_user, không dùng được
    → finalize."""
    verdict = state.get("retrieval_eval")
    if verdict == "correct":
        return "generate"
    if can_loop(state, settings):
        return "expand_or_rewrite"
    if verdict == "ambiguous":
        return "ask_user"
    return "finalize"
