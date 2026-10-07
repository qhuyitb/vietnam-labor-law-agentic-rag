from __future__ import annotations

import pytest
from qdrant_client import QdrantClient
from tests.retrieval.fakes import FakeEmbedder, corpus, seed

from lawrag.retrieval.filters import RetrievalFilters
from lawrag.retrieval.keyword import SparseSearch, keyword_lookup, keyword_search, parse_references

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
        # ký hiệu có chữ thường, nhiều đoạn nối bằng "/" (trước đây bị cắt còn "34/2012/QĐ")
        ("Quyết định 34/2012/QĐ-TTg.", ["34/2012/QĐ-TTg"], [], []),
        (
            "Thông tư liên tịch 34/2005/TTLT/BLĐTBXH-BTC-BKHĐT",
            ["34/2005/TTLT/BLĐTBXH-BTC-BKHĐT"],
            [],
            [],
        ),
        (
            "30/2012/TTLT-BLĐTBXH-BNV-BNN&PTNT-BCT-BTTTT",
            ["30/2012/TTLT-BLĐTBXH-BNV-BNN&PTNT-BCT-BTTTT"],
            [],
            [],
        ),
        ("06/2002/TTLT/BLÐTBXH-BTC", ["06/2002/TTLT/BLÐTBXH-BTC"], [], []),  # Ð U+00D0 của nguồn
        ("ngày 12/2020/abc", [], [], []),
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


def test_tool_doc_nums_win_over_numbers_read_from_the_query(sparse):
    hits = keyword_search(
        sparse,
        "tiền lương 145/2020/NĐ-CP",
        filters=RetrievalFilters(doc_nums=["139264/2019/QH14"]),
        top_k=10,
    )
    assert {h.chunk.metadata.doc_num for h in hits} == {"139264/2019/QH14"}


def test_unknown_document_number_falls_back_to_plain_sparse(sparse):
    """Số hiệu không có trong kho thì lọc cứng ra rỗng; phải tìm lại như khi không đọc số hiệu."""
    plain = keyword_search(sparse, "tiền lương", top_k=10)
    hits = keyword_search(sparse, "tiền lương 999/2099/NĐ-CP", top_k=10)
    assert hits and {h.chunk_id for h in hits} == {h.chunk_id for h in plain}


def test_named_document_hidden_by_validity_is_reported_not_silently_replaced(sparse):
    """Văn bản hỏi đích danh đã hết hiệu lực: kết quả chính vẫn lọc, nhưng phải báo nó bị ẩn."""
    result = keyword_lookup(sparse, "tiền lương đóng bảo hiểm theo 58/2014/QH13", top_k=10)
    assert result.hidden_doc_nums == ["58/2014/QH13"]
    assert result.hits and all(h.chunk.metadata.doc_num != "58/2014/QH13" for h in result.hits)


def test_unknown_document_number_is_not_reported_as_hidden(sparse):
    result = keyword_lookup(sparse, "tiền lương 999/2099/NĐ-CP", top_k=10)
    assert result.hidden_doc_nums == []


def test_live_named_document_is_not_reported_as_hidden(sparse):
    result = keyword_lookup(sparse, "tiền lương theo 145/2020/NĐ-CP", top_k=10)
    assert result.hidden_doc_nums == []


def test_no_probe_when_the_caller_already_asks_for_every_validity(sparse):
    result = keyword_lookup(
        sparse,
        "tiền lương đóng bảo hiểm theo 58/2014/QH13",
        filters=RetrievalFilters(validity="all"),
        top_k=10,
    )
    assert result.hidden_doc_nums == []
    assert any(h.chunk.metadata.doc_num == "58/2014/QH13" for h in result.hits)
