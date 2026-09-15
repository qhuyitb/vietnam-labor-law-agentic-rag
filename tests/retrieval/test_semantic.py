from __future__ import annotations

import pytest
from qdrant_client import QdrantClient
from tests.retrieval.fakes import FakeEmbedder, corpus, seed

from lawrag.retrieval.filters import RetrievalFilters
from lawrag.retrieval.semantic import SemanticSearch

COLLECTION = "test"


@pytest.fixture
def dense():
    client = QdrantClient(":memory:")
    seed(client, COLLECTION, corpus(), FakeEmbedder())
    return SemanticSearch(client, COLLECTION, FakeEmbedder())


def test_returns_ranked_hits_with_full_chunks(dense):
    hits = dense.search("làm thêm giờ trả lương", top_k=2)
    assert len(hits) == 2
    assert hits[0].chunk_id == "139264:98"
    assert hits[0].source == "dense" and hits[0].rank == 1 and hits[1].rank == 2
    assert hits[0].chunk.text.startswith("Người lao động làm thêm giờ")
    assert hits[0].chunk.citation == "Điều 98 Bộ luật Lao động 139264/2019/QH14"


def test_default_validity_filter_hides_repealed_and_expired(dense):
    ids = {h.chunk_id for h in dense.search("tiền lương", filters=RetrievalFilters(), top_k=10)}
    assert "139264:60" not in ids
    assert "46744:1" not in ids
    assert "152668:5" in ids


def test_validity_all_brings_them_back(dense):
    filters = RetrievalFilters(validity="all")
    ids = {h.chunk_id for h in dense.search("tiền lương", filters=filters, top_k=10)}
    assert {"139264:60", "46744:1"} <= ids


def test_no_filters_means_everything_is_searchable(dense):
    ids = {h.chunk_id for h in dense.search("tiền", top_k=10)}
    assert "999:1" in ids
