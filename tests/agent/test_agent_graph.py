"""Graph agentic đầy đủ: intake → agent_retrieve (ReAct) → filter_validity → rerank → grade_context
→ (expand_or_rewrite ↺ | ask_user) → generate → verify_citations → self_critique → finalize."""

from __future__ import annotations

from datetime import date

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from tests.agent.fakes import (
    DONE,
    ScriptedChat,
    answer_json,
    critique_json,
    expand_json,
    grade_json,
    intake_json,
    search,
    settings,
    tool_calls,
)
from tests.retrieval.fakes import make_chunk

from lawrag.agent.deps import AgentDeps, load_disabled_doc_ids, no_disabled_docs
from lawrag.agent.graph import build_agent_graph, resume_question, run_question
from lawrag.agent.nodes.intake import refusal_message
from lawrag.retrieval.abbreviations import expand_query
from lawrag.retrieval.hit import Hit
from lawrag.retrieval.keyword import HybridResult
from lawrag.storage.models import Base, Escalation


def chunk(doc_id, doc_num, frm, to, eff, article="3", text=None):
    c = make_chunk(
        doc_id,
        article,
        text or f"Mức lương tối thiểu vùng I theo {doc_num}.",
        doc_num=doc_num,
        eff_effect=eff,
    )
    return c.model_copy(
        update={"metadata": c.metadata.model_copy(update={"eff_from": frm, "eff_to": to})}
    )


OLD = chunk("168670", "74/2024/NĐ-CP", date(2024, 7, 1), date(2026, 1, 1), "expired_total")
NEW = chunk("183939", "293/2025/NĐ-CP", date(2026, 1, 1), None, "in_force")
OVERTIME = chunk(
    "139264",
    "45/2019/QH14",
    date(2021, 1, 1),
    None,
    "in_force",
    "98",
    "Vào ngày thường, ít nhất bằng 150%",
)


class StubRetriever:
    """Retriever giả: `by_query` chọn kết quả theo truy vấn; mặc định NEW (thêm OLD khi tìm `all`)."""

    def __init__(self, by_query=None):
        self.filters = []
        self.queries = []
        self.by_query = by_query or {}

    def candidates(self, query, *, filters=None):
        self.queries.append(query)
        self.filters.append(filters)
        if query in self.by_query:
            chunks = self.by_query[query]
        elif filters is not None and filters.validity == "all":
            chunks = [NEW, OLD]
        else:
            chunks = [NEW]
        return HybridResult(
            hits=[Hit(chunk=c, score=1.0, source="hybrid") for c in chunks],
            expanded_query=query,
            hidden_doc_nums=[],
        )

    def hybrid_candidates(self, query, *, filters=None, top_k=None):
        return self.candidates(query, filters=filters)


class RecordingReranker:
    """Reranker giả: ghi câu truy vấn nhận được, chấm đều `value`."""

    def __init__(self, value=1.0):
        self.queries = []
        self.value = value

    def score(self, query, texts):
        self.queries.append(query)
        return [self.value] * len(texts)


def build(replies, reranker=None, retriever=None, engine=None, **overrides):
    llm = ScriptedChat(replies=replies)
    stub = retriever or StubRetriever()
    deps = AgentDeps(
        settings=settings(**overrides),
        retriever=stub,
        llm=llm,
        reranker=reranker,
        escalation_engine=engine,
        # Như AgentDeps.from_settings: đọc bảng disabled_documents ở mỗi câu hỏi
        disabled_doc_ids=(lambda: load_disabled_doc_ids(engine)) if engine else no_disabled_docs,
    )
    return build_agent_graph(deps, checkpointer=InMemorySaver()), llm, stub


MIN_WAGE = "Mức lương tối thiểu vùng I là bao nhiêu?"
ANSWER = answer_json("Theo 293/2025.", [("183939:3", "Mức lương tối thiểu vùng I")])


