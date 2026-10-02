"""Lệnh `make search`: định dạng kết quả và ba chế độ, chạy trên Qdrant in-memory với mô hình giả."""

from __future__ import annotations

import pytest
from qdrant_client import QdrantClient
from tests.retrieval.fakes import FakeEmbedder, FakeReranker, corpus, seed

from lawrag.retrieval.filters import RetrievalFilters
from lawrag.retrieval.keyword import SparseSearch
from lawrag.retrieval.retriever import Retriever
from lawrag.retrieval.search import citation, run_query
from lawrag.retrieval.semantic import SemanticSearch


@pytest.fixture
def retriever():
    client = QdrantClient(":memory:")
    seed(client, "test", corpus(), FakeEmbedder())
    embedder = FakeEmbedder()
    return Retriever(
        SemanticSearch(client, "test", embedder),
        SparseSearch(client, "test", embedder),
        FakeReranker(),
        top_k=5,
        keep=3,
    )


def test_hybrid_output_lists_citations_and_stage_timings(retriever):
    out = run_query(retriever, "trợ cấp thôi việc", "hybrid", RetrievalFilters())
    assert "rerank" in out and "dense" in out and "sparse" in out
    assert " 1. [rerank " in out
    assert "Điều 46" in out


@pytest.mark.parametrize(("mode", "source"), [("no-rerank", "hybrid"), ("semantic", "dense")])
def test_other_modes_do_not_rerank(retriever, mode, source):
    out = run_query(retriever, "trợ cấp thôi việc", mode, RetrievalFilters())
    assert f"[{source} " in out and "[rerank " not in out


def test_citation_names_document_and_article(retriever):
    hit = retriever.search("trợ cấp thôi việc")[0]
    meta = hit.chunk.metadata
    assert citation(hit).startswith(meta.doc_num or meta.doc_title)
    assert f"Điều {meta.article_number}" in citation(hit)
