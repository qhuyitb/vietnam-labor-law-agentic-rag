"""BGEM3Embedder phải truyền độ dài tối đa, không để FlagEmbedding cắt ở 512 token mặc định."""

from __future__ import annotations

from lawrag.retrieval.embedder import BGEM3Embedder


class _FakeModel:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def encode(self, texts, **kwargs):
        self.calls.append(kwargs)
        return {
            "dense_vecs": [[1.0, 0.0] for _ in texts],
            "lexical_weights": [{"7": 0.5, "3": 0.0} for _ in texts],
        }


def make_embedder(max_length: int) -> tuple[BGEM3Embedder, _FakeModel]:
    embedder = BGEM3Embedder.__new__(BGEM3Embedder)  # bỏ qua __init__, không tải trọng số
    model = _FakeModel()
    embedder._model, embedder._batch_size, embedder._max_length = model, 4, max_length
    return embedder, model


def test_documents_and_queries_are_encoded_with_the_configured_max_length():
    embedder, model = make_embedder(8192)
    embedder.embed_documents(["Điều 113. Nghỉ hằng năm"])
    embedder.embed_query("nghỉ hằng năm")
    assert [call["max_length"] for call in model.calls] == [8192, 8192]


def test_sparse_weights_keep_positive_ids_as_ints():
    embedder, _ = make_embedder(8192)
    emb = embedder.embed_query("x")
    assert emb.sparse_indices == [7] and emb.sparse_values == [0.5]