def happy(question=MIN_WAGE, *, intake=None, answer=ANSWER):
    """Một lượt trót lọt khi không có reranker: intake, tìm, xong, chấm đủ, sinh, tự đánh giá đạt."""
    return [
        intake or intake_json(question),
        search(question),
        DONE,
        grade_json("correct"),
        answer,
        critique_json(),
    ]


def test_cau_co_ngay_tim_ca_van_ban_het_hieu_luc_va_chi_dua_van_ban_co_hieu_luc_ngay_do() -> None:
    q = "Ngày 01/07/2024 mức lương tối thiểu vùng I là bao nhiêu?"
    replies = happy(
        q,
        intake=intake_json(q, as_of="2024-07-01"),
        answer=answer_json("Theo 74/2024/NĐ-CP.", [("168670:3", "Mức lương tối thiểu vùng I")]),
    )
    graph, llm, stub = build(replies)
    state = run_question(graph, q, thread_id="a1")
    assert state["as_of"] == date(2024, 7, 1)
    assert stub.filters[0].validity == "all"
    assert [p.passage_id for p in state["context"]] == ["168670:3"]
    prompt = llm.seen[4][-1].content
    assert "THỜI ĐIỂM ÁP DỤNG: 01/07/2024" in prompt and "183939:3" not in prompt
    assert state["outcome"] == "answered" and state["citations"][0].verified
    assert state["critique"].grounded == "full"


def test_cau_khong_co_ngay_giu_bo_loc_mac_dinh() -> None:
    graph, _, stub = build(happy())
    state = run_question(graph, MIN_WAGE, thread_id="a2")
    assert state["as_of"] is None and stub.filters[0].validity == "in_force"
    assert state["outcome"] == "answered" and state["tool_call_count"] == 1
    assert [r.name for r in state["tool_trace"]] == ["search_legal"]


def test_refuse_khong_truy_xuat() -> None:
    graph, llm, stub = build([intake_json("Sang tên sổ đỏ?", "refuse", refuse_kind="out_of_scope")])
    state = run_question(graph, "Sang tên sổ đỏ thế nào?", thread_id="a3")
    assert state["outcome"] == "refused" and stub.queries == [] and len(llm.seen) == 1
    assert state["escalation_reason"] == "out_of_scope"


def test_clarify_cua_intake_ket_thuc_bang_cau_hoi_lai() -> None:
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


def test_moi_cau_con_mot_lan_chay_react() -> None:
    standalone = "Mức lương tối thiểu vùng I hiện nay và vùng I gồm những đâu?"
    subs = ["Mức lương tối thiểu vùng I là bao nhiêu?", "Vùng I gồm những địa bàn nào?"]
    graph, llm, stub = build(
        [
            intake_json(standalone, sub_questions=subs),
            search(subs[0]),
            DONE,
            search(subs[1], call_id="s2"),
            DONE,
            grade_json("correct"),
            ANSWER,
            critique_json(),
        ]
    )
    state = run_question(graph, "còn vùng I thì sao?", thread_id="a5")
    # Câu độc lập được tìm một lần trước các câu con (như bản cơ sở), rồi mỗi câu con một lần ReAct
    assert stub.queries == [standalone, *subs]
    assert f"VIỆC CẦN TRA Ở LẦN NÀY: {subs[1]}" in llm.seen[3][-1].content
    assert state["passage_query"] == {"183939:3": 0}
    assert state["tool_call_count"] == 3 and state["outcome"] == "answered"


def test_cau_tra_loi_sau_cau_hoi_lai_co_lich_su_luot_truoc() -> None:
    first = "Tôi bị đuổi việc có được đền bù không?"
    asked = "Bạn bị sa thải hay hết hạn hợp đồng?"
    standalone = "Người lao động bị sa thải có được bồi thường không?"
    graph, llm, stub = build(
        [
            intake_json(first, "clarify", clarify_question=asked),
            *happy(standalone, intake=intake_json(standalone)),
        ]
    )
    state = run_question(graph, first, thread_id="t-clarify")
    assert state["outcome"] == "clarify"
    state = run_question(graph, "sa thải", thread_id="t-clarify")
    prompt = llm.seen[1][-1].content
    assert f"user: {first}" in prompt and f"assistant: {asked}" in prompt
    assert stub.queries == [standalone]
    assert state["outcome"] == "answered"
    assert [t.content for t in state["chat_history"]] == [
        first,
        asked,
        "sa thải",
        state["final_answer"],
    ]


