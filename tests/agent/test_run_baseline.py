"""CLI chạy bản cơ sở trên câu dev."""

from __future__ import annotations

import contextlib
import json
import threading
import time

import httpx
import psycopg
import pytest
from openai import APIConnectionError, APITimeoutError
from tests.agent.fakes import (
    DONE,
    ScriptedChat,
    answer_json,
    critique_json,
    grade_json,
    intake_json,
    make_retriever,
    search,
    settings,
)
from tests.retrieval.fakes import make_chunk

from lawrag.agent.deps import AgentDeps
from lawrag.agent.run_baseline import (
    _print_table,
    gold_hit,
    main,
    percentile,
    record,
    select_questions,
    submit_order,
)
from lawrag.agent.state import Citation, new_state
from lawrag.eval.testset import Question
from lawrag.tools.base import Passage

CHUNK = make_chunk("139264", "98", "Vào ngày thường, ít nhất bằng 150%.", doc_num="45/2019/QH14")


def q(qid, split="dev", route="retrieve", group=1, gold=None) -> Question:
    return Question(
        id=qid,
        group=group,
        question="Làm thêm giờ ngày thường trả bao nhiêu?",
        gold=gold if gold is not None else [{"doc_num": "45/2019/QH14", "article": "98"}],
        expected_route=route,
        split=split,
        snapshot_date="2026-10-01",
        drafted_by="t",
        has_basis=route == "retrieve",
    )


def write(tmp_path, questions):
    path = tmp_path / "q.jsonl"
    path.write_text("\n".join(x.model_dump_json() for x in questions), encoding="utf-8")
    return path


def test_select_questions_loc_split_route_limit_ids() -> None:
    qs = [
        q("q1-01"),
        q("q1-02", split="test"),
        q("q4-01", route="refuse", group=4, gold=[]),
        q("q1-03"),
    ]
    assert [x.id for x in select_questions(qs, split="dev", limit=10, ids=None)] == [
        "q1-01",
        "q1-03",
    ]
    assert [x.id for x in select_questions(qs, split="dev", limit=1, ids=None)] == ["q1-01"]
    assert [x.id for x in select_questions(qs, split="dev", limit=10, ids={"q1-03"})] == ["q1-03"]


def test_gold_hit_so_so_hieu_va_dieu() -> None:
    hit = Citation(
        passage_id="139264:98",
        doc_id="139264",
        doc_num="45/2019/QH14",
        article_number="98",
        quote="x",
    )
    miss = hit.model_copy(update={"article_number": "99"})
    assert gold_hit(q("q1-01"), [hit], []) and not gold_hit(q("q1-01"), [miss], [])


def test_gold_hit_tra_so_hieu_tu_context_khi_chua_verify() -> None:
    from lawrag.tools.base import Passage

    unchecked = Citation(passage_id="139264:98", doc_id="139264", article_number="98", quote="x")
    assert gold_hit(q("q1-01"), [unchecked], [Passage.from_chunk(CHUNK)])


def test_main_split_file_lay_id_tu_file_chia_tren_nhieu_file_cau_hoi(tmp_path) -> None:
    """Câu ghi split=dev trong jsonl nhưng thuộc test của file chia vẫn được chạy."""
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    a = write(tmp_path / "a", [q("q1-01"), q("q1-02")])
    b = write(tmp_path / "b", [q("q3-101", group=3)])
    split = tmp_path / "split.json"
    split.write_text(json.dumps({"dev": ["q1-02"], "test": ["q1-01", "q3-101"]}), encoding="utf-8")
    llm = ScriptedChat(
        replies=[answer_json("Ít nhất 150%.", [("139264:98", "ít nhất bằng 150%")])] * 2
    )
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=llm)
    out = tmp_path / "out.jsonl"
    args = ["--file", str(a), str(b), "--split", "test", "--split-file", str(split), "--limit", "0"]
    code = main([*args, "--out", str(out), "--no-checkpoint"], deps=d)
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert code == 0 and sorted(r["id"] for r in rows) == ["q1-01", "q3-101"]


