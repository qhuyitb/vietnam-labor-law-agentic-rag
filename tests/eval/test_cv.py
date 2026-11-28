"""Test offline cho kiểm tra chéo 5-fold (eval/cv.py, deviation #87)."""

from __future__ import annotations

import json
from collections import Counter

import pytest
from tests.eval.test_citation_eval import question, run_row

from lawrag.eval.cv import (
    K,
    bootstrap_mean_ci,
    load_or_make_folds,
    main,
    make_folds,
    summarize,
)
from lawrag.eval.testset import GoldRef, write_questions

GOLD = [GoldRef(doc_num="45/2019/QH14", article="98", clause="1")]
HIT = [{"passage_id": "139264:98:1", "doc_num": "45/2019/QH14", "article_number": "98"}]


def pool() -> list:
    qs = [question(f"q1-{i:02d}", 1, gold=GOLD) for i in range(1, 23)]
    qs += [question(f"q4-{i:02d}", 4, has_basis=False) for i in range(1, 9)]
    qs += [question(f"q4-{i:02d}", 4, expected_route="refuse") for i in range(9, 14)]
    return qs


def test_fold_tat_dinh_can_bang_va_phan_tang() -> None:
    qs = pool()
    folds = make_folds(qs)
    assert folds == make_folds(qs)
    sizes = Counter(folds.values())
    assert set(sizes) == set(range(K))
    assert max(sizes.values()) - min(sizes.values()) <= 1
    # Mỗi tầng chia đều: 22 câu có căn cứ nhóm 1 -> mỗi fold 4 hoặc 5 câu
    per_fold = Counter(folds[q.id] for q in qs if q.id.startswith("q1-"))
    assert max(per_fold.values()) - min(per_fold.values()) <= 1
    assert make_folds(qs, seed=1) != folds


def test_file_fold_ghi_roi_doc_lai_va_bao_lech(tmp_path) -> None:
    qs = pool()
    path = tmp_path / "cv_folds.json"
    folds = load_or_make_folds(path, qs)
    assert json.loads(path.read_text())["folds"] == folds
    assert load_or_make_folds(path, qs) == folds
    with pytest.raises(ValueError, match="không khớp"):
        load_or_make_folds(path, qs[:-1])


def test_bootstrap_mot_run() -> None:
    assert bootstrap_mean_ci([]) == (0.0, 0.0)
    low, high = bootstrap_mean_ci([1.0] * 8 + [0.0] * 2, samples=2000)
    assert low <= 0.8 <= high
    assert bootstrap_mean_ci([1.0, 1.0]) == (1.0, 1.0)


def test_tong_hop_trung_binh_fold_va_mcnemar() -> None:
    qs = pool()
    folds = make_folds(qs)
    a = [
        run_row(q, citations=HIT) if q.id.startswith("q1-") else run_row(q, outcome="refused")
        for q in qs
    ]
    b = [
        run_row(q, citations=HIT) if q.id < "q1-12" else run_row(q, outcome="no_basis")
        for q in qs
        if q.id != "q1-01"  # thiếu một câu
    ]
    report = summarize({"A": a, "B": b}, qs, folds)
    cell = next(
        c
        for c in report["cells"]
        if c["run"] == "A" and c["metric"] == "composite" and c["group"] == "all"
    )
    assert cell["n"] == len(qs)
    assert cell["mean"] == pytest.approx(1.0) and cell["std"] == pytest.approx(0.0)
    assert len(cell["folds"]) == K
    assert report["missing"]["B"] == ["q1-01"]
    pair = next(p for p in report["pairs"] if p["metric"] == "gold_hit" and p["group"] == "all")
    # Chung 21 câu nhóm 1: A trúng cả 21, B trúng q1-02..q1-11 (10 câu)
    assert (pair["n"], pair["wins"], pair["losses"]) == (21, 11, 0)
    assert pair["significant"]
    b_cell = next(
        c
        for c in report["cells"]
        if c["run"] == "B" and c["metric"] == "gold_hit" and c["group"] == "1"
    )
    assert b_cell["pooled"] == pytest.approx(10 / 21)
    assert b_cell["std"] > 0


def test_cli_ghi_bao_cao(tmp_path) -> None:
    qs = pool()
    qpath = tmp_path / "q.jsonl"
    write_questions(qpath, qs)
    rpath = tmp_path / "run.jsonl"
    rpath.write_text(
        "".join(run_row(q, citations=HIT).model_dump_json() + "\n" for q in qs), encoding="utf-8"
    )
    out = tmp_path / "cv.md"
    folds = tmp_path / "folds.json"
    code = main(
        ["--questions", str(qpath), "--folds", str(folds), "--run", f"R={rpath}", "--out", str(out)]
    )
    assert code == 0
    text = out.read_text(encoding="utf-8")
    assert "Kiểm tra chéo 5-fold (35 câu)" in text and "| R | tất cả |" in text
    assert json.loads(out.with_suffix(".json").read_text())["k"] == K


def test_mac_dinh_gop_batch4_khi_co_file(tmp_path) -> None:
    from lawrag.eval.cv import DEFAULT_QUESTIONS, default_questions

    missing = str(tmp_path / "questions_batch4.jsonl")
    assert default_questions((missing,)) == list(DEFAULT_QUESTIONS)
    (tmp_path / "questions_batch4.jsonl").write_text("", encoding="utf-8")
    assert default_questions((missing,)) == [*DEFAULT_QUESTIONS, missing]
