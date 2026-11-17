"""Graph bản cơ sở chạy hết trên Qdrant in-memory + chat model viết sẵn."""

from __future__ import annotations

from langgraph.checkpoint.memory import InMemorySaver
from tests.agent.fakes import ScriptedChat, answer_json, make_retriever, settings
from tests.retrieval.fakes import FakeReranker, make_chunk

from lawrag.agent.deps import AgentDeps
from lawrag.agent.graph import build_baseline_graph, langfuse_callbacks, run_question

CHUNKS = [
    make_chunk("139264", "98", "Làm thêm giờ vào ngày thường, ít nhất bằng 150%.", clause="1"),
    make_chunk("139264", "113", "Nghỉ hằng năm 12 ngày làm việc."),
]
Q = "Làm thêm giờ vào ngày thường được trả ít nhất bao nhiêu?"
GOOD = answer_json("Ít nhất 150%.", [("139264:98:1", "ít nhất bằng 150%")])
BAD = answer_json("Ít nhất 200%.", [("139264:98:1", "ít nhất bằng 200%")])
NO_CITE = answer_json("Ít nhất 150%.", [])


def deps(replies) -> tuple[AgentDeps, ScriptedChat]:
    llm = ScriptedChat(replies=replies)
    return AgentDeps(
        settings=settings(), retriever=make_retriever(CHUNKS), llm=llm, reranker=FakeReranker()
    ), llm


def test_khong_verify_chay_mot_luot_sinh() -> None:
    d, llm = deps([GOOD])
    state = run_question(build_baseline_graph(d), Q, thread_id="t1")
    assert state["outcome"] == "answered" and len(llm.seen) == 1
    assert state["final_answer"] == "Ít nhất 150%."
    assert 0 < len(state["context"]) <= d.settings.rerank_keep


def test_verify_loai_trich_dan_sai_thi_sinh_lai_mot_lan() -> None:
    d, llm = deps([BAD, GOOD])
    state = run_question(build_baseline_graph(d, verify=True), Q, thread_id="t2")
    assert len(llm.seen) == 2 and state["regenerations"] == 1
    assert state["outcome"] == "answered" and state["citations"][0].verified


def test_verify_khong_co_trich_dan_hai_lan_thi_no_basis() -> None:
    d, llm = deps([NO_CITE, NO_CITE])
    state = run_question(build_baseline_graph(d, verify=True), Q, thread_id="t3")
    assert len(llm.seen) == 2 and state["outcome"] == "no_basis"


def test_verify_has_basis_false_thi_ket_thuc_khong_sinh_lai() -> None:
    d, llm = deps([answer_json("Ngữ cảnh không nói về X.", [], has_basis=False)])
    state = run_question(build_baseline_graph(d, verify=True), Q, thread_id="t3b")
    assert len(llm.seen) == 1 and state["outcome"] == "no_basis"
    assert "Ngữ cảnh không nói về X." in state["final_answer"]


def test_khong_ra_doan_nao_thi_no_basis_khong_goi_llm() -> None:
    llm = ScriptedChat(replies=[])
    d = AgentDeps(settings=settings(), retriever=make_retriever([]), llm=llm)
    state = run_question(build_baseline_graph(d, verify=True), Q, thread_id="t4")
    assert state["outcome"] == "no_basis" and llm.seen == []


def test_bat_co_bang_truong_hop_khong_doi_ban_co_so() -> None:
    """Bản cơ sở (cấu hình 3) dùng chung node generate: bật `CALC_TABLE_ENABLED` không được thêm bước
    bảng vào bản cơ sở, vì `run_baseline` không ghi cờ và tag cho graph này."""
    llm = ScriptedChat(replies=[GOOD])
    d = AgentDeps(
        settings=settings(calc_table_enabled=True),
        retriever=make_retriever(CHUNKS),
        llm=llm,
        reranker=FakeReranker(),
    )
    question = "Lương 50.000 đồng/giờ, làm thêm 2 giờ vào ngày thường thì được trả bao nhiêu?"
    state = run_question(build_baseline_graph(d), question, thread_id="t-calc")
    assert len(llm.seen) == 1 and state.get("calc_table") is None


def test_checkpoint_luu_va_doc_lai_state() -> None:
    d, _ = deps([GOOD])
    graph = build_baseline_graph(d, checkpointer=InMemorySaver())
    run_question(graph, Q, thread_id="t5")
    saved = graph.get_state({"configurable": {"thread_id": "t5"}}).values
    assert saved["outcome"] == "answered" and saved["context"][0].passage_id


def test_khong_co_khoa_langfuse_thi_khong_trace() -> None:
    assert langfuse_callbacks(settings(langfuse_public_key="", langfuse_secret_key="")) == []