def test_main_split_file_thieu_id_hoac_trung_id_thi_tra_1(tmp_path, capsys) -> None:
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=ScriptedChat())
    path = write(tmp_path, [q("q1-01")])
    split = tmp_path / "split.json"
    split.write_text(json.dumps({"dev": [], "test": ["q1-01", "q9-99"]}), encoding="utf-8")
    base = ["--split", "test", "--no-checkpoint", "--out", str(tmp_path / "o.jsonl")]
    assert main(["--file", str(path), "--split-file", str(split), *base], deps=d) == 1
    assert "1 id trong" in capsys.readouterr().err
    assert main(["--file", str(path), str(path), *base], deps=d) == 1
    assert "id trùng giữa các file: q1-01" in capsys.readouterr().err


def test_main_khong_co_cau_nao_khop_thi_tra_1_khong_tao_file(tmp_path, capsys) -> None:
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=ScriptedChat())
    out = tmp_path / "out.jsonl"
    code = main(
        [
            "--file",
            str(write(tmp_path, [q("q1-01")])),
            "--split",
            "test",
            "--out",
            str(out),
            "--no-checkpoint",
        ],
        deps=d,
    )
    assert code == 1 and not out.exists()
    assert "không có câu nào khớp --split/--ids" in capsys.readouterr().err


def test_main_postgres_tat_thi_tra_2(tmp_path, monkeypatch, capsys) -> None:
    @contextlib.contextmanager
    def down(_settings):
        raise psycopg.OperationalError("refused")
        yield

    monkeypatch.setattr("lawrag.agent.run_baseline.postgres_checkpointer", down)
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=ScriptedChat())
    out = tmp_path / "out.jsonl"
    code = main(["--file", str(write(tmp_path, [q("q1-01")])), "--out", str(out)], deps=d)
    assert code == 2
    assert "không kết nối được PostgreSQL" in capsys.readouterr().err


def test_main_ghi_jsonl_va_loi_mot_cau_khong_dung(tmp_path) -> None:
    # Câu thứ hai hết câu trả lời viết sẵn nên LLM ném lỗi (JSON hỏng thì generate đã tự xử lý)
    llm = ScriptedChat(replies=[answer_json("Ít nhất 150%.", [("139264:98", "ít nhất bằng 150%")])])
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=llm)
    out = tmp_path / "out.jsonl"
    code = main(
        [
            "--file",
            str(write(tmp_path, [q("q1-01"), q("q1-02")])),
            "--out",
            str(out),
            "--no-checkpoint",
        ],
        deps=d,
    )
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert code == 0 and [r["id"] for r in rows] == ["q1-01", "q1-02"]
    assert rows[0]["outcome"] == "answered" and rows[0]["error"] is None
    assert rows[1]["error"] and rows[1]["outcome"] is None
    assert rows[0]["config"]["verify"] is False
    assert rows[0]["config"]["cache_enabled"] is False
    assert rows[0]["citations_in_context"] == 1


class DownChat(ScriptedChat):
    def with_structured_output(self, schema, **kwargs):  # noqa: ANN001
        raise APIConnectionError(request=httpx.Request("POST", "http://x"))


def test_main_llm_tat_thi_dung_ngay(tmp_path) -> None:
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=DownChat())
    out = tmp_path / "out.jsonl"
    code = main(
        [
            "--file",
            str(write(tmp_path, [q("q1-01"), q("q1-02")])),
            "--out",
            str(out),
            "--no-checkpoint",
        ],
        deps=d,
    )
    assert code == 2
    assert out.read_text(encoding="utf-8").splitlines() == []


class SlowChat(ScriptedChat):
    def with_structured_output(self, schema, **kwargs):  # noqa: ANN001
        raise APITimeoutError(request=httpx.Request("POST", "http://x"))


def test_main_timeout_la_loi_cua_tung_cau(tmp_path) -> None:
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=SlowChat())
    out = tmp_path / "out.jsonl"
    code = main(
        [
            "--file",
            str(write(tmp_path, [q("q1-01"), q("q1-02")])),
            "--out",
            str(out),
            "--no-checkpoint",
        ],
        deps=d,
    )
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert code == 0 and len(rows) == 2
    assert all("APITimeoutError" in r["error"] for r in rows)


