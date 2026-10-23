"""Node `rerank` (tất định): khử trùng lặp, chấm lại bằng cross-encoder, giữ `RERANK_KEEP` đoạn.

Chấm trên `Passage.rerank_text` với câu hỏi đã mở rộng viết tắt, đúng như `Retriever.search` lúc
tune (#57). Không có reranker (cấu hình chỉ semantic) thì giữ thứ tự RRF. Graph agentic đọc
`validated` (đã lọc hiệu lực), bản cơ sở đọc `retrieved`. Đoạn chứa công thức của tool calculate
luôn được giữ (thêm vào cuối nếu rerank đẩy ra ngoài), để câu trả lời trích dẫn được công thức.
"""

from __future__ import annotations

from typing import Any, Literal

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.retrieve import query_of
from lawrag.agent.state import State
from lawrag.retrieval.abbreviations import expand_query
from lawrag.tools.base import Passage


def unique_passages(passages: list[Passage]) -> list[Passage]:
    """Giữ lần xuất hiện đầu tiên của mỗi `passage_id`, giữ thứ tự."""
    seen: set[str] = set()
    out: list[Passage] = []
    for passage in passages:
        if passage.passage_id not in seen:
            seen.add(passage.passage_id)
            out.append(passage)
    return out


def rerank(
    state: State, deps: AgentDeps, *, source: Literal["retrieved", "validated"] = "retrieved"
) -> dict[str, Any]:
    """Khử trùng, chấm lại và giữ `rerank_keep` đoạn đầu cho `context`.

    Đọc đoạn từ khóa `source`. Không có reranker thì `score` giữ điểm RRF của retriever,
    không phải điểm cross-encoder.
    """
    passages = unique_passages(state.get(source) or [])
    keep = deps.settings.rerank_keep
    if deps.reranker is None or not passages:
        return {"context": _pin_calculations(state, passages[:keep], passages)}
    scores = deps.reranker.score(expand_query(query_of(state)), [p.rerank_text for p in passages])
    ranked = sorted(zip(passages, scores, strict=True), key=lambda ps: (-ps[1], ps[0].passage_id))
    scored = [p.model_copy(update={"score": s}) for p, s in ranked]
    return {"context": _pin_calculations(state, scored[:keep], scored)}


def _pin_calculations(state: State, kept: list[Passage], pool: list[Passage]) -> list[Passage]:
    """Thêm vào cuối các đoạn chứa công thức mà rerank đã bỏ ra."""
    wanted = {c.passage_id for c in state.get("calculations") or []}
    have = {p.passage_id for p in kept}
    extra = [p for p in pool if p.passage_id in wanted and p.passage_id not in have]
    return kept + extra