def test_refuse_roi_truy_xuat_cung_thread_khong_ro_nhan_cu() -> None:
    graph, _, _ = build([intake_json("chào bạn", "refuse", refuse_kind="chitchat"), *happy()])
    state = run_question(graph, "chào bạn", thread_id="t-mix")
    assert state["outcome"] == "refused" and state["final_answer"] == refusal_message("chitchat")
    state = run_question(graph, MIN_WAGE, thread_id="t-mix")
    assert state["route_label"] == "retrieve" and state["refuse_kind"] is None
    assert state["outcome"] == "answered" and state["escalation_reason"] is None
    assert len(state["chat_history"]) == 4


def test_diem_rerank_cao_bo_qua_llm_cham_ngu_canh() -> None:
    standalone = "Người lao động làm thêm giờ ngày lễ được trả bao nhiêu?"
    reranker = RecordingReranker(0.99)
    graph, llm, _ = build(
        [intake_json(standalone), search(standalone), DONE, ANSWER, critique_json()],
        reranker=reranker,
    )
    state = run_question(graph, "làm thêm ngày lễ thì sao?", thread_id="t-rerank")
    assert reranker.queries == [expand_query(standalone)]
    assert state["retrieval_eval"] == "correct" and state["grade_skipped"] is True
    assert len(llm.seen) == 5 and state["outcome"] == "answered"


def test_intake_json_hong_hai_lan_van_truy_xuat_va_tra_loi() -> None:
    bad = AIMessage(content="không phải json")
    graph, _, stub = build([bad, bad, *happy()[1:]])
    state = run_question(graph, MIN_WAGE, thread_id="t-bad")
    assert stub.queries == [MIN_WAGE] and state["route_label"] == "retrieve"
    assert state["outcome"] == "answered"
    assert state["warnings"][0] == "intake lỗi, dùng câu gốc: StructuredOutputError"


def test_mo_hinh_khong_goi_tool_thi_van_tu_tim() -> None:
    graph, _, stub = build(
        [intake_json(MIN_WAGE), DONE, grade_json("correct"), ANSWER, critique_json()]
    )
    state = run_question(graph, MIN_WAGE, thread_id="t-notool")
    assert stub.queries == [MIN_WAGE] and state["outcome"] == "answered"
    assert any("mô hình không gọi tool" in w for w in state["warnings"])


def test_ngu_canh_khong_dung_duoc_thi_bo_va_doi_cach_tim() -> None:
    q = "Bị đuổi vì nghỉ không phép 5 ngày có đúng không?"
    rewritten = "Người lao động tự ý bỏ việc 05 ngày cộng dồn có bị sa thải không"
    retriever = StubRetriever(by_query={q: [NEW], rewritten: [OVERTIME]})
    answer = answer_json("Có.", [("139264:98", "Vào ngày thường, ít nhất bằng 150%")])
    graph, llm, stub = build(
        [
            intake_json(q),
            search(q),
            DONE,
            grade_json("incorrect", "không có đoạn về sa thải"),
            expand_json("phrasing", [rewritten]),
            search(rewritten, call_id="s2"),
            DONE,
            grade_json("correct"),
            answer,
            critique_json(),
        ],
        retriever=retriever,
    )
    state = run_question(graph, q, thread_id="t-crag")
    assert stub.queries == [q, rewritten]
    assert state["iteration"] == 1 and state["missing_kind"] == "phrasing"
    assert [p.passage_id for p in state["retrieved"]] == ["139264:98"]  # ngữ cảnh cũ đã bỏ
    react_prompt = llm.seen[5][1].content
    assert "GỢI Ý: ngữ cảnh thiếu do cách diễn đạt" in react_prompt
    assert state["outcome"] == "answered"


