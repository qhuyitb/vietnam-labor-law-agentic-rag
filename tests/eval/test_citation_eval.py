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
    number_needs_review,
    numbers_in,
    read_run_rows,
    render_markdown,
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
        missing_detail=["vùng"] if expected_route == "clarify" else [],
        clarify_reply="Hà Nội" if expected_route == "clarify" else None,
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
    warnings: list[str] | None = None,
    route_label: str | None = None,
    sub_questions: list[str] | None = None,
) -> RunRow:
    return RunRow(
        warnings=warnings or [],
        route_label=route_label,
        expected_route=q.expected_route if route_label else None,
        sub_questions=sub_questions or [],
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


def test_reference_numbers_do_not_count_as_numeric_answer() -> None:
    text = "Theo Điều 113 khoản 7 Bộ luật Lao động 45/2019/QH14 năm 2019, không có căn cứ."
    assert numbers_in(text) == []
    assert number_correct(text, 45) is False
    assert number_correct(text, 7) is False
    assert number_correct(text, 113) is False
    assert number_correct("Theo Nghị định 145/2020/NĐ-CP, nghỉ 14 ngày", 14) is True
    assert number_correct("Theo khoản 7 Điều 13, nghỉ 7 ngày", 7) is True


def test_numbers_echoed_from_question_do_not_count() -> None:
    # q5-17 buổi 18/11: câu trả lời chép lại "8 tháng" của câu hỏi và nói chưa tính được, đáp án 8 ngày
    question = "Người lao động làm việc đủ 8 tháng trong năm. Số ngày nghỉ hằng năm là bao nhiêu?"
    echo = "Người lao động làm việc đủ 8 tháng trong năm, chưa thể tính được con số chắc chắn."
    assert number_correct(echo, 8, question=question) is False
    assert number_correct(echo, 8) is True  # không truyền câu hỏi thì giữ cách chấm cũ
    # Cùng con số nhưng khác đơn vị với câu hỏi là đáp án thật, không bị bỏ
    assert number_correct("Làm đủ 8 tháng thì được nghỉ 8 ngày.", 8, question=question) is True
    question_12 = "Làm việc đủ 12 tháng và có 6 năm làm việc. Được nghỉ bao nhiêu ngày hằng năm?"
    assert number_correct("Đủ 12 tháng được nghỉ 12 ngày.", 12, question=question_12) is True
    assert number_correct("Đủ 12 tháng, chưa tính được.", 12, question=question_12) is False
    assert (
        number_correct(
            "Lương 40.000 đồng/giờ, phần trả thêm 36.000 đồng",
            36_000,
            question=("Lương 40.000 đồng/giờ, làm 3 giờ ban đêm. Phần trả thêm là bao nhiêu?"),
        )
        is True
    )


def test_unit_rejects_intermediate_and_other_unit_numbers() -> None:
    """Hai lỗi chấm số trong audit 12/12 (deviation #97), đều đúng oan khi không xét đơn vị."""
    # q5-48: đáp án 6.000.000 đồng, câu trả lời kết luận 12.000.000 đồng; 6.000.000 chỉ là thừa số
    wrong = "Tiền lương ngừng việc là 2 x 6.000.000 = 12.000.000 đồng."
    assert number_correct(wrong, 6_000_000) is True
    assert number_correct(wrong, 6_000_000, unit="đồng") is False
    # Đáp án 12 ngày, câu trả lời "chưa thể tính được" chỉ nhắc 12 tháng (không có trong câu hỏi)
    vague = "Cần làm đủ 12 tháng mới tính, nên chưa thể tính được số ngày nghỉ."
    assert number_correct(vague, 12, question="Được nghỉ bao nhiêu ngày?") is True
    assert number_correct(vague, 12, question="Được nghỉ bao nhiêu ngày?", unit="ngày") is False
    # Đáp án thật vẫn đúng: "28 triệu đồng", đơn vị ghép "đồng/tháng"
    assert number_correct("Mức trợ cấp là 28 triệu đồng.", 28_000_000, unit="đồng") is True
    assert number_correct("Lương 6.000.000 đồng/tháng", 6_000_000, unit="đồng/tháng") is True


def test_number_review_flags_two_values_with_answer_unit() -> None:
    q = question(
        "q5-01",
        5,
        gold=[GoldRef(doc_num="45/2019/QH14", article="98", clause=None)],
        numeric_answer=NumericAnswer(value=12_000_000, unit="đồng"),
    )
    two = run_row(q, final_answer="Lương 6.000.000 đồng, được trả 12.000.000 đồng.")
    one = run_row(q, final_answer="Được trả 12.000.000 đồng (2 x 6.000.000).")
    assert number_needs_review(two.final_answer or "", "đồng") is True
    assert number_needs_review(one.final_answer or "", "đồng") is False
    # Gắn cờ, không chấm sai: số đúng vẫn là 1/1
    report = evaluate([two], [q])
    assert report["number_review_ids"] == ["q5-01"]
    assert report["groups"]["5"]["number_counts"] == {"correct": 1, "total": 1}
    assert "cần xem tay: q5-01" in render_markdown(report, run_file="x.jsonl")
    assert evaluate([one], [q])["number_review_ids"] == []


def test_refuse_accuracy_counts_only_expected_refuse_questions() -> None:
    refuse = question("q4-02", 4, expected_route="refuse")
    other = question("q4-03", 4, has_basis=False)
    rows = [
        run_row(refuse, outcome="refused"),
        run_row(other, outcome="answered"),
    ]
    report = evaluate(rows, [refuse, other])
    group = report["groups"]["4"]
    assert group["refuse_counts"] == {"correct": 1, "total": 1}
    assert group["refuse_accuracy"] == 1.0
    assert group["no_basis_counts"] == {"correct": 0, "total": 1}


def test_route_accuracy_confusion_and_sub_question_split_for_agent_rows() -> None:
    gold = [GoldRef(doc_num="45/2019/QH14", article="25")]
    gold2 = [*gold, GoldRef(doc_num="45/2019/QH14", article="26")]
    q_ok = question("q1-01", 1, gold=gold)
    q_clarify = question("q1-02", 1, gold=gold, expected_route="clarify")
    q_multi = question("q2-01", 2, gold=gold2)
    q_single = question("q2-02", 2, gold=gold2)
    q_refuse = question("q4-02", 4, expected_route="refuse")
    rows = [
        run_row(q_ok, route_label="retrieve"),
        run_row(q_clarify, outcome="answered", route_label="retrieve"),
        run_row(q_multi, route_label="retrieve", sub_questions=["a", "b"]),
        run_row(q_single, route_label="retrieve", sub_questions=["a"]),
        run_row(q_refuse, outcome="refused", route_label="refuse"),
    ]
    report = evaluate(rows, [q_ok, q_clarify, q_multi, q_single, q_refuse])
    total = report["groups"]["all"]
    assert total["route_counts"] == {"correct": 4, "total": 5}
    assert total["route_confusion"] == {
        "clarify->retrieve": 1,
        "refuse->refuse": 1,
        "retrieve->retrieve": 3,
    }
    assert report["groups"]["2"]["sub_question_split_counts"] == {"split": 1, "total": 2}
    assert report["groups"]["4"]["refuse_accuracy"] == 1.0
    assert "### Route và cảnh báo" in render_markdown(report, run_file="x.jsonl")


def test_baseline_rows_without_route_skip_route_metrics() -> None:
    q = question("q1-01", 1, gold=[GoldRef(doc_num="45/2019/QH14", article="25")])
    report = evaluate([run_row(q)], [q])
    assert report["groups"]["all"]["route_accuracy"] is None
    assert "không chấm route" in render_markdown(report, run_file="x.jsonl")


def test_answered_with_incomplete_warning_is_counted_separately() -> None:
    gold = [GoldRef(doc_num="45/2019/QH14", article="25")]
    qs = [question(f"q1-0{i}", 1, gold=gold) for i in range(1, 4)]
    warned = "câu trả lời có thể chưa đầy đủ: thiếu mức phạt"
    rows = [
        run_row(qs[0], warnings=[warned]),
        run_row(qs[1], warnings=["không tìm thấy đoạn nào cho câu hỏi"]),
        run_row(qs[2], outcome="no_basis", warnings=[warned]),
    ]
    group = evaluate(rows, qs)["groups"]["1"]
    assert group["answered_incomplete_counts"] == {"warned": 1, "answered": 2}


def test_latency_percentile_uses_nearest_rank_like_run_baseline() -> None:
    q = question("q1-01", 1, gold=[GoldRef(doc_num="45/2019/QH14", article="25")])
    qs = [question(f"q1-{i:02d}", 1, gold=q.gold) for i in range(1, 11)]
    rows = [run_row(x, latency_s=float(i)) for i, x in enumerate(qs, start=1)]
    group = evaluate(rows, qs)["groups"]["1"]
    # nearest-rank trên 1..10: p50 là phần tử thứ 5, p95 là phần tử thứ 10
    assert group["latency_p50_s"] == 5.0
    assert group["latency_p95_s"] == 10.0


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


def test_number_words_nghin_trieu_ty_are_understood() -> None:
    assert numbers_in("28 triệu đồng") == [28_000_000.0]
    assert numbers_in("1,5 triệu đồng") == [1_500_000.0]
    assert numbers_in("500 nghìn đồng, 3 ngàn, 2 tỷ") == [500_000.0, 3_000.0, 2_000_000_000.0]
    assert number_correct("Khoản tiền là 28 triệu đồng.", 28_000_000) is True
    # "28 triệu" không còn bị đọc là 28 trần
    assert number_correct("Khoản tiền là 28 triệu đồng.", 28) is False
    # số không kèm đơn vị chữ giữ nguyên cách đọc cũ
    assert numbers_in("12,5% và 1.500.000 đồng") == [12.5, 1_500_000.0]
    # chữ "triệu" đứng trước số, không phải đơn vị của nó
    assert numbers_in("triệu chứng 5") == [5.0]


def test_cli_does_not_count_abbreviation_variants_in_coverage(tmp_path: Path) -> None:
    gold = [GoldRef(doc_num="45/2019/QH14", article="25")]
    original = question("q1-16", 1, gold=gold)
    variant = original.model_copy(update={"id": "q1-16v", "variant_of": "q1-16"})
    questions_path = tmp_path / "questions.jsonl"
    write_questions(questions_path, [original, variant])
    run_path = tmp_path / "dev-fake.jsonl"
    run_path.write_text(
        json.dumps(
            {
                "id": original.id,
                "group": 1,
                "outcome": "answered",
                "final_answer": "x",
                "citations": [],
                "context": [],
                "citations_in_context": 0,
                "gold": [ref.model_dump() for ref in gold],
                "latency_s": 1.0,
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "results"

    args = ["--file", str(run_path), "--questions", str(questions_path), "--out-dir", str(out_dir)]
    assert main(args) == 0
    report = json.loads((out_dir / "citation-dev-fake.json").read_text(encoding="utf-8"))
    # biến thể không nằm trong tập cần chạy: chỉ 1 câu độc lập, không thiếu câu nào
    assert report["coverage"]["expected"] == 1 and report["coverage"]["missing_ids"] == []


def test_selective_answering_scores_abstention_by_question_kind() -> None:
    """ "Không trả lời" đúng hay sai tùy câu có căn cứ hay không (buổi đo 01/11)."""
    gold = [GoldRef(doc_num="45/2019/QH14", article="98", clause="1")]
    hit = {
        "passage_id": "139264:98:1",
        "doc_num": "45/2019/QH14",
        "article_number": "98",
        "clause_number": "1",
    }
    miss = {**hit, "passage_id": "139264:99", "article_number": "99", "clause_number": None}
    a1, a2, a3 = (question(f"q1-0{i}", 1, gold=gold) for i in (1, 2, 3))
    n1, n2, n3 = (question(f"q4-0{i}", 4, has_basis=False) for i in (1, 2, 3))
    out = question("q4-09", 4, expected_route="refuse")
    rows = [
        run_row(a1, citations=[hit]),
        run_row(a2, citations=[miss]),
        run_row(a3, outcome="clarify"),
        run_row(n1, outcome="answered"),
        run_row(n2, outcome="no_basis"),
        run_row(n3, outcome="clarify"),
        run_row(out, outcome="refused"),
    ]
    sel = evaluate(rows, [a1, a2, a3, n1, n2, n3, out])["groups"]["all"]["selective"]
    assert (sel["answerable"], sel["answered"], sel["answered_hit"]) == (3, 2, 1)
    assert sel["coverage"] == round(2 / 3, 4) and sel["selective_accuracy"] == 0.5
    assert sel["over_abstention"] == round(1 / 3, 4)
    assert sel["unanswerable"] == 3 and sel["hallucination_rate"] == round(1 / 3, 4)
    assert sel["safe_abstention_rate"] == round(2 / 3, 4)
    assert sel["matrix"]["out_of_scope->refused"] == 1
    assert sel["matrix"]["answerable->clarify"] == 1


def test_number_accuracy_only_counts_answered_rows() -> None:
    """Câu `no_basis` vẫn giữ bản nháp trong câu trả lời; con số trong đó không được tính là đúng."""
    q = question(
        "q5-01",
        5,
        gold=[GoldRef(doc_num="45/2019/QH14", article="98")],
        numeric_answer=NumericAnswer(value=150000, unit="đồng"),
    )
    rows = [run_row(q, outcome="no_basis", final_answer="Chưa đủ căn cứ. 150.000 đồng.")]
    group = evaluate(rows, [q])["groups"]["5"]
    assert group["number_counts"] == {"correct": 0, "total": 1}


def test_hitl_scores_asking_detail_and_answer_after_reply() -> None:
    gold = [GoldRef(doc_num="293/2025/NĐ-CP", article="3")]
    hit = {"passage_id": "183939:3", "doc_num": "293/2025/NĐ-CP", "article_number": "3"}
    q1, q2, q3 = (question(f"h1-0{i}", 1, gold=gold, expected_route="clarify") for i in (1, 2, 3))
    rows = [
        run_row(q1, citations=[hit]).model_copy(
            update={"hitl": {"asked": True, "stage": "grade", "question": "Bạn ở VÙNG nào?"}}
        ),
        run_row(q2, citations=[]).model_copy(
            update={"hitl": {"asked": True, "stage": "intake", "question": "Bạn bao nhiêu tuổi?"}}
        ),
        run_row(q3, outcome="no_basis").model_copy(update={"hitl": {"asked": False}}),
    ]
    h = evaluate(rows, [q1, q2, q3])["groups"]["all"]["hitl"]
    assert (h["total"], h["asked"], h["detail_match"]) == (3, 2, 1)
    assert h["answered_after"] == 2 and h["correct_after"] == 1
    assert h["stage"] == {"grade": 1, "intake": 1, "không hỏi lại": 1}
    assert h["detail_match_rate"] == 0.5


def test_hang_nam_kem_so_khong_bi_bo_nhu_nam_duong_lich() -> None:
    # 07/11, q5-07: "nghỉ hằng năm 14 ngày" bị xóa mất 14 vì "năm <số>" bị coi là năm dương lịch
    answer = "người lao động được nghỉ hằng năm 14 ngày làm việc; 12 năm đủ 2 lần 5 năm"
    assert 14.0 in numbers_in(answer)
    assert number_correct(answer, 14) is True
    # Năm dương lịch (4 chữ số) vẫn bị bỏ
    assert numbers_in("Luật có hiệu lực từ năm 2019") == []
    assert numbers_in("mỗi năm 12 ngày") == [12.0]
