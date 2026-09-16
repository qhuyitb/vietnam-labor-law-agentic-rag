"""Tìm theo ngữ nghĩa: vector dense của câu hỏi so với vector dense của chunk trên Qdrant."""

from __future__ import annotations

from qdrant_client import QdrantClient

from lawrag.retrieval.embedder import Embedder
from lawrag.retrieval.filters import RetrievalFilters, to_qdrant
from lawrag.retrieval.hit import Hit, ranked
from lawrag.storage.qdrant import DENSE_VECTOR, payload_to_chunk


class SemanticSearch:
    def __init__(self, client: QdrantClient, collection: str, embedder: Embedder):
        self._client = client
        self._collection = collection
        self._embedder = embedder

    def search(
        self, query: str, *, filters: RetrievalFilters | None = None, top_k: int = 20
    ) -> list[Hit]:
        """Top-k chunk gần nhất theo cosine, đã lọc metadata ngay trong Qdrant."""
        embedding = self._embedder.embed_query(query)
        response = self._client.query_points(
            collection_name=self._collection,
            query=embedding.dense,
            using=DENSE_VECTOR,
            query_filter=to_qdrant(filters) if filters else None,
            limit=top_k,
            with_payload=True,
        )
        hits = [
            Hit(chunk=payload_to_chunk(point.payload or {}), score=point.score, source="dense")
            for point in response.points
        ]
        return ranked(hits)
