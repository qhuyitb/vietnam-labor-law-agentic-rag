"""Test các tool tìm kiếm trên Qdrant in-memory, không tải model thật."""

from __future__ import annotations

import pytest
from qdrant_client import QdrantClient
from tests.retrieval.fakes import FakeEmbedder, FakeReranker, corpus, seed

from lawrag.retrieval.keyword import SparseSearch
from lawrag.retrieval.retriever import Retriever
from lawrag.retrieval.semantic import SemanticSearch
from lawrag.tools.base import ToolContext
from lawrag.tools.keyword_search import KeywordSearchInput, keyword_search
from lawrag.tools.search_legal import SearchLegalInput, search_legal


@pytest.fixture
def ctx() -> ToolContext:
    client = QdrantClient(":memory:")
    embedder = FakeEmbedder()
    seed(client, "tool-search", corpus(), embedder)
    retriever = Retriever(
        SemanticSearch(client, "tool-search", embedder),
        SparseSearch(client, "tool-search", embedder),
        FakeReranker(),
        top_k=10,
        keep=8,
    )
    return ToolContext(retriever=retriever)


def test_search_legal_returns_citable_passages_and_respects_top_k(ctx):
    result = search_legal(ctx, SearchLegalInput(query="tiền lương thử việc", top_k=1))
    assert len(result.passages) == 1
    assert result.passages[0].passage_id
    assert result.passages[0].citation
    assert result.passages[0].text


def test_search_legal_keeps_expired_named_document_out_and_reports_it(ctx):
    result = search_legal(
        ctx,
        SearchLegalInput(query="tiền lương theo 58/2014/QH13"),
    )
    assert result.hidden_doc_nums == ["58/2014/QH13"]
    assert "58/2014/QH13" in result.message
    assert all(p.doc_num != "58/2014/QH13" for p in result.passages)


def test_keyword_search_uses_sparse_hits_and_respects_top_k(ctx):
    result = keyword_search(
        ctx,
        KeywordSearchInput(query="tiền lương thử việc", top_k=1),
    )
    assert len(result.passages) == 1
    assert result.passages[0].citation
    assert result.passages[0].text


def test_keyword_search_reports_named_document_hidden_by_validity(ctx):
    result = keyword_search(
        ctx,
        KeywordSearchInput(query="tiền lương theo 58/2014/QH13"),
    )
    assert result.hidden_doc_nums == ["58/2014/QH13"]
    assert "get_document_status" in result.message
    assert all(p.doc_num != "58/2014/QH13" for p in result.passages)
