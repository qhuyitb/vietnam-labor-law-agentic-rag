"""Graph đầy đủ và graph baseline chạy end-to-end với LLM giả, tool giả, Qdrant và SQLite in-memory."""

from __future__ import annotations

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from lawrag.agent.graph import build_baseline_graph, build_graph, run_question
from lawrag.agent.nodes.generate import Answer, CitationDraft
from lawrag.agent.nodes.grade import Grade
from lawrag.agent.nodes.intake import IntakeResult
from lawrag.agent.state import Critique
from lawrag.api.service import checkpoint_serde
from lawrag.config import Settings

Q = "Người lao động làm thêm giờ ngày thường được trả bao nhiêu?"


def call(name: str, args: dict, cid: str) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": cid}])


def legal_intake() -> IntakeResult:
    return IntakeResult(standalone_question=Q, route_label="legal")


def good_answer() -> Answer:
    return Answer(
        answer="Ít nhất 150% đơn giá tiền lương [1].",
        citations=[CitationDraft(ref=1, quote="làm thêm giờ")],
    )


def test_duong_chinh_tra_loi_co_trich_dan(make_deps) -> None:
    deps = make_deps(
        [
            legal_intake(),
            call("search_legal", {"query": "làm thêm giờ trả lương"}, "c1"),
            AIMessage(content="ĐỦ"),
            Grade(level="sufficient"),
            good_answer(),
            Critique(grounded=True, complete=True),
        ]
    )
    out = run_question(build_graph(deps), "làm thêm giờ được bao nhiêu?")
    assert out["outcome"] == "answered"
    assert out["citations"][0].chunk_id == "139264:98" and out["citations"][0].verified
    assert "Căn cứ:" in out["final_answer"] and out["tool_call_count"] == 1
    assert len(deps.llm.calls) == 6


def test_ngoai_pham_vi_di_thang_toi_tu_choi(make_deps) -> None:
    deps = make_deps(
        [IntakeResult(standalone_question="Mua đất?", route_label="out_of_scope", reason="đất đai")]
    )
    out = run_question(build_graph(deps), "mua đất")
    assert out["outcome"] == "refused" and len(deps.llm.calls) == 1


def test_mo_ho_khi_tat_hitl_ket_thuc_voi_outcome_clarify(make_deps) -> None:
    deps = make_deps(
        [
            IntakeResult(
                standalone_question="Bị chấm dứt?",
                route_label="ambiguous",
                clarify_question="Hình thức chấm dứt?",
            )
        ]
    )
    out = run_question(build_graph(deps), "bị đuổi")
    assert out["outcome"] == "clarify" and out["final_answer"] == "Hình thức chấm dứt?"


def test_hitl_dung_o_interrupt_va_chay_tiep_sau_khi_nguoi_dung_tra_loi(make_deps) -> None:
    deps = make_deps(
        [
            IntakeResult(
                standalone_question="Bị chấm dứt?",
                route_label="ambiguous",
                clarify_question="Hình thức chấm dứt?",
            ),
            # sau resume: intake lần hai
            IntakeResult(standalone_question=Q, route_label="legal"),
            call("search_legal", {"query": "làm thêm giờ"}, "c1"),
            AIMessage(content="ĐỦ"),
            Grade(level="sufficient"),
            good_answer(),
            Critique(grounded=True, complete=True),
        ],
        settings=Settings(hitl_enabled=True),
    )
    graph = build_graph(deps, checkpointer=InMemorySaver(serde=checkpoint_serde()))
    config = {"configurable": {"thread_id": "t1"}}
    from lawrag.agent.state import initial_state

    first = graph.invoke(initial_state("bị đuổi"), config=config)
    assert "__interrupt__" in first
    assert first["__interrupt__"][0].value["question"] == "Hình thức chấm dứt?"

    out = graph.invoke(Command(resume="công ty đơn phương chấm dứt"), config=config)
    assert out["outcome"] == "answered"
    assert "công ty đơn phương chấm dứt" in deps.llm.calls[1][-1].content


def test_vong_ngoai_mo_rong_roi_du(make_deps) -> None:
    deps = make_deps(
        [
            legal_intake(),
            call("search_legal", {"query": "trợ cấp thôi việc"}, "c1"),
            AIMessage(content="ĐỦ"),
            Grade(level="ambiguous", missing_kind="cross_reference", reason="thiếu nghị định"),
            # vòng 2
            call("search_legal", {"query": "làm thêm giờ", "doc_nums": ["145/2020/NĐ-CP"]}, "c2"),
            AIMessage(content="ĐỦ"),
            Grade(level="sufficient"),
            good_answer(),
            Critique(grounded=True, complete=True),
        ]
    )
    out = run_question(build_graph(deps), "x")
    assert out["outcome"] == "answered" and out["iteration"] == 1
    assert out["tool_call_count"] == 2
    # Vòng hai nhận gợi ý tham chiếu chéo
    assert "tham chiếu chéo" in deps.llm.calls[4][-1].content


