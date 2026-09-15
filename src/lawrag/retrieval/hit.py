"""Kết quả truy xuất: một chunk kèm điểm và nguồn gốc của điểm đó.

Điểm của mỗi nhánh nằm trên thang khác nhau (cosine của dense, tích vô hướng của sparse, điểm RRF,
logit của cross-encoder), nên `Hit` ghi rõ `source` để không ai đem so hai thang với nhau. Điểm
rerank để riêng ở `rerank_score` vì node `grade_context` cần đúng điểm đó để quyết định có bỏ qua
bước chấm bằng LLM hay không.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

from lawrag.schemas import Chunk

HitSource = Literal["dense", "sparse", "hybrid", "rerank"]


@dataclass
class Hit:
    chunk: Chunk
    score: float
    source: HitSource
    rank: int = 0
    rerank_score: float | None = None

    @property
    def chunk_id(self) -> str:
        return self.chunk.chunk_id

    def with_rank(self, rank: int) -> Hit:
        return replace(self, rank=rank)


def ranked(hits: list[Hit]) -> list[Hit]:
    """Gán rank 1..n theo thứ tự hiện có của danh sách."""
    return [h.with_rank(i) for i, h in enumerate(hits, start=1)]
