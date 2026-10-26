"""Luồng đầy đủ dense + sparse -> RRF -> rerank trên Qdrant in-memory với mô hình giả."""

from __future__ import annotations

import pytest
from qdrant_client import QdrantClient
from tests.retrieval.fakes import FakeEmbedder, FakeReranker, corpus, seed

from lawrag.retrieval.filters import RetrievalFilters
from lawrag.retrieval.keyword import SparseSearch
from lawrag.retrieval.retriever import Retriever
from lawrag.retrieval.semantic import SemanticSearch

COLLECTION = "test"


@pytest.fixture
def parts():
    client = QdrantClient(":memory:")
    seed(client, COLLECTION, corpus(), FakeEmbedder())
    embedder = FakeEmbedder()
    return (
        SemanticSearch(client, COLLECTION, embedder),
        SparseSearch(client, COLLECTION, embedder),
        FakeReranker(),
    )


def test_end_to_end_returns_reranked_live_chunks(parts):
    dense, sparse, reranker = parts
    retriever = Retriever(dense, sparse, reranker, top_k=5, keep=3)

    hits = retriever.search("trợ cấp thôi việc tính theo tiền lương")

    assert hits[0].chunk_id == "139264:46"
    assert all(h.source == "rerank" and h.rerank_score is not None for h in hits)
    assert len(hits) <= 3
    assert reranker.calls and reranker.calls[0][1] <= 6  # rerank chạy trên ứng viên sau RRF
    assert "139264:60" not in {h.chunk_id for h in hits}


def test_without_reranker_returns_rrf_order(parts):
    dense, sparse, _ = parts
    retriever = Retriever(dense, sparse, None, top_k=5, keep=2)
    hits = retriever.search("trợ cấp thôi việc")
    assert len(hits) == 2 and all(h.source == "hybrid" for h in hits)


def test_filters_reach_both_branches(parts):
    dense, sparse, reranker = parts
    retriever = Retriever(dense, sparse, reranker, top_k=10, keep=10)
    hits = retriever.search("tiền lương", filters=RetrievalFilters(doc_types=["Nghị định"]))
    assert {h.chunk.metadata.doc_type for h in hits} == {"Nghị định"}


def test_semantic_only_is_the_ablation_config(parts):
    dense, sparse, reranker = parts
    retriever = Retriever(dense, sparse, reranker, keep=2)
    hits = retriever.semantic_only("làm thêm giờ")
    assert len(hits) == 2 and all(h.source == "dense" for h in hits)


def test_document_number_query_narrows_the_sparse_branch(parts):
    """Kiểm riêng RRF, không rerank: nhánh sparse chỉ còn văn bản được nhắc, nhánh dense vẫn có
    kết quả khác, RRF phải đưa chunk có mặt ở cả hai nhánh lên đầu."""
    dense, sparse, _ = parts
    retriever = Retriever(dense, sparse, None, top_k=10, keep=10)
    hits = retriever.search("tiền lương theo 145/2020/NĐ-CP")
    assert hits[0].chunk.metadata.doc_num == "145/2020/NĐ-CP"
    assert len(hits) > 1  # nhánh dense vẫn đóng góp các văn bản khác


def test_last_timings_record_each_stage(parts):
    dense, sparse, reranker = parts
    retriever = Retriever(dense, sparse, reranker, top_k=5, keep=3)
    retriever.search("trợ cấp thôi việc")
    assert set(retriever.last_timings) == {"dense", "sparse", "rerank"}
    assert all(t >= 0 for t in retriever.last_timings.values())


def test_use_rerank_false_skips_the_reranker(parts):
    dense, sparse, reranker = parts
    retriever = Retriever(dense, sparse, reranker, top_k=5, keep=2)
    hits = retriever.search("trợ cấp thôi việc", use_rerank=False)
    assert all(h.source == "hybrid" for h in hits)
    assert not reranker.calls and "rerank" not in retriever.last_timings


def test_candidates_are_the_full_rrf_list_that_rerank_receives(parts):
    dense, sparse, reranker = parts
    retriever = Retriever(dense, sparse, reranker, top_k=5, keep=2)
    candidates = retriever.candidates("trợ cấp thôi việc")
    assert len(candidates.hits) > retriever.keep
    assert set(retriever.last_timings) == {"dense", "sparse"}
    retriever.search("trợ cấp thôi việc")
    assert reranker.calls[-1][1] == len(candidates.hits)


def test_candidates_expand_abbreviations_at_retrieval_layer(parts):
    dense, sparse, _ = parts
    retriever = Retriever(dense, sparse, None, top_k=5, keep=3)
    result = retriever.candidates("\u0111\u00f3ng BHXH")
    assert "b\u1ea3o hi\u1ec3m x\u00e3 h\u1ed9i" in result.expanded_query


def test_candidates_return_hidden_document_numbers_without_shared_state(parts):
    dense, sparse, _ = parts
    retriever = Retriever(dense, sparse, None, top_k=5, keep=3)
    result = retriever.candidates(
        "ti\u1ec1n l\u01b0\u01a1ng đ\u00f3ng b\u1ea3o hi\u1ec3m theo 58/2014/QH13"
    )
    assert result.hidden_doc_nums == ["58/2014/QH13"]
    assert all(h.chunk.metadata.doc_num != "58/2014/QH13" for h in result.hits)
    assert not hasattr(retriever, "last_hidden_doc_nums")
    assert retriever.candidates("tr\u1ee3 c\u1ea5p th\u00f4i vi\u1ec7c").hidden_doc_nums == []


def test_abbreviation_expansion_can_be_turned_off_for_measurement(parts):
    dense, sparse, reranker = parts
    query = "đóng BHXH bao lâu thì được hưởng lương hưu"

    on = Retriever(dense, sparse, reranker, top_k=5, keep=3).candidates(query)
    off = Retriever(dense, sparse, reranker, top_k=5, keep=3, expand_abbreviations=False)

    assert on.expanded_query.startswith(query) and "bảo hiểm xã hội" in on.expanded_query
    assert off.candidates(query).expanded_query == query
