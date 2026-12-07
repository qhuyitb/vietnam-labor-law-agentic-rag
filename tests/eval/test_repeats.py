"""Test offline cho đo lặp trên tập câu cân bằng (eval/repeats.py, deviation #96)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest
from tests.eval.test_citation_eval import question, run_row

from lawrag.eval.cv import default_questions
from lawrag.eval.repeats import render
from lawrag.eval.testset import read_questions

QUESTIONS = {f"q4-{i:02d}": question(f"q4-{i:02d}", 4, has_basis=False) for i in range(1, 5)}


def run(correct: int) -> list:
    """Lượt có `correct` câu đầu đúng (câu không căn cứ: không trả lời là đúng)."""
    return [
        run_row(q, outcome="no_basis" if n < correct else "answered")
        for n, q in enumerate(QUESTIONS.values())
    ]


def test_trung_binh_do_lech_chuan_va_so_cap() -> None:
    report = render({"agent": [run(4), run(2)], "cs": [run(1)]}, QUESTIONS)
    assert "| agent | 2 | 75.0 ± 35.4 |" in report
    assert "| cs | 1 | 25.0 |" in report
    assert "| agent | 4/4, 2/4 |" in report
    assert "| cs | 1 | 3 / 0 / 1 | 0.250 |" in report


def test_luot_thieu_cau_thi_bao_loi() -> None:
    with pytest.raises(ValueError, match="thiếu 1 câu: q4-04"):
        render({"agent": [run(4)[:3]]}, QUESTIONS)


def test_tap_can_bang_dung_co_va_khong_trung() -> None:
    root = Path(__file__).parents[2]
    split = json.loads((root / "data/testset/balanced_split.json").read_text(encoding="utf-8"))
    group = {q.id: q.group for f in default_questions() for q in read_questions(root / f)}
    assert Counter(group[i] for i in split["dev"]) == dict.fromkeys(range(1, 6), 25)
    assert Counter(group[i] for i in split["test"]) == dict.fromkeys(range(1, 6), 30)
    assert not set(split["dev"]) & set(split["test"])