def test_record_luu_nguyen_van_ngu_canh_va_dap_an_so() -> None:
    from lawrag.agent.run_baseline import record
    from lawrag.agent.state import new_state
    from lawrag.tools.base import Passage

    long_chunk = CHUNK.model_copy(update={"text": "x" * 2000})
    state = new_state("q")
    state["context"] = [Passage.from_chunk(long_chunk)]
    question = Question(
        id="q5-01",
        group=5,
        question="Thử việc tối đa bao nhiêu ngày?",
        gold=[{"doc_num": "45/2019/QH14", "article": "25"}],
        numeric_answer={"value": 60, "unit": "ngày"},
        split="dev",
        snapshot_date="2026-10-01",
        drafted_by="t",
    )
    row = record(question, state, latency_s=1.0, error=None, config={})
    assert len(row["context"][0]["text"]) == 1500
    assert row["context"][0]["doc_num"] == "45/2019/QH14"
    assert row["numeric_answer"] == {"value": 60.0, "unit": "ngày"}
    assert row["has_basis"] is None
    state["has_basis"] = False
    assert record(question, state, latency_s=1.0, error=None, config={})["has_basis"] is False
    assert record(q("q1-01"), state, latency_s=1.0, error=None, config={})["numeric_answer"] is None


def test_main_graph_agent_ghi_cau_hinh_va_as_of(tmp_path) -> None:
    llm = ScriptedChat(
        replies=[
            intake_json("Làm thêm giờ ngày thường trả bao nhiêu?"),
            answer_json("Ít nhất 150%.", [("139264:98", "ít nhất bằng 150%")]),
        ]
    )
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=llm)
    out = tmp_path / "out.jsonl"
    code = main(
        [
            "--graph",
            "agent",
            "--file",
            str(write(tmp_path, [q("q1-01")])),
            "--out",
            str(out),
            "--no-checkpoint",
        ],
        deps=d,
    )
    row = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert code == 0 and row["config"]["graph"] == "agent" and row["config"]["verify"] is True
    assert "as_of" in row and row["as_of"] is None
    assert row["validity_notes"] == {}
    assert row["config"]["max_unproductive_calls"] == 2
    assert row["config"]["max_metadata_calls_per_run"] == 2
    # Đính chính 26/10: jsonl phải tự ghi nhiệt độ, seed, max_tokens và index đã dùng
    config = row["config"]
    assert config["llm_temperature"] == d.settings.llm_temperature
    assert config["llm_seed"] == d.settings.llm_seed
    assert config["llm_max_tokens"] == d.settings.llm_max_tokens
    assert "index_id" in config
    assert isinstance(row["grade_log"], list)


def _run_agent_config(tmp_path, extra: list[str]) -> dict:
    llm = ScriptedChat(
        replies=[
            intake_json("Làm thêm giờ ngày thường trả bao nhiêu?"),
            answer_json("Ít nhất 150%.", [("139264:98", "ít nhất bằng 150%")]),
        ]
    )
    d = AgentDeps(
        settings=settings(),
        retriever=make_retriever([CHUNK]),
        llm=llm,
        disabled_doc_ids=lambda: frozenset({"139264", "183939"}),
    )
    out = tmp_path / "out.jsonl"
    args = ["--graph", "agent", "--file", str(write(tmp_path, [q("q1-01")]))]
    assert main([*args, "--out", str(out), "--no-checkpoint", *extra], deps=d) == 0
    return json.loads(out.read_text(encoding="utf-8").splitlines()[0])


def test_main_mac_dinh_bo_qua_van_ban_ngung_su_dung(tmp_path) -> None:
    """Review #132 B5: thao tác "ngừng sử dụng" trên trang quản trị không được lặng lẽ đổi số đo."""
    row = _run_agent_config(tmp_path, [])
    assert row["config"]["disabled_docs_enabled"] is False
    assert row["config"]["disabled_doc_ids"] == []
    # 139264 nằm trong danh sách ngừng dùng nhưng lượt đo vẫn giữ và trích được nó
    assert not any("ngừng sử dụng" in w for w in row.get("warnings") or [])


