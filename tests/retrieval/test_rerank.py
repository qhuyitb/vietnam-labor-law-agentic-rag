from __future__ import annotations

from tests.retrieval.fakes import FakeReranker, make_chunk

from lawrag.retrieval.hit import Hit
from lawrag.retrieval.rerank import rerank


def hits() -> list[Hit]:
    return [
        Hit(chunk=make_chunk("1", "1", "hợp đồng lao động"), score=0.9, source="hybrid", rank=1),
        Hit(
            chunk=make_chunk("1", "2", "trợ cấp thôi việc tiền lương"),
            score=0.8,
            source="hybrid",
            rank=2,
        ),
        Hit(chunk=make_chunk("1", "3", "nghỉ hằng năm"), score=0.7, source="hybrid", rank=3),
    ]


def test_rerank_reorders_by_model_score_and_keeps_it():
    reranker = FakeReranker()
    out = rerank("trợ cấp thôi việc", hits(), reranker, keep=2)

    assert [h.chunk_id for h in out] == ["1:2", "1:1"]
    assert out[0].rerank_score == 4.0 and out[0].score == 4.0  # 4 từ của câu hỏi đều có mặt
    assert out[0].source == "rerank" and [h.rank for h in out] == [1, 2]
    assert len(out) == 2


def test_rerank_sees_context_string_not_bare_text():
    class Spy:
        def __init__(self):
            self.texts = []

        def score(self, query, texts):
            self.texts = texts
            return [0.0] * len(texts)

    spy = Spy()
    rerank("x", hits()[:1], spy)
    assert spy.texts[0].startswith("Bộ luật Lao động > Điều 1")


def test_rerank_with_no_hits_does_not_call_the_model():
    reranker = FakeReranker()
    assert rerank("x", [], reranker) == []
    assert reranker.calls == []