def test_mo_ho_het_vong_khi_tat_hitl_thi_ket_thuc_bang_cau_hoi_lai() -> None:
    asked = "Bạn làm việc ở tỉnh, thành phố nào?"
    graph, _, _ = build(
        [
            intake_json(MIN_WAGE),
            search(MIN_WAGE),
            DONE,
            grade_json("ambiguous", "thiếu vùng", asked),
        ],
        max_iterations=1,
        hitl_enabled=False,
    )
    state = run_question(graph, MIN_WAGE, thread_id="t-amb")
    assert state["outcome"] == "clarify" and state["final_answer"] == asked
    assert state["escalation_reason"] is None


def test_hitl_dung_hoi_roi_truy_xuat_tiep_voi_chi_tiet_moi() -> None:
    asked = "Bạn làm việc ở tỉnh, thành phố nào?"
    detail_query = f"{MIN_WAGE} Thông tin bổ sung từ người hỏi: Hà Nội"
    graph, _, stub = build(
        [
            intake_json(MIN_WAGE),
            search(MIN_WAGE),
            DONE,
            grade_json("ambiguous", "thiếu vùng", asked),
            search(detail_query, call_id="s2"),
            DONE,
            grade_json("correct"),
            ANSWER,
            critique_json(),
        ],
        max_iterations=1,
        hitl_enabled=True,
    )
    paused = run_question(graph, MIN_WAGE, thread_id="t-hitl")
    assert paused["__interrupt__"][0].value == {"type": "clarify", "question": asked}
    state = resume_question(graph, "Hà Nội", thread_id="t-hitl")
    assert stub.queries == [MIN_WAGE, detail_query]
    assert state["clarifications"] == 1 and state["outcome"] == "answered"


def test_khong_dung_duoc_het_vong_thi_no_basis_va_ghi_hang_doi() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    graph, _, _ = build(
        [intake_json(MIN_WAGE), search(MIN_WAGE), DONE, grade_json("incorrect", "lạc đề")],
        max_iterations=1,
        engine=engine,
    )
    state = run_question(graph, MIN_WAGE, thread_id="t-miss")
    assert state["outcome"] == "no_basis" and state["escalation_reason"] == "retrieval_miss"
    with Session(engine) as session:
        rows = list(session.scalars(select(Escalation)))
    assert len(rows) == 1 and rows[0].reason == "retrieval_miss"
    assert "search_legal" in rows[0].tool_trace and "183939:3" in rows[0].retrieved_context


def test_self_critique_chua_bam_ngu_canh_thi_sinh_lai_mot_lan() -> None:
    graph, llm, _ = build(
        [
            *happy()[:5],
            critique_json("partial", True, "Con số 300 giờ không có trong ngữ cảnh."),
            ANSWER,
            critique_json(),
        ]
    )
    state = run_question(graph, MIN_WAGE, thread_id="t-crit")
    assert state["critique_rounds"] == 1 and state["outcome"] == "answered"
    assert "Con số 300 giờ không có trong ngữ cảnh." in llm.seen[6][-1].content


def test_self_critique_thieu_y_khi_het_vong_van_tra_loi_kem_canh_bao() -> None:
    graph, _, _ = build(
        [*happy()[:5], critique_json("full", False, "Thiếu mức vùng II.")],
        max_iterations=1,
    )
    state = run_question(graph, MIN_WAGE, thread_id="t-incomplete")
    assert state["outcome"] == "answered"
    assert "câu trả lời có thể chưa đầy đủ: Thiếu mức vùng II." in state["warnings"]


def test_self_critique_thieu_y_khi_con_vong_thi_truy_xuat_them() -> None:
    graph, _, stub = build(
        [
            *happy()[:5],
            critique_json("full", False, "Thiếu mức vùng II."),
            expand_json("phrasing", ["Mức lương tối thiểu vùng II"]),
            search("Mức lương tối thiểu vùng II", call_id="s2"),
            DONE,
            grade_json("correct"),
            ANSWER,
            critique_json(),
        ]
    )
    state = run_question(graph, MIN_WAGE, thread_id="t-more")
    assert stub.queries == [MIN_WAGE, "Mức lương tối thiểu vùng II"]
    assert state["iteration"] == 1 and state["outcome"] == "answered"
    assert state["regenerations"] == 0  # vòng mới sinh từ đầu, không phải lượt sinh lại