def test_main_disabled_docs_ghi_danh_sach_dang_ap(tmp_path) -> None:
    row = _run_agent_config(tmp_path, ["--disabled-docs"])
    assert row["config"]["disabled_docs_enabled"] is True
    assert row["config"]["disabled_doc_ids"] == ["139264", "183939"]


def test_select_questions_graph_agent_lay_ca_cau_refuse() -> None:
    qs = [q("q1-01"), q("q4-01", route="refuse", group=4, gold=[])]
    assert [x.id for x in select_questions(qs, split="dev", limit=0, ids=None)] == ["q1-01"]
    assert [
        x.id for x in select_questions(qs, split="dev", limit=0, ids=None, include_refuse=True)
    ] == ["q1-01", "q4-01"]


def test_select_questions_limit_chi_ap_len_cau_truy_xuat() -> None:
    qs = [
        q("q4-01", route="refuse", group=4, gold=[]),
        q("q1-01"),
        q("q1-02"),
        q("q4-02", route="refuse", group=4, gold=[]),
        q("q4-03", route="refuse", group=4, gold=[], split="test"),
    ]
    chosen = select_questions(qs, split="dev", limit=1, ids=None, include_refuse=True)
    assert [x.id for x in chosen] == ["q1-01", "q4-01", "q4-02"]
    chosen = select_questions(qs, split="dev", limit=1, ids={"q1-02", "q4-02"}, include_refuse=True)
    assert [x.id for x in chosen] == ["q1-02", "q4-02"]


def test_main_graph_agent_ghi_route_va_in_do_do(tmp_path, capsys) -> None:
    refuse = Question(
        id="q4-01",
        group=4,
        question="Thủ tục ly hôn thế nào?",
        gold=[],
        expected_route="refuse",
        split="dev",
        snapshot_date="2026-10-01",
        drafted_by="t",
        has_basis=False,
    )
    two = q(
        "q2-01",
        group=2,
        gold=[
            {"doc_num": "45/2019/QH14", "article": "98"},
            {"doc_num": "45/2019/QH14", "article": "107"},
        ],
    )
    llm = ScriptedChat(
        replies=[
            intake_json(
                "Làm thêm giờ ngày thường trả bao nhiêu?",
                sub_questions=["Mức trả làm thêm ngày thường?", "Cách tính đơn giá?"],
            ),
            search("Mức trả làm thêm ngày thường?"),
            DONE,
            search("Cách tính đơn giá?", call_id="s2"),
            DONE,
            grade_json("correct"),
            answer_json("Ít nhất 150%.", [("139264:98", "ít nhất bằng 150%")]),
            critique_json(),
            intake_json("Thủ tục ly hôn?", "refuse", refuse_kind="out_of_scope"),
        ]
    )
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=llm)
    out = tmp_path / "out.jsonl"
    code = main(
        [
            "--graph",
            "agent",
            "--file",
            str(write(tmp_path, [two, refuse])),
            "--out",
            str(out),
            "--no-checkpoint",
            "--limit",
            "0",
        ],
        deps=d,
    )
    rows = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert code == 0 and [r["id"] for r in rows] == ["q2-01", "q4-01"]
    assert rows[0]["route_label"] == "retrieve" and len(rows[0]["sub_questions"]) == 2
    assert rows[1]["outcome"] == "refused" and rows[1]["refuse_kind"] == "out_of_scope"
    assert rows[1]["expected_route"] == "refuse"
    printed = capsys.readouterr().out
    assert "route đúng: 2/2" in printed
    assert "nhóm 2 có ≥ 2 câu con: 1/1" in printed
    assert "tổng 2 câu: answered 1, gold_hit 1" in printed
    assert "refused 1/1" in printed
    # Đoạn được lượt tìm câu độc lập lấy về trước các câu con (query_index 0)
    assert [c["query_index"] for c in rows[0]["context"]] == [0]
    assert rows[1]["context"] == []
    assert "đoạn từ câu con trong ngữ cảnh: 0/1" in printed
    assert rows[0]["tool_call_count"] == 3 and rows[0]["retrieval_eval"] == "correct"
    assert [t["name"] for t in rows[0]["tool_trace"]] == ["search_legal"] * 3
    assert rows[0]["config"]["hitl_enabled"] is False
    assert "lượt tool/câu: trung bình 3.0, p95 3, tối đa 3" in printed
    assert "grade_context lần cuối: correct 1; bỏ qua LLM 0/1" in printed
    # Thời gian theo node: câu truy xuất qua đủ chuỗi node, lượt LLM gán đúng node
    timing = rows[0]["timing"]
    assert {"intake", "agent_retrieve", "rerank", "generate", "self_critique"} <= set(timing)
    # structured output của ScriptedChat bỏ qua callback nên chỉ đếm được lượt ReAct ở đây
    assert timing["agent_retrieve"]["llm_calls"] == 4 and timing["rerank"]["llm_calls"] == 0
    assert "agent_retrieve" not in rows[1]["timing"]  # câu từ chối dừng sau intake
    assert "thời gian theo node (2 câu" in printed


