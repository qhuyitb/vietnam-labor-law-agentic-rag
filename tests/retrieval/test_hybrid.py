from __future__ import annotations

from tests.retrieval.fakes import make_chunk

from lawrag.retrieval.hit import Hit
from lawrag.retrieval.hybrid import dedupe, rrf


def hit(cid: str, score: float, source="dense") -> Hit:
    return Hit(chunk=make_chunk("1", cid, "x"), score=score, source=source)


def test_rrf_rewards_chunks_present_in_both_lists():
    dense = [hit("a", 0.9), hit("b", 0.8), hit("c", 0.7)]
    sparse = [hit("c", 12.0, "sparse"), hit("d", 11.0, "sparse")]

    merged = rrf([dense, sparse], k=60)

    ids = [h.chunk_id for h in merged]
    assert ids[0] == "1:c"  # hạng 3 dense + hạng 1 sparse > hạng 1 dense đơn lẻ
    assert set(ids) == {"1:a", "1:b", "1:c", "1:d"}
    assert [h.rank for h in merged] == [1, 2, 3, 4]
    assert all(h.source == "hybrid" for h in merged)


def test_rrf_scores_follow_the_formula():
    merged = rrf([[hit("a", 1.0)], [hit("a", 1.0, "sparse")]], k=60)
    assert abs(merged[0].score - 2 / 61) < 1e-12


def test_rrf_is_deterministic_on_ties():
    a = rrf([[hit("x", 1.0)], [hit("y", 1.0, "sparse")]])
    b = rrf([[hit("x", 1.0)], [hit("y", 1.0, "sparse")]])
    assert [h.chunk_id for h in a] == [h.chunk_id for h in b] == ["1:x", "1:y"]


def test_rrf_with_empty_input():
    assert rrf([]) == []
    assert rrf([[], []]) == []


def test_dedupe_keeps_first_occurrence_and_reranks():
    out = dedupe([hit("a", 1.0), hit("b", 0.5), hit("a", 0.1)])
    assert [h.chunk_id for h in out] == ["1:a", "1:b"]
    assert [h.rank for h in out] == [1, 2]
