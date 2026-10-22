"""Test offline cho citation_eval trên JSONL giả và testset giả."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from lawrag.eval.citation_eval import (
    RunRow,
    evaluate,
    main,
    number_correct,
    numbers_in,
    read_run_rows,
)
from lawrag.eval.testset import GoldRef, NumericAnswer, Question, write_questions


def question(
    qid: str,
    group: int,
    *,
    gold: list[GoldRef] | None = None,
    numeric_answer: NumericAnswer | None = None,
    has_basis: bool = True,
    expected_route: str = "retrieve",
) -> Question:
    return Question(
        id=qid,
        group=group,
        question="Câu hỏi kiểm thử offline có đủ độ dài?",
        gold=gold or [],
        numeric_answer=numeric_answer,
        expected_route=expected_route,
        has_basis=has_basis,
        split="dev",
        snapshot_date=date(2026, 10, 1),
        drafted_by="test",
    )


def run_row(
    q: Question,
    *,
    outcome: str = "answered",
    citations: list[dict] | None = None,
    final_answer: str = "",
    citations_in_context: int = 0,
    latency_s: float = 1.0,
    error: str | None = None,
    predicted_has_basis: bool | None = None,
) -> RunRow:
    return RunRow(
        id=q.id,
        group=q.group,
        outcome=outcome if not error else None,
        final_answer=final_answer,
        citations=citations or [],
        context=[],
        citations_in_context=citations_in_context,
        gold=q.gold,
        numeric_answer=q.numeric_answer,
        has_basis=predicted_has_basis,
        latency_s=latency_s,
        error=error,
    )


def test_citation_precision_recall_matches_doc_article_and_clause_semantics() -> None:
    gold = [GoldRef(doc_num="45/2019/QH14", article="98", clause="1")]
    q = question("q1-01", 1, gold=gold)
    row = run_row(
        q,
        citations=[
            {
                "passage_id": "139264:98:1",
                "doc_num": "45/2019/qh14",
                "article_number": "98",
                "clause_number": "1",
            },
            {
                "passage_id": "999:98:1",
                "doc_num": "99/2019/QH14",
                "article_number": "98",
                "clause_number": "1",
            },
        ],
    )

    report = evaluate([row], [q])
    stats = report["groups"]["1"]
    assert stats["citation_precision"] == 0.5
    assert stats["citation_recall"] == 1.0
    assert stats["citation_counts"] == {
        "correct": 1,
        "total": 2,
        "gold_found": 1,
        "gold_total": 1,
    }


def test_article_level_passage_can_cover_clause_gold_like_dev() -> None:
    q = question("q1-02", 1, gold=[GoldRef(doc_num="45/2019/QH14", article="98", clause="2")])
    row = run_row(
        q,
        citations=[
            {
                "passage_id": "139264:98",
                "doc_num": "45/2019/QH14",
                "article_number": "98",
                "clause_number": None,
            }
        ],
    )
    assert evaluate([row], [q])["groups"]["1"]["citation_recall"] == 1.0


def test_clause_citation_uses_passage_id_and_context_doc_number_fallback() -> None:
    q = question("q1-07", 1, gold=[GoldRef(doc_num="45/2019/QH14", article="98", clause="3")])
    row = RunRow(
        id=q.id,
        group=q.group,
        outcome="answered",
        citations=[{"passage_id": "139264:98:2"}],
        context=[{"passage_id": "139264:98:2", "doc_num": "45/2019/QH14"}],
        citations_in_context=1,
        gold=q.gold,
        latency_s=1.0,
    )

    stats = evaluate([row], [q])["groups"]["1"]
    assert stats["citation_precision"] == 0.0
    assert stats["citation_recall"] == 0.0


def test_numbers_support_grouped_thousands_decimal_comma_and_tolerance() -> None:
    assert numbers_in("1.500.000 đồng; 1,500,000 đồng; 12,5%") == [
        1_500_000.0,
        1_500_000.0,
        12.5,
    ]
    assert number_correct("Tổng là 1.500.000 đồng", 1_500_000) is True
    assert number_correct("Tổng là 12,5%", 12.5) is True
    assert number_correct("Tổng là 150.500 đồng", 150_000) is True
    assert number_correct("Tổng là 150.751 đồng", 150_000) is False
    assert number_correct("không có số", None) is None


def test_group_outcomes_no_basis_uses_testset_label_and_answered_context_metric() -> None:
    no_basis_q = question("q4-01", 4, has_basis=False, expected_route="retrieve")
    refusal_q = question("q4-02", 4, expected_route="refuse")
    rows = [
        run_row(
            no_basis_q,
            outcome="no_basis",
            predicted_has_basis=True,
            latency_s=2.0,
        ),
        run_row(
            refusal_q,
            outcome="refused",
            citations_in_context=1,
            latency_s=4.0,
        ),
    ]

    stats = evaluate(rows, [no_basis_q, refusal_q])["groups"]["4"]
    assert stats["outcomes"]["no_basis"] == {"count": 1, "rate": 0.5}
    assert stats["outcomes"]["refused"] == {"count": 1, "rate": 0.5}
    assert stats["no_basis_accuracy"] == 1.0
    assert stats["answered_with_context_citation"] is None


def test_number_accuracy_and_context_citation_are_aggregated_per_group() -> None:
    q_num = question(
        "q5-01",
        5,
        gold=[GoldRef(doc_num="45/2019/QH14", article="98", clause="1")],
        numeric_answer=NumericAnswer(value=150_000, unit="đồng"),
    )
    q_answered = question("q1-03", 1, gold=[GoldRef(doc_num="45/2019/QH14", article="98")])
    rows = [
        run_row(q_num, final_answer="150.000 đồng", citations_in_context=0),
        run_row(q_answered, citations_in_context=1, latency_s=3.0),
    ]
    report = evaluate(rows, [q_num, q_answered])
    assert report["groups"]["5"]["number_accuracy"] == 1.0
    assert report["groups"]["1"]["answered_with_context_citation"] == 1.0
    assert report["groups"]["all"]["latency_p50_s"] == 1.0
    assert report["groups"]["all"]["latency_p95_s"] == 3.0


def test_error_rows_count_in_latency_but_not_quality_denominators() -> None:
    q = question("q1-04", 1, gold=[GoldRef(doc_num="45/2019/QH14", article="98")])
    stats = evaluate([run_row(q, error="timeout", latency_s=7.0)], [q])["groups"]["1"]
    assert stats["errors"] == 1 and stats["successful"] == 0
    assert stats["latency_p50_s"] == 7.0
    assert stats["citation_recall"] is None


def test_missing_ids_reported_and_duplicate_or_unknown_rows_rejected() -> None:
    q1 = question("q1-05", 1, gold=[GoldRef(doc_num="45/2019/QH14", article="98")])
    q2 = question("q1-06", 1, gold=[GoldRef(doc_num="45/2019/QH14", article="98")])
    report = evaluate([run_row(q1)], [q1, q2])
    assert report["coverage"]["missing_ids"] == ["q1-06"]
    with pytest.raises(ValueError, match="id lặp"):
        evaluate([run_row(q1), run_row(q1)], [q1])
    unknown = run_row(q1).model_copy(update={"id": "q1-99"})
    with pytest.raises(ValueError, match="không có trong questions"):
        evaluate([unknown], [q1])


def test_cli_reads_fake_jsonl_and_writes_markdown_and_json(tmp_path: Path) -> None:
    q = question(
        "q5-01",
        5,
        gold=[GoldRef(doc_num="45/2019/QH14", article="98", clause="1")],
        numeric_answer=NumericAnswer(value=150_000, unit="đồng"),
    )
    questions_path = tmp_path / "questions.jsonl"
    write_questions(questions_path, [q])
    run_path = tmp_path / "dev-fake.jsonl"
    run_path.write_text(
        json.dumps(
            {
                "id": q.id,
                "group": q.group,
                "outcome": "answered",
                "final_answer": "150.000 đồng",
                "citations": [],
                "context": [],
                "citations_in_context": 0,
                "gold": [ref.model_dump() for ref in q.gold],
                "numeric_answer": q.numeric_answer.model_dump(),
                "has_basis": True,
                "latency_s": 1.25,
                "error": None,
                "config": {"verify": False},
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "results"

    assert (
        main(
            [
                "--file",
                str(run_path),
                "--questions",
                str(questions_path),
                "--out-dir",
                str(out_dir),
            ]
        )
        == 0
    )
    assert (out_dir / "citation-dev-fake.json").is_file()
    markdown = (out_dir / "citation-dev-fake.md").read_text(encoding="utf-8")
    assert "dev-fake.jsonl" in markdown
    assert "số đúng" in markdown
    assert "answered có cit trong context" in markdown


def test_read_run_rows_reports_line_number_for_invalid_json(tmp_path: Path) -> None:
    path = tmp_path / "broken.jsonl"
    path.write_text("{}\n{bad json}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"broken.jsonl:1"):
        read_run_rows(path)