def test_record_graph_agent_ghi_query_index_cua_tung_doan() -> None:
    a = Passage.from_chunk(make_chunk("1", "10", "Đoạn A", doc_num="1/2020/NĐ-CP"))
    b = Passage.from_chunk(make_chunk("2", "20", "Đoạn B", doc_num="2/2020/NĐ-CP"))
    c = Passage.from_chunk(make_chunk("3", "30", "Đoạn C", doc_num="3/2020/NĐ-CP"))
    state = new_state("q")
    state.update({"context": [a, b, c], "passage_query": {"1:10": 0, "2:20": 2}})
    row = record(q("q1-01"), state, latency_s=1.0, error=None, config={"graph": "agent"})
    assert [x["query_index"] for x in row["context"]] == [0, 2, None]
    base = record(q("q1-01"), state, latency_s=1.0, error=None, config={"graph": "baseline"})
    assert all("query_index" not in x for x in base["context"])


def test_bang_dem_doan_tu_cau_con(capsys) -> None:
    def row(rid, indexes):
        return {
            "id": rid,
            "group": 1,
            "outcome": "answered",
            "citations": [],
            "rejected_citations": [],
            "gold_hit": False,
            "latency_s": 1.0,
            "expected_route": "retrieve",
            "route_label": "retrieve",
            "sub_questions": [],
            "context": [{"query_index": i} for i in indexes],
        }

    _print_table([row("q1-01", [0, 1, None]), row("q1-02", [2, 0])])
    assert "đoạn từ câu con trong ngữ cảnh: 2/5" in capsys.readouterr().out


def test_bang_tinh_ca_cau_ky_vong_hoi_lai(capsys) -> None:
    # Bộ `--hitl` chỉ có câu `expected_route = clarify`; trước đây bảng ra "answered 0, gold_hit 0"
    rows = [
        {
            "id": rid,
            "group": 1,
            "outcome": outcome,
            "citations": [],
            "rejected_citations": [],
            "gold_hit": hit,
            "latency_s": 1.0,
            "expected_route": route,
            "route_label": "retrieve",
            "sub_questions": [],
            "context": [],
        }
        for rid, outcome, hit, route in [
            ("h1-01", "answered", True, "clarify"),
            ("h1-02", "no_basis", False, "clarify"),
            ("q4-01", "refused", False, "refuse"),
        ]
    ]
    _print_table(rows)
    assert "tổng 3 câu: answered 1, gold_hit 1" in capsys.readouterr().out


def test_record_ban_co_so_khong_co_truong_route() -> None:
    row = record(
        q("q1-01"), new_state("q"), latency_s=1.0, error=None, config={"graph": "baseline"}
    )
    assert "route_label" not in row and "expected_route" not in row


