"""Test phiếu gán nhãn tay và báo cáo độ đồng thuận giữa Jev và người (offline, tmp_path)."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import pytest
from tests.eval.test_citation_eval import question, run_row

from lawrag.eval.judge_agreement import (
    _pairs,
    bootstrap_ci,
    cohen_kappa,
    det_pairs,
    false_accept_rate,
    main,
    sample_items,
    spearman,
    weighted_kappa,
    write_sheet,
)
from lawrag.eval.judge_items import JudgeItem
from lawrag.eval.testset import GoldRef, write_questions


def make_item(qid: str, group: int, passages: list[str] | None = None) -> JudgeItem:
    return JudgeItem(
        id=qid,
        group=group,
        split="dev",
        question=f"Hỏi {qid}?",
        answer="Trả lời.",
        reference_answer="Đáp án.",
        passages=passages or ["Header\nnội dung"],
        passage_ids=["d:1"],
        passage_keys=["p_d1"],
        context_source="chunks",
        context_truncated=False,
        log_mismatch=0,
    )


def test_weighted_kappa_identical_is_one_and_known_table():
    assert weighted_kappa([0, 1, 2, 1], [0, 1, 2, 1], k=3) == pytest.approx(1.0)
    # Tính tay: sum(w*O)=1/6, sum(w*E)=4/9 -> 1 - (1/6)/(4/9) = 0.625
    a = [0, 0, 1, 1, 2, 2]
    b = [0, 1, 1, 2, 2, 2]
    assert weighted_kappa(a, b, k=3) == pytest.approx(0.625)


def test_cohen_kappa_known_value():
    # po = 6/8, pe = 0.5*0.5 + 0.5*0.5 = 0.5 -> (0.75-0.5)/0.5 = 0.5
    a = [1, 1, 1, 0, 0, 0, 1, 0]
    b = [1, 1, 0, 0, 0, 1, 1, 0]
    assert cohen_kappa(a, b) == pytest.approx(0.5)
    assert math.isnan(cohen_kappa([1, 1], [1, 1]))


def test_spearman_with_ties():
    # hạng a = 1, 2.5, 2.5, 4; hạng b = 1, 3, 2, 4 -> 4.5 / sqrt(4.5 * 5)
    assert spearman([1, 2, 2, 3], [1, 3, 2, 4]) == pytest.approx(4.5 / math.sqrt(22.5))
    assert math.isnan(spearman([1, 1, 1], [1, 2, 3]))


def test_bootstrap_ci_deterministic_with_seed():
    a = [0, 1, 2, 3, 4, 3, 2, 1, 0, 4]
    b = [0, 1, 2, 3, 3, 3, 2, 2, 0, 4]
    first = bootstrap_ci(spearman, a, b, n=200, seed=1)
    assert first == bootstrap_ci(spearman, a, b, n=200, seed=1)
    assert first[0] <= first[1] <= 1.0


def test_false_accept_rate():
    assert false_accept_rate([0, 0, 1, 1], [1, 0, 1, 1]) == (0.5, 2)
    # người không đánh dấu câu nào là 0 -> không xác định, không phải 0
    assert false_accept_rate([1, 1], [1, 0]) == (None, 0)


def test_sample_is_stratified_and_stable():
    items = [make_item(f"g{g}-{i}", g) for g in (1, 2, 3, 5) for i in range(10)]
    items += [make_item("g4-0", 4)]
    picked = sample_items(items, n=20, seed=7)
    assert len(picked) == 20
    assert [i.id for i in picked] == sorted(i.id for i in picked)
    assert {i.group for i in picked} == {1, 2, 3, 5}
    assert all(sum(i.group == g for i in picked) == 5 for g in (1, 2, 3, 5))
    assert picked == sample_items(list(reversed(items)), n=20, seed=7)


def test_sample_small_group_takes_all_and_refills():
    items = [make_item(f"g1-{i}", 1) for i in range(2)]
    items += [make_item(f"g{g}-{i}", g) for g in (2, 3, 5) for i in range(10)]
    picked = sample_items(items, n=20, seed=1)
    assert len(picked) == 20
    assert sum(i.group == 1 for i in picked) == 2


def test_sheet_refuses_to_overwrite(tmp_path):
    out = tmp_path / "judge_labels.csv"
    long_text = "x" * 400
    write_sheet([make_item("a", 1, [f"H1\n{long_text}", "H2\nngắn"])], out)
    raw = out.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    with out.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["id"] == "a"
    assert rows[0]["passages_excerpt"] == f"H1\n{'x' * 300}\n\nH2\nngắn"
    for col in ("human_correctness", "human_faithful", "human_relevant", "labeller", "note"):
        assert rows[0][col] == ""
    with pytest.raises(FileExistsError):
        write_sheet([make_item("a", 1)], out)


def _write_labels(path: Path, rows: list[tuple[str, str, str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "human_correctness", "human_faithful", "human_relevant"])
        w.writerows(rows)


def _score_row(qid: str, level: int | None, f1, faith, rel, error=None) -> dict:
    return {
        "id": qid,
        "error": error,
        "scores": {
            "repeats": 1,
            "correctness_level": level,
            "answer_correctness": f1,
            "faithfulness": faith,
            "answer_relevancy": rel,
        },
    }


def test_agree_skips_unlabelled_rows_and_reports_two_files(tmp_path):
    labels = tmp_path / "l1.csv"
    labels2 = tmp_path / "l2.csv"
    _write_labels(
        labels,
        [
            ("q1", "4", "1", "1"),
            ("q2", "0", "0", "0"),
            ("q3", "2", "1", "1"),
            ("q4", "3", "0", "1"),
            ("q5", "", "", ""),  # chưa gán nhãn
            ("q6", "1", "1", "1"),  # Jev lỗi
        ],
    )
    _write_labels(
        labels2,
        [
            ("q1", "4", "1", "1"),
            ("q2", "1", "0", "0"),
            ("q3", "2", "1", "0"),
            ("q4", "3", "0", "1"),
        ],
    )
    rows = [
        _score_row("q1", 4, 0.9, 1.0, 0.9),
        _score_row("q2", 1, 0.2, 0.5, 0.1),
        _score_row("q3", 2, 0.5, 1.0, 0.7),
        _score_row("q4", 3, 0.7, 1.0, 0.6),  # faithful: người 0, Jev 1 -> chấp nhận sai
        _score_row("q6", None, None, None, None, error="http 500"),
    ]
    scores = tmp_path / "run.jev-en.jsonl"
    scores.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    out = tmp_path / "agreement.md"
    rc = main(
        ["agree", "--labels", str(labels), "--labels2", str(labels2), "--scores", str(scores)]
        + ["--out", str(out)]
    )
    assert rc == 0
    text = out.read_text(encoding="utf-8")
    assert "run.jev-en" in text
    assert "n = 4" in text  # q5 chưa nhãn, q6 lỗi bị bỏ
    assert "chưa gán nhãn: 1" in text
    assert "Jev lỗi hoặc thiếu điểm: 1" in text
    assert "Người–người" in text
    # faithful: người [1,0,1,0], Jev [1,0,1,1] -> FAR = 1/2 (n = 2 câu người đánh dấu không)
    assert "50,0% (1/2)" in text


def test_pairs_keeps_unparsed_row_with_metric_and_drops_repeats_zero():
    labels = {
        "a": {"h": 1},
        "b": {"h": 0},
        "c": {"h": 1},
        "d": {"h": 1},
    }
    scored = {
        "a": _score_row("a", 3, 0.5, 1.0, 1.0, error="unparsed: q7"),  # còn chỉ số: giữ
        "b": _score_row("b", 3, 0.5, None, 1.0),  # thiếu đúng chỉ số cần: bỏ
        "c": {"id": "c", "error": "HTTP 400", "scores": {"repeats": 0, "faithfulness": None}},
    }
    human, jev, unlabelled, missing = _pairs(labels, scored, "h", "faithfulness")
    assert (human, jev, unlabelled, missing) == ([1], [1.0], 0, 3)


def test_det_so_judge_voi_dung_tong_hop_tren_moi_cau(tmp_path):
    gold = [GoldRef(doc_num="45/2019/QH14", article="98", clause="1")]
    hit = [{"passage_id": "139264:98:1", "doc_num": "45/2019/QH14", "article_number": "98"}]
    qs = [question(f"q1-0{i}", 1, gold=gold) for i in range(1, 5)]
    rows = [
        run_row(qs[0], citations=hit),  # tất định đúng, judge 4 -> cả hai đúng
        run_row(qs[1], citations=hit),  # tất định đúng, judge 1 -> chỉ tất định
        run_row(qs[2]),  # tất định sai, judge 3 -> chỉ judge
        run_row(qs[3]),  # judge lỗi -> bỏ
    ]
    qfile = tmp_path / "questions.jsonl"
    write_questions(qfile, qs)
    run_dir = tmp_path / "baseline"
    run_dir.mkdir()
    (run_dir / "r1.jsonl").write_text(
        "\n".join(r.model_dump_json() for r in rows), encoding="utf-8"
    )
    judged = [
        {**_score_row(q.id, lv, None, None, None), "run_file": "r1.jsonl"}
        for q, lv in zip(qs[:3], (4, 1, 3), strict=True)
    ] + [{"id": qs[3].id, "run_file": "r1.jsonl", "scores": {"repeats": 0}}]
    scores = tmp_path / "r1.qwen-en.jsonl"
    scores.write_text("\n".join(json.dumps(r) for r in judged), encoding="utf-8")
    out = tmp_path / "det.md"
    rc = main(
        ["det", "--scores", str(scores), "--run-dir", str(run_dir)]
        + ["--questions", str(qfile), "--out", str(out)]
    )
    assert rc == 0
    text = out.read_text(encoding="utf-8")
    # n = 3; tất định 2/3, judge 2/3, khớp 1/3; mỗi ô lệch một câu
    assert "| r1 | 3 | 66,7 | 66,7 | 0,33 |" in text
    assert "| 1 | 1 | 1 | 0 |" in text
    assert "Judge lỗi hoặc thiếu điểm: r1 1" in text
    assert "Tất định đúng, judge sai (1 câu): q1-02 1/1" in text
    assert "Judge đúng, tất định sai (1 câu): q1-03 1/1" in text


def test_det_tu_choi_cau_khong_co_trong_run():
    q = question("q1-01", 1, gold=[GoldRef(doc_num="45/2019/QH14", article="98")])
    with pytest.raises(ValueError, match="q1-99"):
        det_pairs([run_row(q)], {"q1-99": _score_row("q1-99", 4, None, None, None)}, {q.id: q})
