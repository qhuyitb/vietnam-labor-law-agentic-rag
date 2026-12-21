"""Độ đo truy xuất: tính theo nhãn; một chunk chỉ dùng chung cho nhiều nhãn khi nó chứa thật các nhãn đó."""

from __future__ import annotations

import math

import pytest
from tests.retrieval.fakes import make_chunk

from lawrag.eval.retrieval_eval import QuestionResult, aggregate, gold_ranks
from lawrag.eval.testset import parse_refs
from lawrag.retrieval.hit import Hit


def hit(doc_num: str, doc_id: str, article: str, clause: str | None = None, text: str = "x") -> Hit:
    return Hit(
        chunk=make_chunk(doc_id, article, text, clause=clause, doc_num=doc_num),
        score=1.0,
        source="hybrid",
    )


def test_each_label_takes_the_first_matching_chunk_once():
    refs = [(r, "1") for r in parse_refs("45/2019/QH14 Điều 98; 45/2019/QH14 Điều 98 Khoản 3")]
    hits = [
        hit("45/2019/QH14", "1", "46"),
        hit("45/2019/QH14", "1", "98", "3"),
        hit("45/2019/QH14", "1", "98", "1"),
    ]
    # nhãn Khoản 3 xếp trước nên lấy chunk hạng 2; nhãn cả Điều lấy chunk Điều 98 còn lại (hạng 3)
    assert gold_ranks(hits, refs) == [3, 2]


def test_one_short_article_chunk_satisfies_two_clause_labels():
    """Điều 98 không tách xuống Khoản: một chunk chứa cả Khoản 1 và Khoản 2."""
    refs = [
        (r, "1") for r in parse_refs("45/2019/QH14 Điều 98 Khoản 1; 45/2019/QH14 Điều 98 Khoản 2")
    ]
    hits = [hit("45/2019/QH14", "1", "98", text="1. Khoản một.\n2. Khoản hai.")]
    assert gold_ranks(hits, refs) == [1, 1]
    r = QuestionResult(
        id="q2-x", group=2, split="dev", mode="hybrid", labels=["a", "b"], gold_ranks=[1, 1]
    )
    assert r.recall_at(1) == 1.0 and r.mrr == 1.0 and r.ndcg_at(5) == 1.0


def test_article_label_shares_the_chunk_of_its_clause_when_nothing_else_matches():
    refs = [(r, "1") for r in parse_refs("45/2019/QH14 Điều 98; 45/2019/QH14 Điều 98 Khoản 3")]
    hits = [hit("45/2019/QH14", "1", "46"), hit("45/2019/QH14", "1", "98", "3")]
    assert gold_ranks(hits, refs) == [2, 2]


def test_metrics_on_a_two_label_question():
    r = QuestionResult(
        id="q2-01", group=2, split="dev", mode="hybrid", labels=["a", "b"], gold_ranks=[1, 4]
    )
    assert r.recall_at(1) == 0.5 and r.recall_at(3) == 0.5 and r.recall_at(5) == 1.0
    assert r.mrr == 1.0
    assert r.ndcg_at(5) == pytest.approx((1 + 1 / math.log2(5)) / (1 + 1 / math.log2(3)))


def test_a_question_with_no_hit_scores_zero_and_aggregate_averages():
    miss = QuestionResult(
        id="q3-01", group=3, split="test", mode="semantic", labels=["a"], gold_ranks=[None]
    )
    hit1 = QuestionResult(
        id="q1-01", group=1, split="test", mode="semantic", labels=["a"], gold_ranks=[1]
    )
    assert miss.mrr == 0.0 and miss.ndcg_at(5) == 0.0
    row = aggregate([miss, hit1])
    assert row["n"] == 2 and row["recall@1"] == 0.5 and row["mrr"] == 0.5


def _question(qid: str, group: int, *, variant_of: str | None = None):
    from datetime import date

    from lawrag.eval.testset import GoldRef, Question

    return Question(
        id=qid,
        group=group,
        question="Câu hỏi kiểm thử offline có đủ độ dài?",
        gold=[GoldRef(doc_num="45/2019/QH14", article="25")],
        split="dev",
        snapshot_date=date(2026, 10, 1),
        drafted_by="test",
        variant_of=variant_of,
    )


def test_variants_are_selected_only_by_only_variants():
    from lawrag.eval.retrieval_eval import select_questions

    original = _question("q1-16", 1)
    variant = _question("q1-16v", 1, variant_of="q1-16")
    other = _question("q1-17", 1)
    questions = [original, variant, other]

    assert variant.is_variant and not original.is_variant and not other.is_variant
    default = select_questions(
        [q for q in questions if not q.is_variant], split="dev", only_variants=False
    )
    assert [q.id for q in default] == ["q1-16", "q1-17"]
    only = select_questions(questions, split="dev", only_variants=True)
    assert [q.id for q in only] == ["q1-16v"]
    assert [
        q.id for q in select_questions(questions, split="dev", only_variants=False, limit=1)
    ] == ["q1-16"]


def test_split_ids_override_question_split_field():
    from lawrag.eval.retrieval_eval import duplicate_ids, missing_split_ids, select_questions

    a = _question("q1-1", 1)
    b = _question("q1-2", 1)
    c = _question("q1-3", 1)
    questions = [a, b, c]

    picked = select_questions(
        questions, split="test", only_variants=False, split_ids={"q1-1", "q1-3"}
    )
    assert [q.id for q in picked] == ["q1-1", "q1-3"]
    limited = select_questions(
        questions, split="test", only_variants=False, split_ids={"q1-2", "q1-3"}, limit=1
    )
    assert [q.id for q in limited] == ["q1-2"]
    assert missing_split_ids({"q1-1", "zz", "aa"}, questions) == ["aa", "zz"]
    assert duplicate_ids(questions + [a]) == ["q1-1"]
