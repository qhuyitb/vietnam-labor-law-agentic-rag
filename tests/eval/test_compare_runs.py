"""Test offline cho compare_runs: điểm từng câu, kiểm định cặp, bootstrap, CLI."""

from __future__ import annotations

import json

import pytest
from tests.eval.test_citation_eval import question, run_row

from lawrag.eval.compare_runs import (
    bootstrap_ci,
    compare,
    main,
    paired_p_value,
    question_kind,
)
from lawrag.eval.testset import GoldRef, NumericAnswer, write_questions

GOLD = [GoldRef(doc_num="45/2019/QH14", article="98", clause="1")]
HIT = [{"passage_id": "139264:98:1", "doc_num": "45/2019/QH14", "article_number": "98"}]
MISS = [{"passage_id": "1:5", "doc_num": "1/2020/NĐ-CP", "article_number": "5"}]


def cell(report, metric, group="all"):
    return next(c for c in report["cells"] if c["metric"] == metric and c["group"] == group)


def test_loai_cau() -> None:
    assert question_kind(question("q1-01", 1, gold=GOLD)) == "answerable"
    assert question_kind(question("q4-01", 4, has_basis=False)) == "unanswerable"
    assert question_kind(question("q4-02", 4, expected_route="refuse")) == "out_of_scope"


def test_p_mcnemar_chinh_xac() -> None:
    assert paired_p_value(0, 0) == 1.0
    assert paired_p_value(5, 0) == pytest.approx(2 / 32)
    assert paired_p_value(9, 1) == pytest.approx(2 * 11 / 1024)
    assert paired_p_value(3, 3) == 1.0


def test_bootstrap_tat_dinh_va_bao_chenh_lech() -> None:
    a, b = [1.0] * 8 + [0.0] * 2, [1.0] * 5 + [0.0] * 5
    low, high = bootstrap_ci(a, b, samples=2000)
    assert (low, high) == bootstrap_ci(a, b, samples=2000)
    assert low <= 0.3 <= high
    assert bootstrap_ci([1.0, 1.0], [1.0, 1.0]) == (0.0, 0.0)


def test_so_tung_cau_theo_loai() -> None:
    q1 = question("q1-01", 1, gold=GOLD)
    q2 = question("q1-02", 1, gold=GOLD)
    q4 = question("q4-01", 4, has_basis=False)
    q5 = question("q5-01", 5, gold=GOLD, numeric_answer=NumericAnswer(value=200000, unit="đồng"))
    refuse = question("q4-02", 4, expected_route="refuse")
    a = [
        run_row(q1, citations=HIT),
        run_row(q2, outcome="no_basis"),
        run_row(q4, outcome="no_basis"),
        run_row(q5, citations=HIT, final_answer="Tiền làm thêm là 200.000 đồng."),
        run_row(refuse, outcome="refused"),
    ]
    b = [
        run_row(q1, citations=HIT),
        run_row(q2, citations=MISS),
        run_row(q4, citations=MISS),
        run_row(q5, citations=HIT, final_answer="Tiền làm thêm là 150.000 đồng."),
    ]
    report = compare(a, b, [q1, q2, q4, q5, refuse], split="dev")
    assert report["common"] == 4 and report["only_a"] == ["q4-02"]
    # q1-02: A không trả lời, B trả lời sai căn cứ → hòa ở đúng căn cứ, A thắng ở không trả lời sai
    assert cell(report, "gold_hit")["wins"] == [] and cell(report, "gold_hit")["losses"] == []
    assert cell(report, "not_wrong")["wins"] == ["q1-02"]
    assert cell(report, "numeric")["wins"] == ["q5-01"]
    assert cell(report, "no_fabrication")["wins"] == ["q4-01"]
    composite = cell(report, "composite")
    assert composite["wins"] == ["q4-01", "q5-01"] and composite["losses"] == []
    assert composite["n"] == 4 and composite["a"] == pytest.approx(0.75)
    # B không có câu ngoài phạm vi nên không có ô từ chối đúng
    assert not [c for c in report["cells"] if c["metric"] in ("refused", "oos_not_answered")]
    assert composite["verdict"] == "không khác biệt có ý nghĩa"


def test_cau_loi_khong_duoc_so() -> None:
    q1 = question("q1-01", 1, gold=GOLD)
    report = compare(
        [run_row(q1, error="APITimeoutError")], [run_row(q1, citations=HIT)], [q1], split="dev"
    )
    assert report["common"] == 0 and report["errors_a"] == ["q1-01"] and report["cells"] == []


