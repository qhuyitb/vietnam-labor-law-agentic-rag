"""Tinh chỉnh trên dev: cache điểm rerank, nhớ embedding câu hỏi, chọn cấu hình chỉ theo dev."""

from __future__ import annotations

from datetime import date

import pytest
from qdrant_client import QdrantClient
from tests.retrieval.fakes import FakeEmbedder, FakeReranker, corpus, seed

from lawrag.eval.retrieval_eval import QuestionResult
from lawrag.eval.retrieval_tune import (
    CachedEmbedder,
    Config,
    MissingScoreError,
    ScoreCache,
    grid,
    pick_best,
    run_config,
)
from lawrag.eval.testset import CorpusIndex, Question, parse_refs
from lawrag.retrieval.keyword import SparseSearch
from lawrag.retrieval.retriever import Retriever
from lawrag.retrieval.semantic import SemanticSearch


class CountingEmbedder(FakeEmbedder):
    def __init__(self) -> None:
        self.queries = 0

    def embed_query(self, text: str):
        self.queries += 1
        return super().embed_query(text)


def test_score_cache_scores_each_pair_once_and_persists(tmp_path):
    path = tmp_path / "scores.json"
    inner = FakeReranker()
    cache = ScoreCache(path, "m", inner)
    first = cache.score("tiền lương", ["tiền lương làm thêm", "đất đai"])
    again = cache.score("tiền lương", ["đất đai", "tiền lương làm thêm"])

    assert again == [first[1], first[0]]
    assert inner.calls == [("tiền lương", 2)]  # lần hai lấy hết từ cache
    assert (cache.hits, cache.misses) == (2, 2)

    cache.save()
    offline = ScoreCache(path, "m", None)
    assert offline.score("tiền lương", ["đất đai"]) == [first[1]]
    with pytest.raises(MissingScoreError):
        offline.score("tiền lương", ["chưa chấm"])
    with pytest.raises(MissingScoreError):  # khác mô hình là khác khóa
        ScoreCache(path, "mô hình khác", None).score("tiền lương", ["đất đai"])


def test_cached_embedder_embeds_each_query_once():
    inner = CountingEmbedder()
    embedder = CachedEmbedder(inner)
    assert embedder.embed_query("a b") == embedder.embed_query("a b")
    embedder.embed_query("c")
    assert inner.queries == 2


def result(split: str, rank: int | None, mode: str = "x") -> QuestionResult:
    return QuestionResult(
        id="q1-01", group=1, split=split, mode=mode, labels=["a"], gold_ranks=[rank]
    )


def test_pick_best_looks_only_at_dev():
    good_on_test = Config(10, 60, True)
    good_on_dev = Config(20, 60, False)
    by_config = {
        good_on_test: [result("dev", 6), result("test", 1), result("test", 1)],
        good_on_dev: [result("dev", 2), result("test", None), result("test", None)],
    }
    assert pick_best(by_config) == good_on_dev


def test_pick_best_breaks_recall_ties_with_mrr():
    by_config = {
        Config(10, 60, False): [result("dev", 3)],
        Config(20, 60, False): [result("dev", 1)],
    }
    assert pick_best(by_config) == Config(20, 60, False)


def test_grid_covers_every_combination_with_and_without_rerank():
    configs = grid([10, 20], [30, 60])
    assert len(configs) == 8 and len(set(configs)) == 8
    assert {c.rerank for c in configs} == {True, False}
    assert Config(20, 60, True).name == "top20-rrf60-rerank"


def test_run_config_applies_the_parameters_and_reuses_scores(tmp_path):
    client = QdrantClient(":memory:")
    chunks = corpus()
    seed(client, "t", chunks, FakeEmbedder())
    embedder = CachedEmbedder(CountingEmbedder())
    inner = FakeReranker()
    cache = ScoreCache(tmp_path / "s.json", "m", inner)
    retriever = Retriever(
        SemanticSearch(client, "t", embedder), SparseSearch(client, "t", embedder), cache, keep=3
    )
    q = Question(
        id="q1-01",
        group=1,
        question="trợ cấp thôi việc tính theo tiền lương",
        gold=parse_refs("139264/2019/QH14 Điều 46"),
        split="dev",
        snapshot_date=date(2026, 10, 1),
        drafted_by="test",
    )
    index = CorpusIndex.from_chunks(chunks)
    refs = {q.id: [(g, index.resolve(g)[0]) for g in q.gold]}

    first = run_config(retriever, Config(5, 60, True), [q], refs)
    second = run_config(retriever, Config(5, 10, True), [q], refs)
    plain = run_config(retriever, Config(2, 60, False), [q], refs)

    assert (retriever.top_k, retriever.rrf_k) == (2, 60)
    assert first[0].mode == "top5-rrf60-rerank" and first[0].gold_ranks == [1]
    assert second[0].gold_ranks == [1]
    assert len(inner.calls) == 1  # cùng ứng viên: cấu hình thứ hai chỉ đọc cache
    assert plain[0].mode == "top2-rrf60-norerank" and len(plain[0].retrieved) <= 3
    assert embedder._inner.queries == 1
