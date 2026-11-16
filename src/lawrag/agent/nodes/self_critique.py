"""Node `self_critique` (LLM, đề cương 3.3 node 11): câu trả lời có bám ngữ cảnh và đủ ý không.

Hai kiểu không đạt xử lý khác nhau (`route_after_critique`):
- chưa bám ngữ cảnh (`grounded` khác "full") → chỉ sinh lại, không truy xuất lại; tối đa
  `MAX_CRITIQUE_ROUNDS` lần (`generate` đếm `critique_rounds`);
- thiếu ngữ cảnh (`complete=False`) → quay lại `expand_or_rewrite` nếu còn vòng.
Hết cách thì `finalize` quyết định: không bám chút nào → `no_basis`; bám một phần hay chưa đủ ý →
`answered` kèm cảnh báo.

`generate` báo `has_basis=False` thì không gọi LLM: coi như thiếu ngữ cảnh. Structured output hỏng
thì coi như đạt kèm cảnh báo, vì `verify_citations` đã chặn trích dẫn sai ở trước.
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import ValidationError

from lawrag.agent.deps import AgentDeps
from lawrag.agent.llm import StructuredOutputError, invoke_structured, load_prompt
from lawrag.agent.nodes.generate import as_of_block, calculations_block, format_passage
from lawrag.agent.nodes.grade_context import can_loop
from lawrag.agent.nodes.retrieve import query_of
from lawrag.agent.state import Critique, State
from lawrag.config import Settings

log = logging.getLogger(__name__)

MAX_CRITIQUE_ROUNDS = 1
NO_BASIS_FEEDBACK = "mô hình sinh câu trả lời báo ngữ cảnh không đủ căn cứ"


def passed(critique: Critique | None) -> bool:
    return critique is None or (critique.grounded == "full" and critique.complete)


def build_messages(state: State) -> list[SystemMessage | HumanMessage]:
    system, user = load_prompt("self_critique")
    as_of = as_of_block(state)
    calc = calculations_block(state)
    return [
        SystemMessage(content=system),
        HumanMessage(
            content=user.format(
                question=query_of(state),
                as_of=f"{as_of}\n" if as_of else "",
                context="\n\n".join(
                    format_passage(p, state.get("as_of")) for p in state.get("context") or []
                ),
                calculations=f"{calc}\n" if calc else "",
                answer=state.get("draft_answer") or "",
            )
        ),
    ]


def self_critique(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Ghi `critique`; không gọi LLM khi mô hình đã báo không đủ căn cứ."""
    if state.get("has_basis") is False or not (state.get("draft_answer") or "").strip():
        return {"critique": Critique(grounded="none", complete=False, feedback=NO_BASIS_FEEDBACK)}
    try:
        critique = invoke_structured(deps.llm, Critique, build_messages(state))
    except (StructuredOutputError, ValidationError) as exc:
        log.warning("self_critique lỗi, coi như đạt", exc_info=True)
        return {
            "critique": Critique(grounded="full", complete=True),
            "warnings": [f"self_critique lỗi, bỏ qua bước tự đánh giá: {type(exc).__name__}"],
        }
    return {"critique": critique}


def route_after_critique(state: State, settings: Settings) -> str:
    """Đạt → finalize; chưa bám ngữ cảnh → generate (một lần); thiếu ngữ cảnh → expand_or_rewrite
    nếu còn vòng; còn lại → finalize."""
    critique = state.get("critique")
    if passed(critique):
        return "finalize"
    assert critique is not None
    no_basis = state.get("has_basis") is False
    if (
        not no_basis
        and critique.grounded != "full"
        and state.get("critique_rounds", 0) < MAX_CRITIQUE_ROUNDS
    ):
        return "generate"
    # Cấu hình 5a (bỏ CRAG): chỉ một vòng truy xuất, không có expand_or_rewrite để quay lại
    if settings.crag_enabled and (no_basis or not critique.complete) and can_loop(state, settings):
        return "expand_or_rewrite"
    return "finalize"