def test_het_vong_ma_khong_dung_duoc_thi_no_basis_va_leo_thang(make_deps) -> None:
    calls: list[dict] = []
    deps = make_deps(
        [
            legal_intake(),
            call("search_legal", {"query": "zzz"}, "c1"),
            AIMessage(content="DỪNG"),
            Grade(level="unusable", missing_kind="scope"),
        ],
        settings=Settings(max_iterations=1, hitl_enabled=False),
        escalate=calls.append,
    )
    out = run_question(build_graph(deps), "x")
    assert out["outcome"] == "no_basis" and calls[0]["reason"] == "retrieval_miss"
    assert "chưa tìm được căn cứ" in out["final_answer"]


def test_trich_dan_sai_thi_sinh_lai_mot_lan(make_deps) -> None:
    deps = make_deps(
        [
            legal_intake(),
            call("search_legal", {"query": "làm thêm giờ"}, "c1"),
            AIMessage(content="ĐỦ"),
            Grade(level="sufficient"),
            Answer(
                answer="Sai [1].",
                citations=[CitationDraft(ref=1, quote="câu này không có trong đoạn nào")],
            ),
            good_answer(),
            Critique(grounded=True, complete=True),
        ]
    )
    out = run_question(build_graph(deps), "x")
    assert out["outcome"] == "answered" and out["regenerations"] == 2
    assert "bị loại" in deps.llm.calls[5][-1].content


def test_tat_self_critique_thi_khong_goi_llm_them(make_deps) -> None:
    deps = make_deps(
        [
            legal_intake(),
            call("search_legal", {"query": "làm thêm giờ"}, "c1"),
            AIMessage(content="ĐỦ"),
            Grade(level="sufficient"),
            good_answer(),
        ],
        settings=Settings(self_critique_enabled=False, hitl_enabled=False),
    )
    out = run_question(build_graph(deps), "x")
    assert out["outcome"] == "answered" and out["critique"] is None
    assert len(deps.llm.calls) == 5


def test_baseline_mot_luot_tim_khong_react(make_deps) -> None:
    deps = make_deps([legal_intake(), good_answer()])
    out = run_question(build_baseline_graph(deps), "làm thêm giờ")
    assert out["outcome"] == "answered" and out["tool_call_count"] == 1
    assert out["tool_trace"][0].summary.startswith("baseline hybrid")
    assert len(deps.llm.calls) == 2


def test_multi_hop_luat_toi_nghi_dinh_qua_get_related_documents(make_deps) -> None:
    """Luật (Điều 46) -> get_related_documents (hướng dẫn) -> search trong nghị định -> trả lời cần cả hai."""
    deps = make_deps(
        [
            IntakeResult(
                standalone_question="Trợ cấp thôi việc tính thời gian làm việc thế nào?",
                route_label="legal",
                sub_questions=[
                    "Mức trợ cấp thôi việc",
                    "Cách tính thời gian làm việc ở nghị định hướng dẫn",
                ],
            ),
            call("search_legal", {"query": "trợ cấp thôi việc"}, "c1"),
            call(
                "get_related_documents",
                {"ref": "139264", "relation": "guidance", "direction": "in"},
                "c2",
            ),
            call(
                "search_legal", {"query": "hợp đồng lao động tiền lương", "validity": "all"}, "c3"
            ),
            AIMessage(content="ĐỦ"),
            Grade(level="sufficient"),
            Answer(
                answer="Mỗi năm nửa tháng lương [1]; cách tính ở nghị định [2].",
                # quote để trống: thứ tự sau rerank không cố định, chỉ kiểm chunk_id có trong ngữ cảnh
                citations=[
                    CitationDraft(ref=1, quote=""),
                    CitationDraft(ref=2, quote=""),
                ],
            ),
            Critique(grounded=True, complete=True),
        ]
    )
    out = run_question(build_graph(deps), "trợ cấp thôi việc tính thời gian thế nào?")
    assert out["outcome"] == "answered"
    assert [t.name for t in out["tool_trace"]] == [
        "search_legal",
        "get_related_documents",
        "search_legal",
    ]
    # Bước 2 thấy nghị định 152668 hướng dẫn BLLĐ (chưa nạp bảng documents nhưng có cạnh)
    assert (
        "152668" in out["tool_trace"][1].summary
        or "văn bản liên quan" in out["tool_trace"][1].summary
    )
    docs_cited = {c.doc_id for c in out["citations"]}
    assert docs_cited >= {"139264"} and len(out["citations"]) >= 1


def test_cau_xa_giao_tra_loi_ngan_khong_truy_xuat_khong_leo_thang(make_deps) -> None:
    calls: list[dict] = []
    deps = make_deps(
        [IntakeResult(standalone_question="chào bạn", route_label="chitchat", reason="xã giao")],
        escalate=calls.append,
    )
    out = run_question(build_graph(deps), "chào bạn, bạn làm được gì?")
    assert out["outcome"] == "refused" and out["escalation_reason"] is None
    assert "trợ lý tra cứu pháp luật lao động" in out["final_answer"]
    assert out["tool_call_count"] == 0 and calls == [] and len(deps.llm.calls) == 1