def test_cli_ghi_markdown_va_json(tmp_path) -> None:
    q1 = question("q1-01", 1, gold=GOLD)
    questions = tmp_path / "questions.jsonl"
    write_questions(questions, [q1])
    for name, cites in (("agent.jsonl", HIT), ("base.jsonl", MISS)):
        (tmp_path / name).write_text(run_row(q1, citations=cites).model_dump_json() + "\n")
    out = tmp_path / "out"
    code = main(
        [
            "--a",
            str(tmp_path / "agent.jsonl"),
            "--b",
            str(tmp_path / "base.jsonl"),
            "--questions",
            str(questions),
            "--split",
            "dev",
            "--out-dir",
            str(out),
        ]
    )
    assert code == 0
    report = json.loads((out / "compare-agent-vs-base.json").read_text())
    assert cell(report, "gold_hit")["wins"] == ["q1-01"]
    markdown = (out / "compare-agent-vs-base.md").read_text()
    assert "| đúng căn cứ | Tổng | 1 | 1.000 | 0.000 | +1.000 |" in markdown


def test_cau_ngoai_pham_vi_khi_ban_co_so_cung_chay() -> None:
    # Bản cơ sở chạy --include-refuse: không có route, ra no_basis (an toàn) hoặc trả lời bừa
    r1 = question("q4-02", 4, expected_route="refuse")
    r2 = question("q4-03", 4, expected_route="refuse")
    a = [run_row(r1, outcome="refused"), run_row(r2, outcome="refused")]
    b = [run_row(r1, outcome="no_basis"), run_row(r2, citations=MISS)]
    report = compare(a, b, [r1, r2], split="dev")
    assert cell(report, "oos_not_answered")["wins"] == ["q4-03"]
    assert cell(report, "oos_not_answered")["b"] == pytest.approx(0.5)
    assert cell(report, "refused")["wins"] == ["q4-02", "q4-03"]
    # Đúng tổng hợp dùng cùng luật "không trả lời" cho mọi cấu hình (deviation #98): bản cơ sở không
    # có route nên không bị điểm 0 cấu trúc ở câu ngoài phạm vi, chỉ thua ở câu trả lời bừa
    assert cell(report, "composite")["wins"] == ["q4-03"]
    assert cell(report, "composite")["b"] == pytest.approx(0.5)


def test_du_can_cu_chi_cham_cau_nhieu_nhan_va_can_moi_nhan() -> None:
    gold2 = [*GOLD, GoldRef(doc_num="45/2019/QH14", article="113", clause=None)]
    multi = question("q2-01", 2, gold=gold2)
    single = question("q1-01", 1, gold=GOLD)
    both = [*HIT, {"passage_id": "139264:113", "doc_num": "45/2019/QH14", "article_number": "113"}]
    a = [run_row(multi, citations=both), run_row(single, citations=HIT)]
    b = [run_row(multi, citations=HIT), run_row(single, citations=HIT)]
    report = compare(a, b, [multi, single], split="dev")
    full = cell(report, "full_basis")
    assert full["n"] == 1 and full["wins"] == ["q2-01"]
    # Một nhãn trúng vẫn là đúng căn cứ, chỉ thiếu ở đủ căn cứ
    assert cell(report, "gold_hit")["ties"] == 2


def test_route_dung_chi_cham_run_co_route() -> None:
    q1 = question("q1-01", 1, gold=GOLD)
    q4 = question("q4-02", 4, expected_route="refuse")
    agent = [
        run_row(q1, citations=HIT, route_label="retrieve"),
        run_row(q4, outcome="no_basis", route_label="retrieve"),
    ]
    other = [
        run_row(q1, citations=HIT, route_label="retrieve"),
        run_row(q4, outcome="refused", route_label="refuse"),
    ]
    report = compare(agent, other, [q1, q4], split="dev")
    assert cell(report, "route")["a"] == pytest.approx(0.5)
    assert cell(report, "route")["losses"] == ["q4-02"]
    baseline = [run_row(q1, citations=HIT), run_row(q4, outcome="no_basis")]
    cells = compare(agent, baseline, [q1, q4], split="dev")["cells"]
    assert cells and not [c for c in cells if c["metric"] == "route"]