def test_generate_json_hong_thi_ket_thuc_no_basis_khong_nem_loi() -> None:
    bad = AIMessage(content="không phải json")
    graph, _, _ = build([*happy()[:4], *[bad] * 8], max_iterations=1)
    state = run_question(graph, MIN_WAGE, thread_id="t-gen-bad")
    assert state["outcome"] == "no_basis"


# Cấu hình ablation (deviation #62): cờ trong config, không sửa code giữa các lượt


def test_bo_crag_mot_vong_truy_xuat_roi_sinh_khong_cham_ngu_canh() -> None:
    """5a: không có grade_context, expand_or_rewrite; self_critique thiếu ý vẫn kết thúc."""
    graph, llm, stub = build(
        [
            intake_json(MIN_WAGE),
            search(MIN_WAGE),
            DONE,
            ANSWER,
            critique_json("full", False, "Thiếu mức vùng II."),
        ],
        crag_enabled=False,
    )
    state = run_question(graph, MIN_WAGE, thread_id="t-no-crag")
    assert (
        set(graph.get_graph().nodes) & {"grade_context", "expand_or_rewrite", "ask_user"} == set()
    )
    assert len(llm.seen) == 5 and stub.queries == [MIN_WAGE]
    assert state.get("retrieval_eval") is None and state["iteration"] == 0
    assert state["outcome"] == "answered"
    assert "câu trả lời có thể chưa đầy đủ: Thiếu mức vùng II." in state["warnings"]


def test_bo_adaptive_rag_bo_route_va_cau_con_nhung_giu_tool_quan_he() -> None:
    """Bỏ Adaptive RAG: intake gán nhãn từ chối và câu con nhưng câu độc lập vẫn được truy xuất."""
    standalone = "Mức lương tối thiểu vùng I hiện nay và vùng I gồm những đâu?"
    subs = ["Mức lương tối thiểu vùng I là bao nhiêu?", "Vùng I gồm những địa bàn nào?"]
    graph, llm, stub = build(
        [
            intake_json(standalone, "refuse", refuse_kind="out_of_scope", sub_questions=subs),
            tool_calls([("search_legal", {"query": standalone})]),
            DONE,
            grade_json("correct"),
            ANSWER,
            critique_json(),
        ],
        adaptive_enabled=False,
    )
    state = run_question(graph, standalone, thread_id="t-no-adaptive")
    assert state["route_label"] == "retrieve" and state["refuse_kind"] is None
    assert state["sub_questions"] == [] and stub.queries == [standalone]
    assert "get_related_documents" in llm.bound[0]
    assert state["outcome"] == "answered"


def test_bo_adaptive_rag_khong_hoi_lai() -> None:
    """Bỏ Adaptive RAG: nhãn clarify của intake bị bỏ, câu vẫn đi truy xuất."""
    graph, _, stub = build(
        [intake_json(MIN_WAGE, "clarify", clarify_question="Bạn làm ở vùng nào?"), *happy()[1:]],
        adaptive_enabled=False,
    )
    state = run_question(graph, MIN_WAGE, thread_id="t-no-adaptive-clarify")
    assert state["clarify_question"] is None and stub.queries
    assert state["outcome"] == "answered"