def test_percentile_nearest_rank() -> None:
    assert percentile([], 95) == 0
    assert percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 95) == 10
    assert percentile([3, 1, 2], 50) == 2


def test_select_questions_never_picks_abbreviation_variants_from_the_testset_file(tmp_path):
    from datetime import date

    from lawrag.agent.run_baseline import select_questions
    from lawrag.eval.testset import GoldRef, Question, read_questions, write_questions

    base = Question(
        id="q1-16",
        group=1,
        question="Câu hỏi kiểm thử offline có đủ độ dài?",
        gold=[GoldRef(doc_num="45/2019/QH14", article="114")],
        split="dev",
        snapshot_date=date(2026, 10, 1),
        drafted_by="test",
    )
    variant = base.model_copy(update={"id": "q1-16v", "variant_of": "q1-16"})
    path = tmp_path / "questions.jsonl"
    write_questions(path, [base, variant])

    chosen = select_questions(read_questions(path), split="dev", limit=0, ids=None)

    assert [q.id for q in chosen] == ["q1-16"]


def test_index_cu_khong_co_eff_to_inferred_thi_khong_do() -> None:
    from lawrag.agent.run_baseline import index_problem

    assert index_problem(32729, 0) is not None and "eff_to_inferred" in index_problem(32729, 0)
    assert index_problem(0, 0) is not None
    assert index_problem(32729, 1500) is None


class _ScriptedGraph:
    """Graph giả: trả lần lượt các state đã định, ghi lại đầu vào của mỗi lần invoke."""

    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.inputs = []

    def invoke(self, value, config):
        self.inputs.append(value)
        return self.outputs.pop(0)


def _hitl_question():
    from datetime import date

    from lawrag.eval.testset import GoldRef, Question

    return Question(
        id="h1-01",
        group=1,
        question="Mức lương tối thiểu vùng tôi được hưởng là bao nhiêu?",
        gold=[GoldRef(doc_num="293/2025/NĐ-CP", article="3")],
        expected_route="clarify",
        missing_detail=["vùng"],
        clarify_reply="Tôi làm ở Hà Nội",
        split="test",
        snapshot_date=date(2026, 1, 1),
        drafted_by="test",
    )


def test_hitl_tra_loi_khi_graph_dung_o_ask_user():
    from types import SimpleNamespace

    from langgraph.types import Command

    from lawrag.agent.run_baseline import run_with_reply

    paused = {
        "__interrupt__": [SimpleNamespace(value={"type": "clarify", "question": "Vùng nào?"})]
    }
    graph = _ScriptedGraph([paused, {"outcome": "answered", "final_answer": "4.960.000 đồng"}])
    state, info = run_with_reply(
        graph, _hitl_question(), thread_id="t", callbacks=[], tags=[], session_id="s"
    )
    assert info == {
        "asked": True,
        "stage": "grade",
        "question": "Vùng nào?",
        "reply": "Tôi làm ở Hà Nội",
    }
    assert isinstance(graph.inputs[1], Command) and graph.inputs[1].resume == "Tôi làm ở Hà Nội"
    assert state["outcome"] == "answered"


def test_hitl_tra_loi_khi_intake_hoi_lai_va_khi_khong_hoi_lai():
    from lawrag.agent.run_baseline import run_with_reply

    graph = _ScriptedGraph(
        [
            {"outcome": "clarify", "final_answer": "Bạn làm ở tỉnh nào?"},
            {"outcome": "answered", "final_answer": "..."},
        ]
    )
    state, info = run_with_reply(
        graph, _hitl_question(), thread_id="t", callbacks=[], tags=[], session_id="s"
    )
    assert info["stage"] == "intake" and info["question"] == "Bạn làm ở tỉnh nào?"
    assert graph.inputs[1]["question"] == "Tôi làm ở Hà Nội"  # lượt mới trên cùng thread
    graph = _ScriptedGraph([{"outcome": "answered", "final_answer": "..."}])
    _, info = run_with_reply(
        graph, _hitl_question(), thread_id="t", callbacks=[], tags=[], session_id="s"
    )
    assert info["asked"] is False and len(graph.inputs) == 1


