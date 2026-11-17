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

Mỗi đoạn đưa vào prompt kèm nhãn hiệu lực giống prompt sinh câu trả lời (`validity_label`, tính theo
thời điểm áp dụng nếu có). Buổi đo 30/10 (q3-03, q3-11): đoạn đúng của 90/2019/NĐ-CP đã có trong ngữ
cảnh cùng ba nghị định lương tối thiểu cũ, mô hình chấm không biết đoạn nào áp dụng vào ngày hỏi nên
chấm "ambiguous" và hỏi lại người dùng nghị định nào có hiệu lực.

`clarify_question` đặt lại mỗi lần chấm: trước đây chỉ ghi khi có, nên câu hỏi lại của vòng trước còn
sót sang vòng sau dù vòng sau mô hình không hỏi lại.

Kiểm tất định trước khi chấm (vòng đầu, còn vòng): đoạn nào trong ngữ cảnh giao quy định chi tiết
("Chính phủ quy định chi tiết", "Bộ trưởng … quy định chi tiết", "theo quy định của Chính phủ") mà
ngữ cảnh và các đoạn đã truy xuất chưa có đoạn nào của văn bản hướng dẫn văn bản đó (có trong kho,
`tools.resolve.guidance_doc_ids`) thì chấm "ambiguous" không cần LLM, kèm số hiệu văn bản hướng dẫn,
để `expand_or_rewrite` đi theo quan hệ văn bản. Buổi đo 01/11: ở 4/6 câu dev và 10/15 câu test nhóm
2, 5 thiếu nghị định/thông tư của nhãn, ngữ cảnh đã có Điều luật giao quy định chi tiết; đường bỏ qua
chấm (điểm rerank cao) và LLM đều chấm "correct" vì Điều luật trả lời được ý chính. Chỉ ép một lần
(vòng 0); vòng sau chấm như thường để không lặp khi kho không lấy được văn bản hướng dẫn.

Mỗi lần chấm thêm một `GradeRecord` vào `grade_log` (cả khi bỏ qua LLM), để file kết quả của
`make agent-dev` cho biết vòng nào bị chấm mơ hồ và vì sao, không phải mở trace trên Langfuse.
"""

from __future__ import annotations

import logging
import re
from datetime import date
from typing import Any, Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.orm import Session

from lawrag.agent.calc_table import needs_calc
from lawrag.agent.deps import AgentDeps
from lawrag.agent.llm import StructuredOutputError, invoke_structured, load_prompt
from lawrag.agent.nodes.generate import validity_label
from lawrag.agent.nodes.retrieve import query_of
from lawrag.agent.state import GradeRecord, State
from lawrag.config import Settings
from lawrag.storage.models import Document
from lawrag.tools.base import Passage
from lawrag.tools.resolve import guidance_doc_ids

log = logging.getLogger(__name__)

GRADE_PASSAGE_CHARS = 800
# Câu giao quy định chi tiết cho văn bản cấp dưới
DELEGATION_RE = re.compile(
    r"(?:Chính phủ|Bộ trưởng[^.;:\n]{0,80}?)\s+quy định(?:\s+chi tiết)?|theo quy định của Chính phủ"
)
MAX_GUIDANCE_LISTED = 8
DEAD_EFFECTS = frozenset({"expired_total", "obsolete"})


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


def _format(p: Passage, as_of: date | None = None) -> str:
    text = " ".join(p.text.split())
    if len(text) > GRADE_PASSAGE_CHARS:
        text = text[:GRADE_PASSAGE_CHARS] + "…"
    return f"[{p.passage_id}] {p.citation} ({validity_label(p, as_of)})\n{text}"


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
                context="\n\n".join(_format(p, as_of) for p in context),
            )
        ),
    ]


def _delegates(p: Passage) -> bool:
    """Đoạn của văn bản giao quy định chi tiết cho cấp dưới: Luật, Bộ luật, Nghị định."""
    num = p.doc_num or ""
    return "/QH" in num or "NĐ-CP" in num or (p.doc_type or "") in ("Luật", "Bộ luật", "Nghị định")


def missing_guidance(state: State, deps: AgentDeps, context: list[Passage]) -> str | None:
    """Mô tả văn bản hướng dẫn còn thiếu khi một đoạn giao quy định chi tiết; None nếu không thiếu.

    Không có kho PostgreSQL (`deps.tools.engine`) thì không kiểm.
    """
    engine = deps.tools.engine if deps.tools is not None else None
    if engine is None:
        return None
    present = {p.doc_id for p in [*context, *(state.get("retrieved") or [])]}
    delegating: dict[str, Passage] = {}
    for p in context:
        if p.doc_id not in delegating and _delegates(p) and DELEGATION_RE.search(p.text):
            delegating[p.doc_id] = p
    if not delegating:
        return None
    parts: list[str] = []
    with Session(engine) as session:
        for doc_id, p in delegating.items():
            guides = guidance_doc_ids(session, doc_id)
            if not guides or present & set(guides):
                continue
            docs = [session.get(Document, g) for g in guides]
            alive = [d for d in docs if d is not None and d.eff_effect not in DEAD_EFFECTS]
            # Nghị định trước thông tư: nghị định là bước hướng dẫn trực tiếp của luật
            alive.sort(key=lambda d: "NĐ-CP" not in (d.doc_num or ""))
            names = [d.doc_num or d.doc_id for d in alive][:MAX_GUIDANCE_LISTED]
            if not names:
                continue
            where = f"Điều {p.article_number} " if p.article_number else ""
            parts.append(
                f"{where}{p.doc_num or p.doc_title} giao quy định chi tiết; ngữ cảnh chưa có đoạn nào "
                f"của văn bản hướng dẫn ({', '.join(names)})"
            )
    return "; ".join(parts) or None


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
    if state.get("iteration", 0) == 0 and can_loop(state, deps.settings):
        missing = missing_guidance(state, deps, context)
        if missing:
            out = _record(state, context, "ambiguous", missing, skipped=True)
            out["clarify_question"] = None
            out["warnings"] = [f"grade_context: {missing}"]
            return out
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
    out["clarify_question"] = clarify
    return out


def route_after_grade(state: State, settings: Settings) -> str:
    """Đủ → generate; còn vòng → expand_or_rewrite; hết vòng: mơ hồ → ask_user, không dùng được
    → finalize. Mơ hồ mà câu cần tính và bật cờ bảng trường hợp (nhánh B, deviation #72) thì sang
    generate trước; bảng không đạt thì `route_after_generate` đưa về ask_user."""
    verdict = state.get("retrieval_eval")
    if verdict == "correct":
        return "generate"
    if can_loop(state, settings):
        return "expand_or_rewrite"
    if verdict == "ambiguous":
        # Deviation #66: chỉ hỏi lại khi thiếu chi tiết của người hỏi; thiếu ở phía kho thì trả lời.
        # Deviation #72 (nhánh B): câu tính toán đi generate thử bảng trường hợp trước; bảng không đạt
        # thì generate không sinh câu trả lời và `route_after_generate` đưa sang hỏi lại như cũ.
        if state.get("clarify_question") and not needs_calc(state, settings):
            return "ask_user"
        return "generate"
    return "finalize"
