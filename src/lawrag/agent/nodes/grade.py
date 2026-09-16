"""Node `grade_context`: chấm ngữ cảnh ba mức kiểu CRAG; bỏ qua LLM khi điểm rerank đủ cao.

Ngưỡng bỏ qua (`deps.grade_skip_threshold`) là logit của bge-reranker-v2-m3, phải tinh chỉnh trên
tập dev với đúng mô hình đó; để None thì luôn chấm bằng LLM. Ngữ cảnh rỗng thì không cần hỏi LLM:
"unusable" với lý do "scope" hoặc "phrasing" tùy đã thử mấy vòng.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from lawrag.agent.deps import AgentDeps
from lawrag.agent.llm import invoke_structured
from lawrag.agent.prompts import grade as prompt
from lawrag.agent.state import State


class Grade(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: Literal["sufficient", "ambiguous", "unusable"]
    missing_kind: Literal["none", "cross_reference", "phrasing", "scope"] = "none"
    reason: str = ""


def grade_context(state: State, deps: AgentDeps) -> State:
    context = state.get("context", [])
    if not context:
        # Vòng đầu chưa có gì: nhiều khả năng tìm sai từ; đã thử rồi mà vẫn rỗng: ngoài kho
        kind = "phrasing" if state.get("iteration", 0) == 0 else "scope"
        return State(
            retrieval_eval="unusable",
            missing_kind=kind,
            grade_reason="không có đoạn nào sau khi lọc hiệu lực",
        )

    top = context[0].score
    threshold = deps.grade_skip_threshold
    if threshold is not None and top is not None and top >= threshold:
        return State(
            retrieval_eval="sufficient",
            missing_kind="none",
            grade_reason=f"điểm rerank {top:.2f} vượt ngưỡng {threshold:.2f}, bỏ qua chấm bằng LLM",
        )

    question = state.get("standalone_question") or state["question"]
    result = invoke_structured(deps.llm, Grade, prompt.build_messages(question, context))
    kind = "none" if result.level == "sufficient" else result.missing_kind
    if result.level != "sufficient" and kind == "none":
        kind = "phrasing"
    return State(retrieval_eval=result.level, missing_kind=kind, grade_reason=result.reason)