class SameReplyChat(ScriptedChat):
    """Luôn trả cùng một câu viết sẵn, an toàn khi nhiều luồng gọi (thứ tự không quan trọng)."""

    def _next(self, messages):  # noqa: ANN001
        return self.replies[0]


def test_main_workers_chay_song_song_ghi_du_cau_va_cau_hinh(tmp_path, capsys) -> None:
    llm = SameReplyChat(
        replies=[answer_json("Ít nhất 150%.", [("139264:98", "ít nhất bằng 150%")])]
    )
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=llm)
    out = tmp_path / "out.jsonl"
    ids = [f"q1-0{i}" for i in range(1, 6)]
    code = main(
        [
            "--file",
            str(write(tmp_path, [q(i) for i in ids])),
            "--out",
            str(out),
            "--no-checkpoint",
            "--workers",
            "3",
        ],
        deps=d,
    )
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert code == 0 and sorted(r["id"] for r in rows) == ids
    assert all(r["outcome"] == "answered" and r["config"]["workers"] == 3 for r in rows)
    # Bảng in theo thứ tự câu hỏi dù jsonl ghi theo thứ tự xong trước
    printed = [
        line.split()[0] for line in capsys.readouterr().out.splitlines() if line[:3] == "q1-"
    ]
    assert printed == ids


def test_main_workers_llm_tat_thi_dung(tmp_path) -> None:
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=DownChat())
    out = tmp_path / "out.jsonl"
    code = main(
        [
            "--file",
            str(write(tmp_path, [q("q1-01"), q("q1-02"), q("q1-03")])),
            "--out",
            str(out),
            "--no-checkpoint",
            "--workers",
            "2",
        ],
        deps=d,
    )
    assert code == 2


_FAILED = threading.Event()


class DownForOneChat(SameReplyChat):
    """Mất kết nối LLM chỉ ở câu hỏi có `marker`. Các câu khác chờ câu đó lỗi rồi mới trả lời, để
    vòng `as_completed` gặp lỗi trước khi chúng xong (đúng tình huống dễ mất kết quả)."""

    marker: str = "MẤT KẾT NỐI"

    def _next(self, messages):  # noqa: ANN001
        if any(self.marker in str(m.content) for m in messages):
            _FAILED.set()
            raise APIConnectionError(request=httpx.Request("POST", "http://x"))
        _FAILED.wait(timeout=5)
        time.sleep(0.3)
        return super()._next(messages)


def test_main_workers_llm_tat_giua_chung_van_ghi_cau_da_xong(tmp_path) -> None:
    """Mất kết nối ở một câu: các câu đã chạy xong (hay đang chạy) vẫn được ghi vào jsonl."""
    llm = DownForOneChat(
        replies=[answer_json("Ít nhất 150%.", [("139264:98", "ít nhất bằng 150%")])]
    )
    _FAILED.clear()
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=llm)
    out = tmp_path / "out.jsonl"
    down = q("q1-03").model_copy(update={"question": "MẤT KẾT NỐI: làm thêm giờ trả bao nhiêu?"})
    code = main(
        [
            "--file",
            str(write(tmp_path, [q("q1-01"), q("q1-02"), down])),
            "--out",
            str(out),
            "--no-checkpoint",
            "--workers",
            "3",
        ],
        deps=d,
    )
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert code == 2 and sorted(r["id"] for r in rows) == ["q1-01", "q1-02"]


def test_main_workers_mac_dinh_1_va_tu_choi_0(tmp_path) -> None:
    llm = ScriptedChat(replies=[answer_json("Ít nhất 150%.", [("139264:98", "ít nhất bằng 150%")])])
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=llm)
    out = tmp_path / "out.jsonl"
    path = str(write(tmp_path, [q("q1-01")]))
    assert main(["--file", path, "--out", str(out), "--no-checkpoint"], deps=d) == 0
    assert json.loads(out.read_text().splitlines()[0])["config"]["workers"] == 1
    with pytest.raises(SystemExit):
        main(["--file", path, "--out", str(out), "--no-checkpoint", "--workers", "0"], deps=d)


