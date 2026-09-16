"""Facade của tầng truy xuất: dense + sparse -> RRF -> rerank. Đây là thứ tool `search_legal` gọi.

Bộ lọc metadata được áp ngay trong hai nhánh tìm (Qdrant lọc trước khi tính top-k), không lọc
sau, để một bộ lọc chặt không làm rỗng danh sách top-k đã lấy về.

`Retriever` không giữ cấu hình nào ngoài ba tham số tinh chỉnh được; mọi thứ khác (mô hình,
collection, client) được tiêm vào để test chạy trên Qdrant in-memory với mô hình giả.
"""

from __future__ import annotations

from qdrant_client import QdrantClient

from lawrag.config import Settings
from lawrag.retrieval.filters import RetrievalFilters
from lawrag.retrieval.hit import Hit
from lawrag.retrieval.hybrid import rrf
from lawrag.retrieval.keyword import SparseSearch, keyword_search
from lawrag.retrieval.rerank import Reranker, rerank
from lawrag.retrieval.semantic import SemanticSearch


class Retriever:
    def __init__(
        self,
        dense: SemanticSearch,
        sparse: SparseSearch,
        reranker: Reranker | None = None,
        *,
        top_k: int = 20,
        rrf_k: int = 60,
        keep: int = 8,
    ):
        self._dense = dense
        self._sparse = sparse
        self._reranker = reranker
        self.top_k = top_k
        self.rrf_k = rrf_k
        self.keep = keep

    @property
    def reranker(self) -> Reranker | None:
        """Cho node `rerank` của Agent dùng lại đúng mô hình đã nạp, không nạp lần hai."""
        return self._reranker

    def search(self, query: str, *, filters: RetrievalFilters | None = None) -> list[Hit]:
        """Hybrid + rerank. Không có reranker thì trả `keep` chunk đầu sau RRF."""
        filters = filters or RetrievalFilters()
        dense_hits = self._dense.search(query, filters=filters, top_k=self.top_k)
        sparse_hits = keyword_search(self._sparse, query, filters=filters, top_k=self.top_k)
        merged = rrf([dense_hits, sparse_hits], k=self.rrf_k)
        if self._reranker is None:
            return merged[: self.keep]
        return rerank(query, merged, self._reranker, keep=self.keep)

    def semantic_only(self, query: str, *, filters: RetrievalFilters | None = None) -> list[Hit]:
        """Cấu hình so sánh số 2 trong đề cương: chỉ dense, không sparse, không rerank."""
        return self._dense.search(query, filters=filters or RetrievalFilters(), top_k=self.keep)

    def candidates(
        self, query: str, *, filters: RetrievalFilters | None = None, top_k: int = 40
    ) -> list[Hit]:
        """Danh sách ứng viên sau RRF, không rerank, không cắt theo `keep`.

        Dùng cho bước lọc câu hỏi nháp: đoạn nguồn phải nằm trong top 40 thì câu hỏi mới giữ.
        """
        filters = filters or RetrievalFilters()
        dense_hits = self._dense.search(query, filters=filters, top_k=top_k)
        sparse_hits = keyword_search(self._sparse, query, filters=filters, top_k=top_k)
        return rrf([dense_hits, sparse_hits], k=self.rrf_k)[:top_k]

    def sparse_only(self, query: str, *, filters: RetrievalFilters | None = None) -> list[Hit]:
        """Nhánh từ khóa đứng một mình, để so với semantic và hybrid khi đánh giá truy xuất."""
        return keyword_search(
            self._sparse, query, filters=filters or RetrievalFilters(), top_k=self.keep
        )

    @classmethod
    def from_settings(cls, settings: Settings, client: QdrantClient | None = None) -> Retriever:
        """Dựng với mô hình thật. Cần nhóm phụ thuộc `models` và Qdrant (Docker hoặc `:memory:`)."""
        from lawrag.retrieval.embedder import BGEM3Embedder
        from lawrag.retrieval.rerank import CrossEncoderReranker
        from lawrag.storage.qdrant import make_client

        client = client or make_client(settings.qdrant_url)
        embedder = BGEM3Embedder(settings.embedding_model, settings.embedding_device)
        return cls(
            SemanticSearch(client, settings.qdrant_collection, embedder),
            SparseSearch(client, settings.qdrant_collection, embedder),
            CrossEncoderReranker(settings.reranker_model, settings.embedding_device),
            top_k=settings.retrieval_top_k,
            rrf_k=settings.rrf_k,
            keep=settings.rerank_keep,
        )
