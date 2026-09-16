"""Rerank bằng cross-encoder, giữ 5–8 chunk, trả kèm điểm để node `grade_context` dùng.

Cross-encoder đọc cặp (câu hỏi, chunk) cùng lúc nên chính xác hơn so sánh hai vector rời, nhưng
đắt, vì thế chỉ chạy trên vài chục ứng viên sau RRF. Điểm trả về là logit thô của mô hình, không
chuẩn hóa: ngưỡng "điểm cao thì bỏ qua bước chấm bằng LLM" của `grade_context` phải được tinh
chỉnh trên tập dev với đúng mô hình reranker này, đổi mô hình là phải chỉnh lại ngưỡng.

Văn bản đưa vào rerank là `embedding_text` (chuỗi ngữ cảnh + nguyên văn), không phải `text`
trần, để mô hình biết chunk thuộc văn bản nào. Tiêu đề máy sinh, nếu có, cũng nằm trong đó; đây
là bước truy xuất nên được phép, khác với trích dẫn.
"""

from __future__ import annotations

from typing import Protocol

from lawrag.retrieval.hit import Hit, ranked


class Reranker(Protocol):
    def score(self, query: str, texts: list[str]) -> list[float]: ...


class CrossEncoderReranker:
    """bge-reranker-v2-m3 qua sentence-transformers. Import lười, xem `embedder.py`."""

    def __init__(self, model_name: str = "BAAI/bge-reranker-v2-m3", device: str = "cpu"):
        from sentence_transformers import CrossEncoder

        self._model = CrossEncoder(model_name, device=device)

    def score(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        return [float(s) for s in self._model.predict([(query, t) for t in texts])]


def rerank(query: str, hits: list[Hit], reranker: Reranker, *, keep: int = 8) -> list[Hit]:
    """Chấm lại toàn bộ `hits`, sắp theo điểm giảm dần, giữ `keep` chunk đầu."""
    if not hits:
        return []
    scores = reranker.score(query, [h.chunk.embedding_text for h in hits])
    rescored = [
        Hit(chunk=h.chunk, score=s, source="rerank", rerank_score=s)
        for h, s in zip(hits, scores, strict=True)
    ]
    rescored.sort(key=lambda h: (-h.score, h.chunk_id))
    return ranked(rescored[:keep])
