"""Node `expand_or_rewrite`: quyết định vòng truy xuất tiếp theo làm gì, theo lý do chấm thiếu.

- `cross_reference`: căn cứ nằm ở văn bản khác mà ngữ cảnh dẫn chiếu → đi multi-hop: lấy văn bản
  hướng dẫn / sửa đổi của các văn bản đang có (tool `get_related_documents`), ghi thành gợi ý để
  vòng sau tìm thẳng trong đó. Ngữ cảnh cũ giữ nguyên.
- `phrasing`: chủ đề có trong kho nhưng tìm sai từ → LLM viết lại 1–2 truy vấn bằng thuật ngữ
  luật, ghi thành gợi ý. Ngữ cảnh cũ giữ nguyên.
- `unusable` / `scope`: bỏ ngữ cảnh cũ (reset `retrieved`), gợi ý đổi tool, nới bộ lọc hiệu lực
  nếu câu hỏi về quá khứ, mở rộng phạm vi tìm.

Mỗi lần qua node này là một vòng ngoài (`iteration` + 1); graph dừng khi chạm `max_iterations`.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from lawrag.agent.deps import AgentDeps
from lawrag.agent.llm import invoke_structured
from lawrag.agent.prompts import rewrite as prompt
from lawrag.agent.state import State
from lawrag.tools.get_related_documents import (
    GetRelatedDocumentsInput,
    get_related_documents,
)

MAX_RELATED_IN_HINT = 6


class Rewrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    queries: list[str] = Field(default_factory=list)


def _tried_queries(state: State) -> list[str]:
    return [
        str(t.args.get("query"))
        for t in state.get("tool_trace", [])
        if t.name in ("search_legal", "keyword_search") and t.args.get("query")
    ]


def _cross_reference_hint(state: State, deps: AgentDeps) -> str:
    doc_ids: list[str] = []
    for p in state.get("context", []):
        if p.doc_id not in doc_ids:
            doc_ids.append(p.doc_id)
    found: list[str] = []
    missing: list[str] = []
    if deps.tools.session_factory is not None:
        for doc_id in doc_ids[:3]:
            result = get_related_documents(
                deps.tools,
                GetRelatedDocumentsInput(ref=doc_id, relation="all", direction="both", limit=20),
            )
            for r in result.related:
                if r.relation_code not in (9, 10, 12):
                    continue
                label = f"{r.doc_num or r.doc_id} ({r.label_vi})"
                (found if r.in_corpus else missing).append(label)
    found = list(dict.fromkeys(found))[:MAX_RELATED_IN_HINT]
    missing = list(dict.fromkeys(missing))[:MAX_RELATED_IN_HINT]
    parts = [
        f"Ngữ cảnh chưa đủ vì: {state.get('grade_reason') or 'căn cứ nằm ở văn bản khác'}.",
        "Đi tiếp theo tham chiếu chéo: dùng get_document hoặc search_legal với doc_nums giới hạn "
        "trong văn bản hướng dẫn / sửa đổi.",
    ]
    if found:
        parts.append("Văn bản liên quan có trong kho: " + "; ".join(found) + ".")
    if missing:
        parts.append("Văn bản liên quan CHƯA có trong kho (đừng tìm): " + "; ".join(missing) + ".")
    return " ".join(parts)


def _rewrite_hint(state: State, deps: AgentDeps) -> str:
    question = state.get("standalone_question") or state["question"]
    result = invoke_structured(
        deps.llm,
        Rewrite,
        prompt.build_messages(question, _tried_queries(state), state.get("grade_reason", "")),
    )
    queries = [q.strip() for q in result.queries if q.strip()][:2]
    if not queries:
        return "Ngữ cảnh chưa đủ; thử diễn đạt lại bằng thuật ngữ trong Bộ luật Lao động."
    return "Ngữ cảnh chưa đủ vì cách tìm chưa đúng từ ngữ. Thử search_legal với: " + " | ".join(
        f'"{q}"' for q in queries
    )


def _reset_hint(state: State) -> str:
    parts = [
        f"Kết quả vòng trước không dùng được ({state.get('grade_reason') or 'không liên quan'}); "
        "ngữ cảnh đã bị bỏ.",
        "Đổi cách tìm: dùng keyword_search với thuật ngữ chính xác, hoặc get_document nếu biết văn bản;",
    ]
    if state.get("needs_history"):
        parts.append("câu hỏi về quá khứ nên đặt validity='all';")
    parts.append("mở rộng phạm vi sang văn bản hướng dẫn nếu luật chỉ nêu nguyên tắc.")
    return " ".join(parts)


def expand_or_rewrite(state: State, deps: AgentDeps) -> State:
    level = state.get("retrieval_eval")
    kind = state.get("missing_kind", "phrasing")
    iteration = state.get("iteration", 0) + 1

    if level == "unusable" or kind == "scope":
        return State(
            iteration=iteration, retrieval_hint=_reset_hint(state), retrieved=None, context=[]
        )
    if kind == "cross_reference":
        return State(iteration=iteration, retrieval_hint=_cross_reference_hint(state, deps))
    return State(iteration=iteration, retrieval_hint=_rewrite_hint(state, deps))
