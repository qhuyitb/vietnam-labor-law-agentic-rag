from __future__ import annotations

import pytest
from qdrant_client import QdrantClient
from tests.retrieval.fakes import FakeEmbedder, corpus, seed

from lawrag.retrieval.filters import RetrievalFilters
from lawrag.retrieval.keyword import SparseSearch, keyword_search, parse_references

COLLECTION = "test"


@pytest.fixture
def sparse():
    client = QdrantClient(":memory:")
    seed(client, COLLECTION, corpus(), FakeEmbedder())
    return SparseSearch(client, COLLECTION, FakeEmbedder())


@pytest.mark.parametrize(
    "query, doc_nums, articles, clauses",
    [
        ("Nghị định 145/2020/NĐ-CP quy định gì", ["145/2020/NĐ-CP"], [], []),
        ("khoản 2 Điều 98 Bộ luật Lao động 45/2019/QH14", ["45/2019/QH14"], ["98"], ["2"]),
        ("Thông tư 10/2020/TT-BLĐTBXH và Điều 5, Điều 6", ["10/2020/TT-BLĐTBXH"], ["5", "6"], []),
        ("Nghị định 145/2020 nói gì", [], [], []),  # thiếu ký hiệu, không khớp cứng
        ("làm thêm giờ được trả bao nhiêu", [], [], []),
        ("điều 98 và Điều 98", [], ["98"], []),  # bỏ trùng, không phân biệt hoa thường
    ],
)
def test_parse_references(query, doc_nums, articles, clauses):
    refs = parse_references(query)
    assert refs.doc_nums == doc_nums
    assert refs.articles == articles
    assert refs.clauses == clauses


def test_sparse_search_finds_lexical_overlap(sparse):
    hits = sparse.search("trợ cấp thôi việc", top_k=3)
    assert hits[0].chunk_id == "139264:46"
    assert hits[0].source == "sparse" and hits[0].rank == 1


def test_document_number_in_query_becomes_a_hard_filter(sparse):
    hits = keyword_search(sparse, "tiền lương theo 145/2020/NĐ-CP", top_k=10)
    assert {h.chunk.metadata.doc_num for h in hits} == {"145/2020/NĐ-CP"}


def test_article_number_in_query_is_boosted_not_filtered(sparse):
    hits = keyword_search(sparse, "tiền lương Điều 46", top_k=10)
    assert hits[0].chunk.metadata.article_number == "46"
    assert len(hits) > 1  # các Điều khác về tiền lương vẫn còn, chỉ xếp sau


def test_default_filters_still_apply_in_keyword_search(sparse):
    hits = keyword_search(sparse, "tiền lương", top_k=10)
    ids = {h.chunk_id for h in hits}
    assert "139264:60" not in ids and "46744:1" not in ids and "999:1" not in ids


def test_caller_filters_are_kept_when_adding_doc_num(sparse):
    hits = keyword_search(
        sparse, "tiền lương 58/2014/QH13", filters=RetrievalFilters(validity="all"), top_k=10
    )
    assert [h.chunk_id for h in hits] == ["46744:1"]


def test_empty_sparse_query_returns_nothing(sparse):
    assert sparse.search("!!! ???", top_k=5) == []
