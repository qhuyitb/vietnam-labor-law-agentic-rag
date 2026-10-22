"""Graph agentic: intake → retrieve_queries → filter_validity → rerank → generate → verify → finalize."""

from __future__ import annotations

from datetime import date

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from tests.agent.fakes import ScriptedChat, answer_json, intake_json, settings
from tests.retrieval.fakes import make_chunk

from lawrag.agent.deps import AgentDeps
from lawrag.agent.graph import build_agent_graph, run_question
from lawrag.agent.nodes.intake import refusal_message
from lawrag.retrieval.abbreviations import expand_query
from lawrag.retrieval.hit import Hit
from lawrag.retrieval.keyword import HybridResult


def chunk(doc_id, doc_num, frm, to, eff):
    c = make_chunk(
        doc_id, "3", f"Mức lương tối thiểu vùng I theo {doc_num}.", doc_num=doc_num, eff_effect=eff
    )
    return c.model_copy(
        update={"metadata": c.metadata.model_copy(update={"eff_from": frm, "eff_to": to})}
    )


OLD = chunk("168670", "74/2024/NĐ-CP", date(2024, 7, 1), date(2026, 1, 1), "expired_total")
NEW = chunk("183939", "293/2025/NĐ-CP", date(2026, 1, 1), None, "in_force")


class StubRetriever:
    def __init__(self):
        self.filters = []
        self.queries = []

    def candidates(self, query, *, filters=None):
        self.queries.append(query)
        self.filters.append(filters)
        chunks = [NEW, OLD] if filters is not None and filters.validity == "all" else [NEW]
        return HybridResult(
            hits=[Hit(chunk=c, score=1.0, source="hybrid") for c in chunks],
            expanded_query=query,
            hidden_doc_nums=[],
        )


class RecordingReranker:
    """Reranker giả: ghi câu truy vấn nhận được, chấm đều."""

    def __init__(self):
        self.queries = []

    def score(self, query, texts):
        self.queries.append(query)
        return [1.0] * len(texts)


def build(replies, reranker=None):
    llm = ScriptedChat(replies=replies)
    stub = StubRetriever()
    deps = AgentDeps(settings=settings(), retriever=stub, llm=llm, reranker=reranker)
    return build_agent_graph(deps, checkpointer=InMemorySaver()), llm, stub


def test_cau_co_ngay_chi_dua_van_ban_co_hieu_luc_ngay_do_toi_generate() -> None:
    q = "Ngày 01/07/2024 mức lương tối thiểu vùng I là bao nhiêu?"
    graph, llm, stub = build(
        [
            intake_json(q, as_of="2024-07-01"),
            answer_json("Theo 74/2024/NĐ-CP.", [("168670:3", "Mức lương tối thiểu vùng I")]),
        ]
    )
    state = run_question(graph, q, thread_id="a1")
    assert state["as_of"] == date(2024, 7, 1)
    assert stub.filters[0].validity == "all"
    assert [p.passage_id for p in state["context"]] == ["168670:3"]
    prompt = llm.seen[1][-1].content
    assert "THỜI ĐIỂM ÁP DỤNG: 01/07/2024" in prompt and "183939:3" not in prompt
    assert state["outcome"] == "answered" and state["citations"][0].verified


def test_cau_khong_co_ngay_giu_bo_loc_mac_dinh() -> None:
    q = "Mức lương tối thiểu vùng I là bao nhiêu?"
    graph, _, stub = build(
        [
            intake_json(q),
            answer_json("Theo 293/2025.", [("183939:3", "Mức lương tối thiểu vùng I")]),
        ]
    )
    state = run_question(graph, q, thread_id="a2")
    assert state["as_of"] is None and stub.filters[0] is None
    assert state["outcome"] == "answered"


def test_refuse_khong_truy_xuat() -> None:
    graph, llm, stub = build([intake_json("Sang tên sổ đỏ?", "refuse", refuse_kind="out_of_scope")])
    state = run_question(graph, "Sang tên sổ đỏ thế nào?", thread_id="a3")
    assert state["outcome"] == "refused" and stub.queries == [] and len(llm.seen) == 1


