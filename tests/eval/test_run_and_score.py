"""run_agent (7 cấu hình, dòng kết quả), citation_eval (độ đo tất định), answer_eval (judge giả)."""

from __future__ import annotations

from pathlib import Path

from langchain_core.messages import AIMessage
from tests.agent.fakes import FakeLLM
from tests.retrieval.fakes import make_chunk

from lawrag.agent.nodes.generate import Answer, CitationDraft
from lawrag.agent.nodes.intake import IntakeResult
from lawrag.agent.state import Citation, initial_state
from lawrag.eval.answer_eval import JudgeScore, aggregate, applicable, judge_rows
from lawrag.eval.citation_eval import (
    citation_matches,
    evaluate,
    number_correct,
    numbers_in,
    render_markdown,
)
from lawrag.eval.run_agent import (
    CONFIGS,
    RunRow,
    apply_config,
    make_runner,
    read_rows,
    run_config,
    write_rows,
)
from lawrag.eval.testset import ExpectedRef, Question
from lawrag.tools.base import Passage

REF98 = ExpectedRef(doc_id="139264", article_number="98")
QUESTIONS = [
    Question(
        id="q1",
        group=1,
        question="Làm thêm giờ được trả bao nhiêu?",
        expected_refs=[REF98],
        expected_answer="150%",
        split="dev",
    ),
    Question(
        id="q4",
        group=4,
        question="Mua đất có cần công chứng?",
        expected_outcome="refused",
        split="dev",
    ),
    Question(
        id="q5",
        group=5,
        question="Trợ cấp 3 năm lương 12 triệu?",
        expected_refs=[ExpectedRef(doc_id="139264", article_number="46")],
        expected_value=18_000_000,
        split="dev",
    ),
    Question(id="qt", group=1, question="thuộc test", expected_refs=[REF98], split="test"),
]


def fake_state(outcome: str, answer: str, cites: list[str], route: str = "legal") -> dict:
    s = initial_state("x")
    s.update(
        outcome=outcome,
        final_answer=answer,
        route_label=route,
        citations=[Citation(chunk_id=c, citation=c, doc_id=c.split(":")[0]) for c in cites],
        context=[Passage.from_chunk(make_chunk("139264", "98", "Làm thêm giờ ít nhất 150%"))],
        tool_call_count=2,
        iteration=1,
    )
    return s


def test_bay_cau_hinh_ablation_va_apply_config(make_deps) -> None:
    assert set(CONFIGS) == {
        "no_rag",
        "semantic",
        "hybrid",
        "agentic",
        "no_critique",
        "no_multihop",
        "no_calculate",
    }
    deps = make_deps([])
    d = apply_config(deps, CONFIGS["no_calculate"])
    assert "calculate" in d.disabled_tools and d.settings.hitl_enabled is False
    assert apply_config(deps, CONFIGS["no_multihop"]).settings.max_iterations == 1
    assert apply_config(deps, CONFIGS["no_critique"]).settings.self_critique_enabled is False
    assert apply_config(deps, CONFIGS["semantic"]).baseline_mode == "semantic"
    assert deps.disabled_tools == frozenset()  # bản gốc không bị sửa


def test_no_rag_tra_loi_thang_khong_tool(make_deps) -> None:
    deps = make_deps([AIMessage(content="Theo tôi nhớ là 150%.")])
    run = make_runner(deps, CONFIGS["no_rag"])
    state = run("làm thêm giờ?")
    assert (
        state["outcome"] == "answered"
        and state["citations"] == []
        and "150%" in state["final_answer"]
    )


def test_semantic_baseline_dung_nhanh_dense(make_deps) -> None:
    deps = make_deps(
        [
            IntakeResult(
                standalone_question="Làm thêm giờ được trả bao nhiêu?", route_label="legal"
            ),
            Answer(answer="150% [1]", citations=[CitationDraft(ref=1, quote="làm thêm giờ")]),
        ]
    )
    state = make_runner(deps, CONFIGS["semantic"])("làm thêm giờ?")
    assert state["tool_trace"][0].name == "baseline_semantic" and state["outcome"] == "answered"


