"""Node `answer_no_rag` của cấu hình so sánh số 1 (Qwen3-14B không RAG, đề cương mục 5).

Mô hình trả lời bằng kiến thức nội tại, không truy xuất, không ngữ cảnh. Chỉ dùng để đo, graph
agent và bản cơ sở không có nhánh này (CLAUDE.md: không có nhánh trả lời câu hỏi pháp lý bằng kiến
thức nội tại). Mô hình tự nêu căn cứ (số hiệu, Điều, Khoản) vào `citations` để `eval-citations`
chấm được trích dẫn sai hoặc bịa khi không có kho; các trích dẫn này không có `passage_id`,
`quote` và không được kiểm (`verified=False`). Mô hình báo không chắc (`has_basis=False`) thì ra
`no_basis`, còn lại `answered`; không có `refused` hay `clarify` vì cấu hình này không có route.
Node tự ghi `outcome` vì `finalize` coi ngữ cảnh rỗng là không đủ căn cứ.
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict, ValidationError

from lawrag.agent.deps import AgentDeps
from lawrag.agent.llm import StructuredOutputError, invoke_structured, load_prompt
from lawrag.agent.nodes.retrieve import query_of
from lawrag.agent.state import Citation, State

log = logging.getLogger(__name__)


class NoRagCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_num: str
    article: str
    clause: str | None = None


class NoRagAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str
    citations: list[NoRagCitation]
    has_basis: bool


def _to_citation(c: NoRagCitation) -> Citation:
    """Trích dẫn mô hình tự nêu, không trỏ vào đoạn nào nên không có `passage_id`, `doc_id`."""
    where = f"Điều {c.article}" if c.clause is None else f"Khoản {c.clause} Điều {c.article}"
    return Citation(
        passage_id="",
        doc_id="",
        citation=f"{where} {c.doc_num}",
        doc_num=c.doc_num,
        article_number=c.article,
        clause_number=c.clause,
    )


def answer_no_rag(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Gọi LLM một lần không ngữ cảnh; ghi câu trả lời, trích dẫn tự nêu và `outcome`."""
    system, user_template = load_prompt("answer_no_rag")
    user = user_template.format(question=query_of(state))
    try:
        result = invoke_structured(
            deps.llm, NoRagAnswer, [SystemMessage(content=system), HumanMessage(content=user)]
        )
    except (StructuredOutputError, ValidationError) as exc:
        log.warning("answer_no_rag lỗi, coi như không trả lời được", exc_info=True)
        return {
            "outcome": "no_basis",
            "final_answer": "",
            "draft_answer": "",
            "citations": [],
            "has_basis": False,
            "warnings": [f"answer_no_rag lỗi: {type(exc).__name__}"],
        }
    answer = result.answer.strip()
    return {
        "outcome": "answered" if result.has_basis else "no_basis",
        "final_answer": answer,
        "draft_answer": answer,
        "citations": [_to_citation(c) for c in result.citations],
        "has_basis": result.has_basis,
    }
