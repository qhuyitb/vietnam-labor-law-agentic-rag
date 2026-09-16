"""Node `generate`: sinh câu trả lời kèm trích dẫn bằng structured output, chỉ từ ngữ cảnh.

Trích dẫn trả về theo số thứ tự [n] của đoạn trong prompt; node đổi sang `chunk_id` để
`verify_citations` đối chiếu. Ngữ cảnh rỗng thì không gọi LLM: đó là nhánh không có căn cứ, để
`finalize` trả lời kèm cảnh báo và danh sách văn bản liên quan. Kết quả `calculate` trong
`tool_trace` được nhắc lại cho LLM để nó nêu đúng số đã tính, không tự tính lại.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from lawrag.agent.deps import AgentDeps
from lawrag.agent.llm import invoke_structured
from lawrag.agent.prompts import generate as prompt
from lawrag.agent.state import Citation, State

MAX_QUOTE_CHARS = 300


class CitationDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: int = Field(ge=1, description="số thứ tự [n] của đoạn được trích")
    quote: str = Field(default="", description="câu nguyên văn ngắn trong đoạn đó")


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str
    citations: list[CitationDraft] = Field(default_factory=list)
    no_basis: bool = False


def _calculations(state: State) -> list[str]:
    out = []
    for t in state.get("tool_trace", []):
        if t.name == "calculate" and not t.cached:
            out.append(f"{t.args.get('expression')} với {t.args.get('variables')} → {t.summary}")
    return out


def generate(state: State, deps: AgentDeps) -> State:
    context = state.get("context", [])
    if not context:
        return State(draft_answer="", citations=[], outcome="no_basis")

    question = state.get("standalone_question") or state["question"]
    result = invoke_structured(
        deps.llm,
        Answer,
        prompt.build_messages(
            question,
            context,
            warnings=state.get("warnings", []),
            calculations=_calculations(state),
            hint=state.get("generation_hint"),
            as_of=state.get("as_of"),
        ),
    )

    citations: list[Citation] = []
    seen: set[str] = set()
    for draft in result.citations:
        if not 1 <= draft.ref <= len(context):
            continue
        p = context[draft.ref - 1]
        if p.chunk_id in seen:
            continue
        seen.add(p.chunk_id)
        citations.append(
            Citation(
                chunk_id=p.chunk_id,
                citation=p.citation,
                quote=draft.quote.strip()[:MAX_QUOTE_CHARS],
                doc_id=p.doc_id,
                source_url=p.source_url,
                effective_status=p.article_eff_effect or p.eff_effect,
            )
        )

    return State(
        draft_answer=result.answer.strip(),
        citations=citations,
        regenerations=state.get("regenerations", 0) + 1,
        generation_hint=None,
        outcome="no_basis" if result.no_basis or not citations else None,
    )