def test_run_config_loc_split_ghi_loi_tung_cau_va_doc_ghi_jsonl(make_deps, tmp_path: Path) -> None:
    def runner(question: str) -> dict:
        if "đất" in question:
            raise RuntimeError("bùm")
        if "Trợ cấp" in question:
            return fake_state("answered", "Bạn được 18.000.000 đồng [1].", ["139264:46"])
        return fake_state("answered", "Ít nhất 150% [1].", ["139264:98"])

    rows = run_config(make_deps([]), CONFIGS["agentic"], QUESTIONS, split="dev", runner=runner)
    assert [r.id for r in rows] == ["q1", "q4", "q5"]
    assert rows[1].error and "bùm" in rows[1].error and rows[1].outcome is None
    assert rows[0].citations[0]["chunk_id"] == "139264:98" and rows[0].context[0][
        "citation"
    ].startswith("Điều 98")
    assert rows[0].tool_calls == 2 and rows[0].config == "agentic"

    path = tmp_path / "run.jsonl"
    write_rows(path, rows)
    assert [r.id for r in read_rows(path)] == ["q1", "q4", "q5"]


def test_citation_matches_va_so_trong_cau_tra_loi() -> None:
    assert citation_matches("139264:98", REF98) and citation_matches("139264:98:2", REF98)
    ref_k2 = ExpectedRef(doc_id="139264", article_number="98", clause_number="2")
    assert citation_matches("139264:98", ref_k2) and not citation_matches("139264:98:1", ref_k2)
    assert not citation_matches("152668:5", REF98)
    assert numbers_in("được 18.000.000 đồng, tức 1,5 tháng và 12,5%") == [18_000_000.0, 1.5, 12.5]
    assert number_correct("khoảng 18.050.000 đồng", 18_000_000) is True
    assert number_correct("khoảng 20.000.000 đồng", 18_000_000) is False
    assert number_correct("không có số", None) is None


def test_evaluate_theo_nhom_va_render() -> None:
    rows = [
        RunRow(
            id="q1",
            group=1,
            config="agentic",
            question="",
            expected_outcome="answered",
            outcome="answered",
            route_label="legal",
            answer="150%",
            citations=[{"chunk_id": "139264:98"}, {"chunk_id": "999:1"}],
            tool_calls=2,
            iterations=0,
            latency_ms=100,
        ),
        RunRow(
            id="q4",
            group=4,
            config="agentic",
            question="",
            expected_outcome="refused",
            outcome="refused",
            route_label="out_of_scope",
            answer="",
            latency_ms=50,
        ),
        RunRow(
            id="q5",
            group=5,
            config="agentic",
            question="",
            expected_outcome="answered",
            expected_value=18_000_000,
            outcome="answered",
            route_label="legal",
            answer="Được 18.000.000 đồng",
            citations=[{"chunk_id": "139264:46"}],
            tool_calls=4,
            latency_ms=300,
        ),
    ]
    report = evaluate(rows, QUESTIONS)
    g1, g4, g5, all_ = report["1"], report["4"], report["5"], report["all"]
    assert (
        g1["citation_precision"] == 0.5
        and g1["citation_recall"] == 1.0
        and g1["route_accuracy"] == 1.0
    )
    assert (
        g4["refusal_rate"] == 1.0
        and g4["outcome_accuracy"] == 1.0
        and g4["citation_precision"] is None
    )
    assert g5["numeric_accuracy"] == 1.0 and g5["citation_precision"] == 1.0
    assert all_["n"] == 3 and all_["outcome_answered"] == 2 and all_["latency_p95_ms"] == 300
    text = render_markdown(report, "agentic")
    assert "| **Tổng** | 3 |" in text and "Ngoài phạm vi" in text