def test_clarify_ket_thuc_bang_cau_hoi_lai() -> None:
    graph, _, stub = build(
        [
            intake_json(
                "Bị đuổi việc?", "clarify", clarify_question="Bạn bị sa thải hay hết hạn hợp đồng?"
            )
        ]
    )
    state = run_question(graph, "Tôi bị đuổi việc?", thread_id="a4")
    assert state["outcome"] == "clarify" and stub.queries == []
    assert state["final_answer"] == "Bạn bị sa thải hay hết hạn hợp đồng?"


def test_truy_xuat_cau_doc_lap_va_cau_con_khong_dung_cau_goc() -> None:
    standalone = "Mức lương tối thiểu vùng I hiện nay là bao nhiêu?"
    graph, _, stub = build(
        [
            intake_json(standalone, sub_questions=["Vùng I gồm những địa bàn nào?"]),
            answer_json("Theo 293/2025.", [("183939:3", "Mức lương tối thiểu vùng I")]),
        ]
    )
    state = run_question(graph, "còn vùng I thì sao?", thread_id="a5")
    assert stub.queries == [standalone, "Vùng I gồm những địa bàn nào?"]
    assert state["standalone_question"] == standalone and state["outcome"] == "answered"
    assert state["passage_query"] == {"183939:3": 0}


ANSWER = answer_json("Theo 293/2025.", [("183939:3", "Mức lương tối thiểu vùng I")])


def test_cau_tra_loi_sau_cau_hoi_lai_co_lich_su_luot_truoc() -> None:
    first = "Tôi bị đuổi việc có được đền bù không?"
    asked = "Bạn bị sa thải hay hết hạn hợp đồng?"
    graph, llm, stub = build(
        [
            intake_json(first, "clarify", clarify_question=asked),
            intake_json("Người lao động bị sa thải có được bồi thường không?"),
            ANSWER,
        ]
    )
    state = run_question(graph, first, thread_id="t-clarify")
    assert state["outcome"] == "clarify"
    state = run_question(graph, "sa thải", thread_id="t-clarify")
    prompt = llm.seen[1][-1].content
    assert f"user: {first}" in prompt and f"assistant: {asked}" in prompt
    assert "Câu hỏi: sa thải" in prompt
    assert stub.queries == ["Người lao động bị sa thải có được bồi thường không?"]
    assert state["outcome"] == "answered"
    assert [t.content for t in state["chat_history"]] == [
        first,
        asked,
        "sa thải",
        state["final_answer"],
    ]


def test_refuse_roi_truy_xuat_cung_thread_khong_ro_nhan_cu() -> None:
    q = "Mức lương tối thiểu vùng I là bao nhiêu?"
    graph, _, _ = build(
        [intake_json("chào bạn", "refuse", refuse_kind="chitchat"), intake_json(q), ANSWER]
    )
    state = run_question(graph, "chào bạn", thread_id="t-mix")
    assert state["outcome"] == "refused" and state["final_answer"] == refusal_message("chitchat")
    state = run_question(graph, q, thread_id="t-mix")
    assert state["route_label"] == "retrieve" and state["refuse_kind"] is None
    assert state["outcome"] == "answered" and state["escalation_reason"] is None
    assert len(state["chat_history"]) == 4


def test_reranker_nhan_cau_doc_lap() -> None:
    standalone = "Người lao động làm thêm giờ ngày lễ được trả bao nhiêu?"
    reranker = RecordingReranker()
    graph, _, _ = build(
        [intake_json(standalone, sub_questions=["Ngày lễ gồm những ngày nào?"]), ANSWER],
        reranker=reranker,
    )
    run_question(graph, "làm thêm ngày lễ thì sao?", thread_id="t-rerank")
    assert reranker.queries == [expand_query(standalone)]


def test_intake_json_hong_hai_lan_van_truy_xuat_va_tra_loi() -> None:
    q = "Mức lương tối thiểu vùng I là bao nhiêu?"
    bad = AIMessage(content="không phải json")
    graph, _, stub = build([bad, bad, ANSWER])
    state = run_question(graph, q, thread_id="t-bad")
    assert stub.queries == [q] and state["route_label"] == "retrieve"
    assert state["outcome"] == "answered"
    assert state["warnings"][0] == "intake lỗi, dùng câu gốc: StructuredOutputError"
