"""Schema bộ kiểm thử, đọc/ghi jsonl, chia dev/test phân tầng theo nhóm."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from lawrag.eval.testset import (
    ExpectedRef,
    Question,
    load_questions,
    main,
    split_questions,
    summarize,
    write_questions,
)


def q(i: int, group: int, **kw) -> Question:
    base = dict(
        id=f"q{i}",
        group=group,
        question=f"Câu hỏi số {i} về lao động",
        expected_refs=[ExpectedRef(doc_id="139264", article_number="98")],
    )
    if group == 4:
        base["expected_refs"] = []
        base["expected_outcome"] = "refused"
    if group == 5:
        base["expected_value"] = 1500000.0
    base.update(kw)
    return Question(**base)


def test_nhom_4_khong_duoc_answered() -> None:
    with pytest.raises(ValueError, match="nhóm 4"):
        q(1, 4, expected_outcome="answered")


def test_cau_tra_loi_duoc_phai_co_ref() -> None:
    with pytest.raises(ValueError, match="expected_ref"):
        q(1, 1, expected_refs=[])


def test_nhom_5_phai_co_gia_tri_so() -> None:
    with pytest.raises(ValueError, match="expected_value"):
        q(1, 5, expected_value=None)


def test_doc_ghi_jsonl_va_bat_id_trung(tmp_path: Path) -> None:
    path = tmp_path / "questions.jsonl"
    write_questions(path, [q(1, 1), q(2, 2)])
    assert [x.id for x in load_questions(path)] == ["q1", "q2"]

    path.write_text(
        q(1, 1).model_dump_json() + "\n" + q(1, 2).model_dump_json() + "\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="id trùng"):
        load_questions(path)


def test_dong_loi_bao_dung_so_dong(tmp_path: Path) -> None:
    path = tmp_path / "questions.jsonl"
    path.write_text(q(1, 1).model_dump_json() + '\n\n{"id": "x"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match=r"questions.jsonl:3"):
        load_questions(path)


def test_chia_phan_tang_theo_nhom_va_tat_dinh() -> None:
    questions = [q(i, 1 + i % 5) for i in range(40)]  # 8 câu mỗi nhóm
    first = split_questions(questions, dev_ratio=0.25, seed=42)
    second = split_questions(questions, dev_ratio=0.25, seed=42)
    assert [x.split for x in first] == [x.split for x in second]
    assert [x.id for x in first] == [x.id for x in questions]  # giữ thứ tự

    dev_per_group = Counter(x.group for x in first if x.split == "dev")
    assert dev_per_group == {1: 2, 2: 2, 3: 2, 4: 2, 5: 2}


def test_nhom_it_cau_van_co_it_nhat_mot_cau_dev() -> None:
    questions = [q(1, 1), q(2, 1), q(3, 5)]
    out = split_questions(questions, dev_ratio=0.1)
    assert sum(1 for x in out if x.group == 1 and x.split == "dev") == 1
    assert [x.split for x in out if x.group == 5] == ["test"]  # một câu thì không tách


def test_cli_split_ghi_lai_file_va_in_bang(tmp_path: Path, capsys) -> None:
    path = tmp_path / "questions.jsonl"
    write_questions(path, [q(i, 1 + i % 5) for i in range(10)])
    assert main(["split", "--questions", str(path), "--dev-ratio", "0.3"]) == 0
    reloaded = load_questions(path)
    assert all(x.split in ("dev", "test") for x in reloaded)
    assert "nhóm | dev | test" in capsys.readouterr().out
    assert "tổng" in summarize(reloaded)
