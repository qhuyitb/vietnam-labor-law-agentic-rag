"""Node `rerank` (tất định): khử trùng lặp, chấm lại bằng cross-encoder, giữ `rerank_keep` đoạn.

Nhánh dense / sparse đã được gộp bằng RRF ngay trong tool `search_legal`; ở node này ngữ cảnh gom
từ nhiều lượt tool và nhiều vòng, nên việc còn lại là chấm lại toàn bộ theo câu hỏi độc lập và
cắt xuống số đoạn đưa cho LLM. Điểm rerank ghi vào `Passage.score` để `grade_context` quyết định
có bỏ qua bước chấm bằng LLM hay không. Không có reranker (test, hoặc máy chưa cài nhóm `models`)
thì giữ nguyên thứ tự sau lọc hiệu lực.
"""

from __future__ import annotations

from lawrag.agent.deps import AgentDeps
from lawrag.agent.state import State


def rerank(state: State, deps: AgentDeps) -> State:
    passages = list(state.get("context", []))
    keep = deps.settings.rerank_keep
    if not passages:
        return State(context=[])
    if deps.reranker is None:
        return State(context=passages[:keep])

    query = state.get("standalone_question") or state["question"]
    texts = [f"{p.citation}\n{p.text}" for p in passages]
    scores = deps.reranker.score(query, texts)
    rescored = [
        p.model_copy(update={"score": float(s)}) for p, s in zip(passages, scores, strict=True)
    ]
    rescored.sort(key=lambda p: (-(p.score or 0.0), p.chunk_id))
    return State(context=rescored[:keep])
