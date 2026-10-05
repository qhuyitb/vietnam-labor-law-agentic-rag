"""Embedder: biến văn bản thành vector dense và sparse của BGE-M3.

`Embedder` là Protocol để phần còn lại của `retrieval/` và `processing/indexer.py` không dính vào
thư viện mô hình. Test dùng một embedder giả tất định (`tests/retrieval/fakes.py`), còn lúc chạy
thật thì `BGEM3Embedder` bọc `FlagEmbedding`, import lười để máy chưa cài nhóm `models` vẫn
import được package này.

Một mô hình cho cả hai vector: BGE-M3 trả đồng thời dense 1024 chiều và trọng số từ vựng
(`lexical_weights`, token id -> trọng số). Trọng số từ vựng đó chính là vector sparse nạp vào
Qdrant, thay cho BM25 riêng, đúng hình dạng collection ở `storage/qdrant.py`.

Độ dài tối đa phải truyền tường minh (`max_length`): FlagEmbedding mặc định cắt ở 512 token mà
không cảnh báo, nên trước đây phần cuối của 18,5% chunk không bao giờ được embedding. Bên đánh chỉ
mục và bên embedding câu hỏi đọc cùng `EMBEDDING_MAX_LENGTH` để vector hai bên khớp nhau.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Embedding:
    dense: list[float]
    sparse_indices: list[int]
    sparse_values: list[float]


class Embedder(Protocol):
    def embed_documents(self, texts: list[str]) -> list[Embedding]: ...

    def embed_query(self, text: str) -> Embedding: ...


def _lexical_to_sparse(weights: dict) -> tuple[list[int], list[float]]:
    """`lexical_weights` của FlagEmbedding có khóa là token id dạng chuỗi; Qdrant cần int."""
    items = sorted((int(k), float(v)) for k, v in weights.items() if float(v) > 0)
    return [i for i, _ in items], [v for _, v in items]


class BGEM3Embedder:
    """BGE-M3 qua FlagEmbedding. Chưa chạy thử trên máy không có nhóm phụ thuộc `models`."""

    def __init__(
        self,
        model_name: str = "BAAI/bge-m3",
        device: str = "cpu",
        batch_size: int = 16,
        max_length: int = 8192,
    ):
        from FlagEmbedding import BGEM3FlagModel  # import lười, xem docstring module

        self._model = BGEM3FlagModel(model_name, use_fp16=device != "cpu", device=device)
        self._batch_size = batch_size
        self._max_length = max_length

    def _encode(self, texts: list[str]) -> list[Embedding]:
        out = self._model.encode(
            texts,
            batch_size=self._batch_size,
            max_length=self._max_length,
            return_dense=True,
            return_sparse=True,
            return_colbert_vecs=False,
        )
        result: list[Embedding] = []
        for dense, lexical in zip(out["dense_vecs"], out["lexical_weights"], strict=True):
            indices, values = _lexical_to_sparse(lexical)
            result.append(
                Embedding(
                    dense=[float(x) for x in dense], sparse_indices=indices, sparse_values=values
                )
            )
        return result

    def embed_documents(self, texts: list[str]) -> list[Embedding]:
        return self._encode(texts)

    def embed_query(self, text: str) -> Embedding:
        return self._encode([text])[0]