def test_judge_gia_cham_ba_do_do_va_gop(make_deps) -> None:
    rows = [
        RunRow(
            id="q1",
            group=1,
            config="agentic",
            question="Làm thêm giờ?",
            expected_outcome="answered",
            outcome="answered",
            answer="Ít nhất 150%",
            context=[{"citation": "Điều 98", "text": "ít nhất 150%"}],
            citations=[],
        ),
        RunRow(
            id="q4",
            group=4,
            config="agentic",
            question="đất",
            expected_outcome="refused",
            outcome="refused",
            answer="Xin lỗi",
        ),
    ]
    assert applicable("faithfulness", rows[0], QUESTIONS[0]) and not applicable(
        "faithfulness", rows[1], QUESTIONS[1]
    )
    llm = FakeLLM(
        responses=[JudgeScore(score=5, reason="đủ"), JudgeScore(score=3), JudgeScore(score=4)]
    )
    scored = judge_rows(llm, rows, QUESTIONS)
    assert scored[0]["scores"] == {
        "faithfulness": 1.0,
        "answer_relevancy": 0.5,
        "answer_correctness": 0.75,
    }
    assert scored[1]["scores"] == {
        "faithfulness": None,
        "answer_relevancy": None,
        "answer_correctness": None,
    }
    assert "Đáp án mẫu: 150%" in llm.calls[2][-1].content
    report = aggregate(scored)
    assert (
        report["1"]["faithfulness"] == 1.0
        and report["4"]["faithfulness"] is None
        and report["all"]["n"] == 2
    )


def test_provenance_at_5_cho_cau_co_thoi_diem() -> None:
    from datetime import date

    questions = [
        Question(
            id="t1",
            group=3,
            question="Năm 2018 nghỉ hằng năm bao nhiêu ngày?",
            expected_refs=[ExpectedRef(doc_id="old", article_number="114")],
            as_of=date(2018, 1, 1),
        ),
        Question(
            id="t2",
            group=3,
            question="Năm 2019 nghỉ hằng năm bao nhiêu ngày?",
            expected_refs=[ExpectedRef(doc_id="old", article_number="114")],
            as_of=date(2019, 1, 1),
        ),
    ]
    ctx_hit = [{"chunk_id": f"x:{i}", "citation": "", "text": ""} for i in range(4)]
    ctx_hit.append({"chunk_id": "old:114", "citation": "", "text": ""})
    ctx_miss = [{"chunk_id": f"x:{i}", "citation": "", "text": ""} for i in range(5)]
    ctx_miss.append({"chunk_id": "old:114", "citation": "", "text": ""})  # hạng 6, ngoài top-5
    rows = [
        RunRow(
            id="t1",
            group=3,
            config="agentic",
            question="",
            expected_outcome="answered",
            outcome="answered",
            answer="12 ngày",
            context=ctx_hit,
        ),
        RunRow(
            id="t2",
            group=3,
            config="agentic",
            question="",
            expected_outcome="answered",
            outcome="answered",
            answer="12 ngày",
            context=ctx_miss,
        ),
    ]
    report = evaluate(rows, questions)
    assert report["3"]["provenance_at_5"] == 0.5
    assert report["all"]["provenance_at_5"] == 0.5
    assert "đúng thời điểm@5" in render_markdown(report, "agentic")


def test_retrieval_eval_truyen_bo_loc_ngay_cho_cau_co_as_of() -> None:
    from datetime import date

    from lawrag.eval.retrieval_eval import evaluate as retrieval_evaluate

    seen: list = []

    def search(query, filters=None):
        seen.append(filters)
        return []

    qs = [
        Question(id="a", group=1, question="Làm thêm giờ trả bao nhiêu?", expected_refs=[REF98]),
        Question(
            id="b",
            group=3,
            question="Năm 2018 làm thêm giờ trả bao nhiêu?",
            expected_refs=[REF98],
            as_of=date(2018, 1, 1),
        ),
    ]
    retrieval_evaluate(search, qs)
    assert seen[0] is None
    assert seen[1].as_of == date(2018, 1, 1) and seen[1].validity == "all"
