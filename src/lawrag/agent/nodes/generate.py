"""Node `generate` (LLM): sinh câu trả lời kèm trích dẫn từ `context`, structured output.

LLM chỉ trả `passage_id` và `quote`; `doc_id`, số Điều, số Khoản lấy từ đoạn trong ngữ cảnh để
verify_citations đối chiếu. Ngữ cảnh bị cắt theo ngân sách token, đoạn bị bỏ cũng bỏ khỏi `context`
để verify đối chiếu đúng những gì LLM thấy. Lượt sinh lại (đã có `draft_answer`) nhận khối phản hồi
về trích dẫn bị loại và tăng `regenerations`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict

from lawrag.agent.deps import AgentDeps
from lawrag.agent.llm import invoke_structured, load_prompt
from lawrag.agent.nodes.retrieve import query_of
from lawrag.agent.state import Citation, State
from lawrag.tools.base import Passage

_VALIDITY = {
    "in_force": "còn hiệu lực",
    "expired_partial": "hết hiệu lực một phần",
    "expired_total": "hết hiệu lực",
    "not_yet_in_force": "chưa có hiệu lực",
    "suspended": "đang bị đình chỉ hoặc tạm ngưng",
    "obsolete": "không còn phù hợp",
}


class GeneratedCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passage_id: str
    quote: str


class GeneratedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str
    citations: list[GeneratedCitation]
    has_basis: bool


def validity_label(passage: Passage) -> str:
    """Nhãn hiệu lực tiếng Việt của đoạn để đưa vào prompt (đã bị thay thế được ưu tiên)."""
    if passage.superseded_by_doc_id:
        return "đã bị thay thế"
    return _VALIDITY.get(passage.effective_status or "", "chưa rõ hiệu lực")


def format_passage(passage: Passage) -> str:
    """Một đoạn trong prompt: mã, trích dẫn hiển thị, hiệu lực, nguyên văn. Không có phần máy sinh."""
    return (
        f"[passage_id={passage.passage_id}] {passage.citation} ({validity_label(passage)})\n"
        f"{passage.text.strip()}"
    )


def fit_context(
    passages: list[Passage], count_tokens: Callable[[str], int], budget: int
) -> tuple[list[Passage], int]:
    """Giữ đoạn theo thứ tự tới khi vượt `budget` token; đoạn đầu luôn giữ. Trả (giữ, số bỏ)."""
    kept: list[Passage] = []
    used = 0
    for passage in passages:
        cost = count_tokens(format_passage(passage))
        if kept and used + cost > budget:
            break
        kept.append(passage)
        used += cost
    return kept, len(passages) - len(kept)


def _feedback(state: State) -> str:
    if state.get("draft_answer") is None:
        return ""
    rejected = state.get("rejected_citations") or []
    if not rejected:
        return (
            "\nLượt trước câu trả lời không có trích dẫn nào kiểm chứng được; hãy trích dẫn đúng."
        )
    lines = [f"- passage_id={c.passage_id}, quote={c.quote!r}: {c.reject_reason}" for c in rejected]
    return "\nTrích dẫn bị loại ở lượt trước, hãy sửa:\n" + "\n".join(lines)


def _to_citation(generated: GeneratedCitation, by_id: dict[str, Passage]) -> Citation:
    passage = by_id.get(generated.passage_id)
    return Citation(
        passage_id=generated.passage_id,
        doc_id=passage.doc_id if passage else "",
        citation=passage.citation if passage else "",
        doc_num=passage.doc_num if passage else None,
        article_number=passage.article_number if passage else None,
        clause_number=passage.clause_number if passage else None,
        source_url=passage.source_url if passage else None,
        quote=generated.quote,
    )


def generate(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Sinh câu trả lời và trích dẫn từ `context`; ngữ cảnh rỗng thì không gọi LLM, `has_basis=False`."""
    is_retry = state.get("draft_answer") is not None
    regenerations = state.get("regenerations", 0) + (1 if is_retry else 0)
    context = state.get("context") or []
    if not context:
        return {
            "draft_answer": "",
            "citations": [],
            "rejected_citations": [],
            "has_basis": False,
            "regenerations": regenerations,
        }
    kept, dropped = fit_context(
        context, deps.count_tokens, deps.settings.generate_context_budget_tokens
    )
    warnings = [f"bỏ {dropped} đoạn cuối vì vượt ngân sách token ngữ cảnh"] if dropped else []
    system, user_template = load_prompt("generate")
    user = user_template.format(
        context="\n\n".join(format_passage(p) for p in kept),
        question=query_of(state),
        feedback=_feedback(state),
    )
    result = invoke_structured(
        deps.llm, GeneratedAnswer, [SystemMessage(content=system), HumanMessage(content=user)]
    )
    by_id = {p.passage_id: p for p in kept}
    return {
        "context": kept,
        "draft_answer": result.answer.strip(),
        "citations": [_to_citation(c, by_id) for c in result.citations],
        "rejected_citations": [],
        "has_basis": result.has_basis,
        "regenerations": regenerations,
        "warnings": warnings,
    }