def test_select_questions_ban_co_so_include_refuse() -> None:
    qs = [q("q1-01"), q("q4-01", route="refuse", group=4, gold=[])]
    assert [x.id for x in select_questions(qs, split="dev", limit=10, ids=None)] == ["q1-01"]
    assert [
        x.id for x in select_questions(qs, split="dev", limit=10, ids=None, include_refuse=True)
    ] == ["q1-01", "q4-01"]


def test_tag_va_cau_hinh_cua_bang_truong_hop(tmp_path) -> None:
    """Deviation #78: lượt bật bảng trường hợp gắn tag `calc-table` và tự ghi cờ vào `config`."""
    from lawrag.agent.run_baseline import ablation_tag

    assert ablation_tag(settings(calc_table_enabled=True)) == "calc-table"
    assert ablation_tag(settings(calc_table_enabled=True, crag_enabled=False)) == (
        "no-crag-calc-table"
    )
    llm = ScriptedChat(
        replies=[
            intake_json("Làm thêm giờ ngày thường trả bao nhiêu?"),
            answer_json("Ít nhất 150%.", [("139264:98", "ít nhất bằng 150%")]),
        ]
    )
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=llm)
    out = tmp_path / "out.jsonl"
    args = ["--graph", "agent", "--file", str(write(tmp_path, [q("q1-01")]))]
    assert main([*args, "--out", str(out), "--no-checkpoint"], deps=d) == 0
    row = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert row["config"]["calc_table_enabled"] is False
    assert row["config"]["generate_passage_max_tokens"] == d.settings.generate_passage_max_tokens
    assert row["calc_table"] is None


def test_record_ghi_trang_thai_bang_truong_hop() -> None:
    from lawrag.agent.state import CalcTableResult

    state = new_state("q")
    state["calc_table"] = CalcTableResult(status="withheld", attempts=2, problems=["lỗi"])
    row = record(q("q1-01"), state, latency_s=1.0, error=None, config={"graph": "agent"})
    assert row["calc_table"]["status"] == "withheld" and row["calc_table"]["problems"] == ["lỗi"]


def test_submit_order_nhom_lau_truoc_giu_thu_tu_trong_nhom() -> None:
    def in_group(qid: str) -> Question:  # model_copy bỏ qua quy tắc nhãn riêng của từng nhóm
        return q("q1-01").model_copy(update={"id": qid, "group": int(qid[1])})

    ids = ["q1-01", "q4-01", "q5-02", "q2-01", "q5-01", "q3-01"]
    order = [x.id for x in submit_order([in_group(i) for i in ids])]
    assert order == ["q5-02", "q5-01", "q2-01", "q3-01", "q1-01", "q4-01"]


def test_main_khong_ghi_hang_doi_leo_thang_ke_ca_khi_co_postgres(tmp_path, monkeypatch) -> None:
    """Lượt đo không được ghi vào hàng đợi leo thang thật (lượt 22/11 để lại 313 câu testset trên
    trang quản trị); outcome và escalation_reason đã nằm trong file kết quả."""
    from sqlalchemy import create_engine, func, select

    from lawrag.storage.models import Base, Escalation

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(
        "lawrag.agent.run_baseline.postgres_checkpointer",
        lambda _settings: contextlib.nullcontext(None),
    )
    llm = ScriptedChat(
        replies=[intake_json("Sang tên sổ đỏ?", "refuse", refuse_kind="out_of_scope")]
    )
    d = AgentDeps(
        settings=settings(),
        retriever=make_retriever([CHUNK]),
        llm=llm,
        escalation_engine=engine,
    )
    out = tmp_path / "out.jsonl"
    path = write(tmp_path, [q("q4-01", route="refuse", group=4, gold=[])])
    assert main(["--graph", "agent", "--file", str(path), "--out", str(out)], deps=d) == 0
    row = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert row["escalation_reason"] == "out_of_scope"
    with engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(Escalation)) == 0
