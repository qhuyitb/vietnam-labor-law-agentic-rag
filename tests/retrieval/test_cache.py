"""Cache ứng viên truy xuất và embedding câu hỏi (retrieval/cache.py, deviation #22)."""

from __future__ import annotations

from datetime import date

import pytest
from qdrant_client import QdrantClient
from tests.agent.fakes import settings
from tests.retrieval.fakes import FakeEmbedder, FakeReranker, corpus, seed

from lawrag.retrieval.cache import (
    CachedEmbedder,
    InMemoryCache,
    RedisCache,
    cache_namespace,
    make_cache,
)
from lawrag.retrieval.filters import RetrievalFilters
from lawrag.retrieval.keyword import SparseSearch
from lawrag.retrieval.retriever import Retriever
from lawrag.retrieval.semantic import SemanticSearch

COLLECTION = "test"


class CountingEmbedder(FakeEmbedder):
    def __init__(self) -> None:
        self.queries: list[str] = []

    def embed_query(self, text: str):
        self.queries.append(text)
        return super().embed_query(text)


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _retriever(cache, embedder=None) -> tuple[Retriever, CountingEmbedder]:
    client = QdrantClient(":memory:")
    seed(client, COLLECTION, corpus(), FakeEmbedder())
    embedder = embedder or CountingEmbedder()
    retriever = Retriever(
        SemanticSearch(client, COLLECTION, embedder),
        SparseSearch(client, COLLECTION, embedder),
        FakeReranker(),
        top_k=5,
        keep=3,
        cache=cache,
        cache_namespace="ns",
    )
    return retriever, embedder


def test_cau_hoi_lap_lai_doc_ung_vien_tu_cache_ket_qua_giong_het() -> None:
    retriever, embedder = _retriever(InMemoryCache())
    first = retriever.search("trợ cấp thôi việc tính theo tiền lương")
    calls = len(embedder.queries)
    second = retriever.search("trợ cấp  thôi việc tính theo tiền lương ")  # khác khoảng trắng
    assert len(embedder.queries) == calls  # không embedding, không gọi Qdrant lại
    assert retriever.last_timings.keys() >= {"cache"}
    assert [(h.chunk_id, h.score, h.rerank_score) for h in second] == [
        (h.chunk_id, h.score, h.rerank_score) for h in first
    ]
    assert second[0].chunk == first[0].chunk


def test_bo_loc_hoac_as_of_khac_thi_khong_dung_chung_khoa() -> None:
    retriever, embedder = _retriever(InMemoryCache())
    retriever.search("tiền lương")
    calls = len(embedder.queries)
    retriever.search("tiền lương", filters=RetrievalFilters(doc_types=["Nghị định"]))
    assert len(embedder.queries) > calls
    calls = len(embedder.queries)
    retriever.search("tiền lương", filters=RetrievalFilters(as_of=date(2020, 1, 1)))
    assert len(embedder.queries) > calls


def test_khong_co_cache_thi_luon_tim_lai() -> None:
    retriever, embedder = _retriever(None)
    retriever.search("tiền lương")
    calls = len(embedder.queries)
    retriever.search("tiền lương")
    assert len(embedder.queries) == 2 * calls


def test_in_memory_cache_het_han_va_gioi_han_so_muc() -> None:
    clock = Clock()
    cache = InMemoryCache(max_items=2, clock=clock)
    cache.set("a", b"1", ttl_s=10)
    assert cache.get("a") == b"1"
    clock.now = 10
    assert cache.get("a") is None
    cache.set("a", b"1", ttl_s=100)
    cache.set("b", b"2", ttl_s=100)
    cache.set("c", b"3", ttl_s=100)
    assert cache.get("a") is None and cache.get("c") == b"3"


def test_cached_embedder_chi_embedding_cau_hoi_mot_lan() -> None:
    inner = CountingEmbedder()
    embedder = CachedEmbedder(inner, InMemoryCache(), namespace="ns", ttl_s=60)
    first = embedder.embed_query("làm thêm giờ")
    second = embedder.embed_query("làm thêm giờ")
    assert inner.queries == ["làm thêm giờ"] and first == second


class BrokenRedis:
    def get(self, key):
        raise ConnectionError("down")

    def set(self, key, value, ex):
        raise ConnectionError("down")


def test_redis_loi_thi_bo_qua_cache_khong_lam_hong_cau_hoi() -> None:
    retriever, _ = _retriever(RedisCache("redis://x", client=BrokenRedis()))
    assert retriever.search("trợ cấp thôi việc")


class DictRedis:
    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}
        self.ttl: dict[str, int] = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value, ex):
        self.data[key], self.ttl[key] = value, ex


def test_redis_cache_ghi_co_tien_to_va_ttl() -> None:
    client = DictRedis()
    cache = RedisCache("redis://x", client=client)
    cache.set("k", b"v", ttl_s=30)
    assert client.data == {"lawrag:cache:k": b"v"} and client.ttl["lawrag:cache:k"] == 30
    assert cache.get("k") == b"v"


@pytest.mark.parametrize(
    ("overrides", "kind"),
    [
        ({"cache_enabled": False}, type(None)),
        ({"cache_enabled": True, "redis_url": ""}, InMemoryCache),
        ({"cache_enabled": True, "redis_url": "redis://localhost:6379/0"}, RedisCache),
    ],
)
def test_make_cache_theo_cau_hinh(overrides, kind) -> None:
    assert isinstance(make_cache(settings(**overrides)), kind)


def test_namespace_doi_khi_snapshot_hoac_collection_doi() -> None:
    base = cache_namespace(settings())
    assert cache_namespace(settings(snapshot_date="2099-01-01")) != base
    assert cache_namespace(settings(qdrant_collection="khac")) != base


def test_mac_dinh_tat_cache() -> None:
    assert settings().cache_enabled is False
