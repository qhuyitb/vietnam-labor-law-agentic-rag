"""Test offline cho đo lặp trên tập câu cân bằng (eval/repeats.py, deviation #96)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest
from tests.eval.test_citation_eval import question, run_row

from lawrag.eval.cv import default_questions
from lawrag.eval.repeats import render
from lawrag.eval.testset import GoldRef, NumericAnswer, read_questions

QUESTIONS = {f"q4-{i:02d}": question(f"q4-{i:02d}", 4, has_basis=False) for i in range(1, 5)}


def run(correct: int) -> list:
    """Lượt có `correct` câu đầu đúng (câu không căn cứ: không trả lời là đúng)."""
    return [
        run_row(q, outcome="no_basis" if n < correct else "answered")
        for n, q in enumerate(QUESTIONS.values())
    ]


def test_trung_binh_do_lech_chuan_va_so_cap() -> None:
    report = render({"agent": [run(4), run(2)], "cs": [run(1)]}, QUESTIONS)
    assert "| agent | – | 2 | 75.0 ± 35.4 |" in report
    assert "| cs | – | 1 | 25.0 |" in report
    assert "| agent | 4/4, 2/4 |" in report
    assert "| cs | 1 | 3 / 0 / 1 | 0.250 |" in report


def test_luot_thieu_cau_thi_bao_loi() -> None:
    with pytest.raises(ValueError, match="thiếu 1 câu: q4-04"):
        render({"agent": [run(4)[:3]]}, QUESTIONS)


def test_nhan_trong_run_khac_testset_thi_bao_loi() -> None:
    """Câu viết lại giữ id: run cũ mang nhãn cũ thì không được chấm theo nhãn mới."""
    old = question("q4-02", 4, gold=[GoldRef(doc_num="45/2019/QH14", article="98", clause="1")])
    rows = run(4)
    rows[1] = run_row(old, outcome="no_basis")
    with pytest.raises(ValueError, match="1 câu có nhãn trong run khác testset.*q4-02"):
        render({"agent": [rows]}, QUESTIONS)


GOLD2 = [
    GoldRef(doc_num="45/2019/QH14", article="98", clause=None),
    GoldRef(doc_num="45/2019/QH14", article="113", clause=None),
]


def cite(article: str) -> dict:
    return {"passage_id": f"139264:{article}", "doc_num": "45/2019/QH14", "article_number": article}


def agent_row(q, *, articles: list[str], grades: list[str], rounds: int = 0, **config) -> object:
    """Dòng của graph agent: trích dẫn các Điều `articles`, mỗi vòng truy xuất một mức grade."""
    row = run_row(q, citations=[cite(a) for a in articles], route_label="retrieve")
    return row.model_copy(
        update={
            "grade_log": [{"retrieval_eval": g} for g in grades],
            "critique": {"grounded": "full", "complete": True},
            "critique_rounds": rounds,
            "config": {"graph": "agent", **config},
        }
    )


def test_bang_theo_node_crag_selfrag_du_can_cu_va_thanh_phan() -> None:
    qs = {f"q2-0{i}": question(f"q2-0{i}", 2, gold=GOLD2) for i in range(1, 4)}
    agent = [
        # vòng đầu ambiguous, truy xuất lại, cuối cùng đủ hai căn cứ: CRAG cứu được
        agent_row(qs["q2-01"], articles=["98", "113"], grades=["ambiguous", "correct"]),
        # vòng đầu incorrect, truy xuất lại nhưng vẫn không trúng nhãn nào; Self-RAG sinh lại
        agent_row(qs["q2-02"], articles=["5"], grades=["incorrect", "ambiguous"], rounds=1),
        # vòng đầu đúng, không tính vào CRAG; trúng một nhãn nên đúng nhưng chưa đủ căn cứ
        agent_row(qs["q2-03"], articles=["98"], grades=["correct"]),
    ]
    no_crag = [agent_row(q, articles=["98"], grades=[], crag_enabled=False) for q in qs.values()]
    baseline = [
        run_row(q, citations=[cite("98"), cite("113")]).model_copy(
            update={"config": {"graph": "baseline"}}
        )
        for q in qs.values()
    ]
    report = render({"agent": [agent], "bỏ crag": [no_crag], "rag": [baseline]}, qs)
    node = report.split("## Theo node")[1].split("## Độ đo khác")[0]
    # cột: đúng tổng hợp | đủ căn cứ nhóm 2, 3, 5 | mọi câu nhiều nhãn | route | CRAG | Self-RAG
    assert (
        "| agent | Agent: Adaptive + CRAG + Self-RAG + calculate | 66.7 | 33.3 | – | – | 33.3 "
        "| 100.0 | 50.0 (1/2) | 0.0 (0/1) |"
    ) in node
    assert "| bỏ crag | Agent bỏ CRAG | 100.0 | 0.0 | – | – | 0.0 | 100.0 | – | 0 câu |" in node
    assert (
        "| rag | RAG truyền thống: hybrid + rerank, một lần | 100.0 | 100.0 | – | – | 100.0 "
        "| – | – | – |"
    ) in node
    assert "agent 2 câu vòng đầu chưa đúng, 2 câu truy xuất lại" in node
    # đủ căn cứ và route chỉ ở bảng theo node, không lặp ở bảng độ đo khác
    assert "đủ căn cứ" not in report.split("## Độ đo khác")[1]


def test_cau_ngoai_pham_vi_khong_tra_loi_la_dung_voi_moi_cau_hinh() -> None:
    """Bản cơ sở không có route nên không ra `refused`; không trả lời câu ngoài phạm vi vẫn đúng."""
    qs = {"q4-09": question("q4-09", 4, has_basis=False, expected_route="refuse")}
    report = render(
        {
            "agent": [[run_row(qs["q4-09"], outcome="refused")]],
            "rag": [[run_row(qs["q4-09"], outcome="no_basis")]],
        },
        qs,
    )
    assert "| rag | – | 1 | 100.0 |" in report


def test_so_dung_can_xem_tay_khi_neu_hai_gia_tri_cung_don_vi() -> None:
    q = question(
        "q5-01",
        5,
        gold=[GoldRef(doc_num="45/2019/QH14", article="98", clause=None)],
        numeric_answer=NumericAnswer(value=12_000_000, unit="đồng"),
    )
    row = run_row(
        q,
        citations=[cite("98")],
        final_answer="Lương 6.000.000 đồng/tháng, được trả 12.000.000 đồng.",
    )
    report = render({"agent": [[row]]}, {"q5-01": q})
    assert "cần xem tay: agent: q5-01." in report


def test_tap_can_bang_dung_co_va_khong_trung() -> None:
    root = Path(__file__).parents[2]
    split = json.loads((root / "data/testset/balanced_split.json").read_text(encoding="utf-8"))
    group = {q.id: q.group for f in default_questions() for q in read_questions(root / f)}
    assert Counter(group[i] for i in split["dev"]) == dict.fromkeys(range(1, 6), 25)
    assert Counter(group[i] for i in split["test"]) == dict.fromkeys(range(1, 6), 30)
    assert not set(split["dev"]) & set(split["test"])
