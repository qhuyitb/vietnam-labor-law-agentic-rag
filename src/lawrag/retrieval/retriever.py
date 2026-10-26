"""Facade truy xuất dense+sparse, RRF và rerank. Tool `search_legal` lấy ứng viên hybrid; graph rerank chúng một lần. `search()` cung cấp luồng truy xuất đầy đủ cho eval và các caller khác.

Bộ lọc metadata được áp ngay trong hai nhánh tìm (Qdrant lọc trước khi tính top-k). Viết tắt lao động được mở rộng tại đây để tool và retrieval eval dùng chung một hành vi.

Mô hình, collection và client được tiêm vào để test chạy trên Qdrant in-memory với mô hình giả.
"""

from __future__ import annotations

from time import perf_counter

from qdrant_client import QdrantClient

from lawrag.config import Settings
from lawrag.retrieval.abbreviations import expand_query
from lawrag.retrieval.filters import RetrievalFilters
from lawrag.retrieval.hit import Hit
from lawrag.retrieval.hybrid import rrf
from lawrag.retrieval.keyword import HybridResult, KeywordResult, SparseSearch, keyword_lookup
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
        expand_abbreviations: bool = True,
    ):
        self._dense = dense
        self._sparse = sparse
        self._reranker = reranker
        self.top_k = top_k
        self.rrf_k = rrf_k
        self.keep = keep
        # Tắt chỉ để đo tác dụng của bước mở rộng viết tắt (deviation #37); chạy thật luôn bật.
        self.expand_abbreviations = expand_abbreviations
        # Thời gian (giây) từng chặng của lần `search` gần nhất: dense, sparse, rerank. Mỗi nhánh
        # dense/sparse tính cả thời gian embedding câu hỏi của nó.
        self.last_timings: dict[str, float] = {}

    @property
    def reranker(self) -> Reranker | None:
        """Reranker đã nạp, để node rerank của graph dùng chung, không nạp mô hình lần hai."""
        return self._reranker

    def _expand(self, query: str) -> str:
        return expand_query(query) if self.expand_abbreviations else query

    def candidates(self, query: str, *, filters: RetrievalFilters | None = None) -> HybridResult:
        """Ứng viên sau RRF kèm số hiệu bị lọc hiệu lực phát hiện trong nhánh sparse."""
        filters = filters or RetrievalFilters()
        expanded = self._expand(query)
        timings: dict[str, float] = {}
        start = perf_counter()
        dense_hits = self._dense.search(expanded, filters=filters, top_k=self.top_k)
        timings["dense"] = perf_counter() - start
        start = perf_counter()
        sparse_result = keyword_lookup(self._sparse, expanded, filters=filters, top_k=self.top_k)
        timings["sparse"] = perf_counter() - start
        self.last_timings = timings
        return HybridResult(
            hits=rrf([dense_hits, sparse_result.hits], k=self.rrf_k),
            expanded_query=expanded,
            hidden_doc_nums=sparse_result.hidden_doc_nums,
        )

    def hybrid_candidates(
        self,
        query: str,
        *,
        filters: RetrievalFilters | None = None,
        top_k: int | None = None,
    ) -> HybridResult:
        """Cắt ứng viên hybrid theo số lượng yêu cầu; để node rerank xử lý sau đó."""
        result = self.candidates(query, filters=filters)
        return HybridResult(
            hits=result.hits[: self.keep if top_k is None else top_k],
            expanded_query=result.expanded_query,
            hidden_doc_nums=result.hidden_doc_nums,
        )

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
        candidate_result = self.candidates(query, filters=filters)
        merged = candidate_result.hits
        result_size = self.keep if keep is None else keep
        if self._reranker is None or not use_rerank:
            return merged[:result_size]
        start = perf_counter()
        hits = rerank(candidate_result.expanded_query, merged, self._reranker, keep=result_size)
        self.last_timings["rerank"] = perf_counter() - start
        return hits

    def keyword_only(
        self,
        query: str,
        *,
        filters: RetrievalFilters | None = None,
        top_k: int | None = None,
    ) -> KeywordResult:
        """Sparse search có nhận biết số hiệu/số Điều và ghi số hiệu bị lọc vì hiệu lực."""
        result = keyword_lookup(
            self._sparse,
            self._expand(query),
            filters=filters,
            top_k=self.top_k if top_k is None else top_k,
        )
        return result

    def semantic_only(self, query: str, *, filters: RetrievalFilters | None = None) -> list[Hit]:
        """Cấu hình so sánh số 2 trong đề cương: chỉ dense, không sparse, không rerank."""
        return self._dense.search(
            self._expand(query), filters=filters or RetrievalFilters(), top_k=self.keep
        )

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
        client: QdrantClient | None = None,
        *,
        expand_abbreviations: bool = True,
    ) -> Retriever:
        """Dựng với mô hình thật. Cần nhóm phụ thuộc `models` và Qdrant (Docker hoặc `:memory:`).

        `expand_abbreviations=False` chỉ để đo tác dụng của bước mở rộng viết tắt (deviation #37)."""
        from lawrag.retrieval.embedder import BGEM3Embedder
        from lawrag.retrieval.rerank import make_reranker
        from lawrag.storage.qdrant import make_client

        client = client or make_client(settings.qdrant_url, settings.qdrant_timeout_s)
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
            expand_abbreviations=expand_abbreviations,
        )