def test_bo_multihop_khong_tach_cau_con_va_go_get_related_documents() -> None:
    """5c: intake trả câu con nhưng chỉ câu độc lập được tìm; tool quan hệ văn bản không có."""
    standalone = "Mức lương tối thiểu vùng I hiện nay và vùng I gồm những đâu?"
    subs = ["Mức lương tối thiểu vùng I là bao nhiêu?", "Vùng I gồm những địa bàn nào?"]
    related = {"ref": "45/2019/QH14", "relation": "guidance", "direction": "in"}
    graph, llm, stub = build(
        [
            intake_json(standalone, sub_questions=subs),
            tool_calls(
                [("get_related_documents", related), ("search_legal", {"query": standalone})]
            ),
            DONE,
            grade_json("correct"),
            ANSWER,
            critique_json(),
        ],
        multihop_enabled=False,
    )
    state = run_question(graph, standalone, thread_id="t-no-multihop")
    assert state["sub_questions"] == [] and stub.queries == [standalone]
    assert "get_related_documents" not in llm.bound[0] and "calculate" in llm.bound[0]
    system = llm.seen[1][0].content
    assert "- `get_related_documents`:" not in system and "relation = " not in system
    assert "`calculate`" in system
    first = state["tool_trace"][0]
    assert first.name == "get_related_documents" and first.summary.startswith("LỖI: không có tool")
    assert state["outcome"] == "answered"


def test_bo_calculate_go_tool_va_vi_du_tinh_khoi_prompt() -> None:
    """6: tool calculate không có trong schema, mục mô tả và ví dụ dùng calculate bị bỏ."""
    graph, llm, _ = build(happy(), calculate_enabled=False)
    state = run_question(graph, MIN_WAGE, thread_id="t-no-calc")
    assert "calculate" not in llm.bound[0] and "get_related_documents" in llm.bound[0]
    system = llm.seen[1][0].content
    assert "`calculate`" not in system and "luong_ngay" not in system
    assert "- `get_related_documents`:" in system
    assert state["outcome"] == "answered"


def test_bo_self_rag_kiem_trich_dan_dat_thi_ket_thuc() -> None:
    """5b: không có self_critique; trích dẫn qua kiểm thì `answered`, không lượt LLM tự đánh giá."""
    graph, llm, _ = build(happy()[:5], self_critique_enabled=False)
    state = run_question(graph, MIN_WAGE, thread_id="t-no-selfrag")
    assert "self_critique" not in graph.get_graph().nodes
    assert len(llm.seen) == 5 and state.get("critique") is None
    assert state["outcome"] == "answered" and state["citations"][0].verified


def test_ten_file_ket_qua_ghi_cau_hinh_ablation() -> None:
    from lawrag.agent.run_baseline import ablation_tag

    assert ablation_tag(settings()) == ""
    assert ablation_tag(settings(crag_enabled=False, calculate_enabled=False)) == (
        "no-crag-no-calculate"
    )
    assert ablation_tag(settings(agent_retrieve_thinking=True)) == "think-retrieve"
    assert ablation_tag(settings(adaptive_enabled=False)) == "no-adaptive"


def test_agent_retrieve_dung_client_thinking_khi_bat() -> None:
    from lawrag.agent.deps import AgentDeps

    plain, thinking = ScriptedChat(), ScriptedChat()
    deps = AgentDeps(settings=settings(), retriever=None, llm=plain)
    assert deps.react_llm is plain
    deps = AgentDeps(settings=settings(), retriever=None, llm=plain, retrieve_llm=thinking)
    assert deps.react_llm is thinking


# --- Nhánh B: câu tính toán có bảng trường hợp đạt thì trả lời thay vì hỏi lại (deviation #78) ---

from lawrag.agent.state import CalcCase, CalcFact, CalcTable, new_state  # noqa: E402

CALC_Q = "Lương 50.000 đồng/giờ, làm thêm 2 giờ vào ngày thường thì được trả ít nhất bao nhiêu?"
ASKED = "Bạn làm việc ở tỉnh, thành phố nào?"


def calc_reply(formula: str = "luong_gio * 150% * so_gio") -> AIMessage:
    table = CalcTable(
        needs_calculation=True,
        unit="đồng",
        facts=[
            CalcFact(name="luong_gio", value=50_000, quote="50.000 đồng/giờ"),
            CalcFact(name="so_gio", value=2, quote="2 giờ"),
        ],
        cases=[
            CalcCase(
                passage_id="139264:98",
                quotes=["Vào ngày thường, ít nhất bằng 150%"],
                formula=formula,
            )
        ],
    )
    return AIMessage(content=table.model_dump_json())


