"""Facade của tầng truy xuất: dense + sparse -> RRF -> rerank. Đây là thứ tool `search_legal` gọi.

Bộ lọc metadata được áp ngay trong hai nhánh tìm (Qdrant lọc trước khi tính top-k), không lọc
sau, để một bộ lọc chặt không làm rỗng danh sách top-k đã lấy về.

`Retriever` không giữ cấu hình nào ngoài ba tham số tinh chỉnh được; mọi thứ khác (mô hình,
collection, client) được tiêm vào để test chạy trên Qdrant in-memory với mô hình giả.
"""

from __future__ import annotations

from time import perf_counter

from qdrant_client import QdrantClient

from lawrag.config import Settings
from lawrag.retrieval.filters import RetrievalFilters
from lawrag.retrieval.hit import Hit
from lawrag.retrieval.hybrid import rrf
from lawrag.retrieval.keyword import SparseSearch, keyword_lookup
from lawrag.retrieval.rerank import Reranker, rerank
from lawrag.retrieval.semantic import SemanticSearch


class Retriever:
    def __init__(
        self,
        dense: SemanticSearch,
        sparse: SparseSearch,
        reranker: Reranker | None = None,
        *,
        top_k: int = 10,
        rrf_k: int = 60,
        keep: int = 8,
    ):
        self._dense = dense
        self._sparse = sparse
        self._reranker = reranker
        self.top_k = top_k
        self.rrf_k = rrf_k
        self.keep = keep
        # Thời gian (giây) từng chặng của lần `search` gần nhất: dense, sparse, rerank. Mỗi nhánh
        # dense/sparse tính cả thời gian embedding câu hỏi của nó.
        self.last_timings: dict[str, float] = {}
        # Số hiệu câu hỏi nêu đích danh mà bộ lọc hiệu lực đã ẩn ở lần `search` gần nhất, để tool
        # `search_legal` báo cho Agent thay vì im lặng trả văn bản khác (`keyword.KeywordResult`)
        self.last_hidden_doc_nums: list[str] = []

    def candidates(self, query: str, *, filters: RetrievalFilters | None = None) -> list[Hit]:
        """Toàn bộ ứng viên sau RRF (dense + sparse), đúng danh sách mà bước rerank nhận."""
        filters = filters or RetrievalFilters()
        timings: dict[str, float] = {}
        start = perf_counter()
        dense_hits = self._dense.search(query, filters=filters, top_k=self.top_k)
        timings["dense"] = perf_counter() - start
        start = perf_counter()
        sparse_result = keyword_lookup(self._sparse, query, filters=filters, top_k=self.top_k)
        timings["sparse"] = perf_counter() - start
        self.last_timings = timings
        self.last_hidden_doc_nums = sparse_result.hidden_doc_nums
        return rrf([dense_hits, sparse_result.hits], k=self.rrf_k)

    def search(
        self,
        query: str,
        *,
        filters: RetrievalFilters | None = None,
        use_rerank: bool = True,
        keep: int | None = None,
    ) -> list[Hit]:
        """Hybrid + rerank. Không có reranker hoặc `use_rerank=False` thì trả `keep` chunk đầu sau
        RRF, để đo riêng tác dụng của rerank."""
        merged = self.candidates(query, filters=filters)
        result_size = self.keep if keep is None else keep
        if self._reranker is None or not use_rerank:
            return merged[:result_size]
        start = perf_counter()
        hits = rerank(query, merged, self._reranker, keep=result_size)
        self.last_timings["rerank"] = perf_counter() - start
        return hits

    def keyword_only(
        self,
        query: str,
        *,
        filters: RetrievalFilters | None = None,
        top_k: int | None = None,
    ) -> list[Hit]:
        """Sparse search có nhận biết số hiệu/số Điều và ghi số hiệu bị lọc vì hiệu lực."""
        result = keyword_lookup(
            self._sparse,
            query,
            filters=filters,
            top_k=self.top_k if top_k is None else top_k,
        )
        self.last_hidden_doc_nums = result.hidden_doc_nums
        return result.hits

    def semantic_only(self, query: str, *, filters: RetrievalFilters | None = None) -> list[Hit]:
        """Cấu hình so sánh số 2 trong đề cương: chỉ dense, không sparse, không rerank."""
        return self._dense.search(query, filters=filters or RetrievalFilters(), top_k=self.keep)

    @classmethod
    def from_settings(cls, settings: Settings, client: QdrantClient | None = None) -> Retriever:
        """Dựng với mô hình thật. Cần nhóm phụ thuộc `models` và Qdrant (Docker hoặc `:memory:`)."""
        from lawrag.retrieval.embedder import BGEM3Embedder
        from lawrag.retrieval.rerank import make_reranker
        from lawrag.storage.qdrant import make_client

        client = client or make_client(settings.qdrant_url)
        embedder = BGEM3Embedder(
            settings.embedding_model,
            settings.embedding_device,
            max_length=settings.embedding_max_length,
        )
        return cls(
            SemanticSearch(client, settings.qdrant_collection, embedder),
            SparseSearch(client, settings.qdrant_collection, embedder),
            make_reranker(
                settings.reranker_backend,
                model_name=settings.reranker_model,
                device=settings.embedding_device,
                url=settings.reranker_url,
            ),
            top_k=settings.retrieval_top_k,
            rrf_k=settings.rrf_k,
            keep=settings.rerank_keep,
        )
