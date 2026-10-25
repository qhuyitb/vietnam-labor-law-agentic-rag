"""So sánh reranker từ xa với reranker trong tiến trình bằng hai reranker giả."""

from __future__ import annotations

from lawrag.retrieval.rerank import TEIReranker, VLLMReranker
from lawrag.retrieval.rerank_check import compare, make_remote


class Fixed:
    def __init__(self, scores: list[float]):
        self._scores = scores

    def score(self, query: str, texts: list[str]) -> list[float]:
        return self._scores


def test_compare_reports_diff_order_and_unit_range():
    row = compare("q", ["a", "b", "c"], Fixed([0.9, 0.5, 0.1]), Fixed([0.91, 0.5, 0.1]), keep=2)

    assert row["same_order"] is True and row["in_unit_range"] is True
    assert abs(float(row["max_diff"]) - 0.01) < 1e-9


def test_compare_flags_a_remote_score_scale_outside_zero_one():
    # logit thô thay vì sigmoid: thứ tự có thể đúng nhưng thang điểm sai, ngưỡng grade_context hỏng theo
    row = compare("q", ["a", "b"], Fixed([0.9, 0.1]), Fixed([2.2, -1.5]), keep=2)

    assert row["same_order"] is True and row["in_unit_range"] is False


def test_compare_flags_a_different_order():
    row = compare("q", ["a", "b"], Fixed([0.9, 0.1]), Fixed([0.1, 0.9]), keep=1)

    assert row["same_order"] is False


def test_make_remote_picks_the_backend_class():
    assert isinstance(make_remote("vllm", "http://v", "m"), VLLMReranker)
    assert isinstance(make_remote("tei", "http://t", "m"), TEIReranker)