def calc_graph(table_replies, thread_id):
    graph, _, _ = build(
        [
            intake_json(CALC_Q),
            search(CALC_Q),
            DONE,
            grade_json("ambiguous", "thiếu nơi làm việc", ASKED),
            *table_replies,
            answer_json("Ít nhất 150.000 đồng.", [("139264:98", "ít nhất bằng 150%")]),
            critique_json(),
        ],
        retriever=StubRetriever(by_query={CALC_Q: [OVERTIME]}),
        max_iterations=1,
        hitl_enabled=False,
        calc_table_enabled=True,
    )
    return run_question(graph, CALC_Q, thread_id=thread_id)


def test_b_bang_dat_thi_tra_loi_thay_vi_hoi_lai() -> None:
    state = calc_graph([calc_reply()], "t-calc-ok")
    assert state["outcome"] == "answered"
    assert state["calc_table"].status == "verified"
    assert state["calculations"][0].result_text == "150000"


def test_b_bang_khong_dat_thi_van_hoi_lai() -> None:
    bad = calc_reply("luong_gio * 100% * so_gio")
    state = calc_graph([bad, bad], "t-calc-bad")
    assert state["outcome"] == "clarify" and state["final_answer"] == ASKED
    assert state["calc_table"].status == "withheld"


def test_ask_user_resume_dat_lai_bang(monkeypatch) -> None:
    from lawrag.agent.nodes import ask_user as module

    monkeypatch.setattr(module, "interrupt", lambda payload: "Hà Nội")
    deps = AgentDeps(
        settings=settings(hitl_enabled=True), retriever=StubRetriever(), llm=ScriptedChat()
    )
    state = new_state(CALC_Q)
    state["clarify_question"] = ASKED
    out = module.ask_user(state, deps)
    assert "calc_table" in out and out["calc_table"] is None


def test_cau_tiep_noi_giu_session_context_va_truyen_lich_su_cho_generate() -> None:
    q1 = MIN_WAGE
    q2 = "Còn áp dụng từ khi nào?"
    q2_standalone = "Mức lương tối thiểu vùng I áp dụng từ khi nào?"
    graph, llm, stub = build(
        [
            *happy(q1),
            # Lượt 2: chitchat hỏi về hệ thống, không được làm mất session_context của lượt 1
            intake_json(
                "Hệ thống lấy dữ liệu từ đâu?",
                "refuse",
                refuse_kind="chitchat",
                chitchat_reply="Kho văn bản lấy từ vbpl.vn.",
            ),
            # Lượt 3: tiếp nối lượt 1, Agent thấy đoạn cũ nên trả lời DONE mà không phải tìm lại
            intake_json(q2_standalone, is_followup=True),
            DONE,
            grade_json("correct"),
            ANSWER,
            critique_json(),
        ]
    )
    s1 = run_question(graph, q1, thread_id="t-multi")
    assert s1["outcome"] == "answered" and [p.passage_id for p in s1["session_context"]] == [
        "183939:3"
    ]

    s2 = run_question(graph, "Hệ thống lấy dữ liệu từ đâu?", thread_id="t-multi")
    assert s2["outcome"] == "refused" and s2["final_answer"] == "Kho văn bản lấy từ vbpl.vn."
    assert [p.passage_id for p in s2["session_context"]] == ["183939:3"]

    s3 = run_question(graph, q2, thread_id="t-multi")
    assert s3["outcome"] == "answered"
    assert stub.queries == [q1]  # lượt 3 tái sử dụng session_context, không truy xuất lặp
    # Prompt của generate ở lượt 3 có khối LƯỢT HỘI THOẠI TRƯỚC
    generate_prompt = llm.seen[-2][-1].content
    assert "LƯỢT HỘI THOẠI TRƯỚC" in generate_prompt
