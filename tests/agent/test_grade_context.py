"""Node grade_context: bỏ qua LLM khi điểm rerank rõ, ba mức, và cạnh điều kiện sau nó."""

from __future__ import annotations

from langchain_core.messages import AIMessage
from tests.agent.fakes import ScriptedChat, grade_json, make_retriever, settings
from tests.retrieval.fakes import make_chunk

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.grade_context import can_loop, grade_context, route_after_grade
from lawrag.agent.state import new_state
from lawrag.tools.base import Passage

P = Passage.from_chunk(make_chunk("139264", "98", "ít nhất bằng 150%", doc_num="45/2019/QH14"))


class Reranker:
    def score(self, query, texts):
        return [0.5] * len(texts)


def grade(replies, *, score, reranker=True, **state_fields):
    llm = ScriptedChat(replies=replies)
    deps = AgentDeps(
        settings=settings(),
        retriever=make_retriever([]),
        llm=llm,
        reranker=Reranker() if reranker else None,
    )
    s = new_state("Làm thêm giờ ngày thường?")
    s.update({"context": [P.model_copy(update={"score": score})], **state_fields})
    return grade_context(s, deps), llm


def test_diem_cao_va_thap_khong_goi_llm() -> None:
    out, llm = grade([], score=0.97)
    log = out.pop("grade_log")
    assert out == {"retrieval_eval": "correct", "grade_feedback": "", "grade_skipped": True}
    assert log[0].skipped and log[0].top_score == 0.97 and log[0].retrieval_eval == "correct"
    out, llm = grade([], score=0.01)
    assert out["retrieval_eval"] == "incorrect" and out["grade_skipped"] and llm.seen == []


def test_vung_xam_goi_llm_va_ghi_cau_hoi_lai() -> None:
    out, llm = grade([grade_json("ambiguous", "thiếu vùng", "Bạn ở vùng nào?")], score=0.5)
    assert out["retrieval_eval"] == "ambiguous" and out["clarify_question"] == "Bạn ở vùng nào?"
    assert out["grade_feedback"] == "thiếu vùng" and out["grade_skipped"] is False
    [entry] = out["grade_log"]
    assert entry.retrieval_eval == "ambiguous" and entry.clarify_question == "Bạn ở vùng nào?"
    assert entry.missing == "thiếu vùng" and not entry.skipped and entry.top_score == 0.5
    assert "[139264:98]" in llm.seen[0][-1].content


def test_khong_co_reranker_hoac_vong_bi_cat_thi_luon_goi_llm() -> None:
    out, _ = grade([grade_json("correct")], score=0.99, reranker=False)
    assert out["grade_skipped"] is False
    out, llm = grade([grade_json("correct")], score=0.99, truncated=True)
    assert out["grade_skipped"] is False and "bị cắt vì hết ngân sách" in llm.seen[0][-1].content


def test_ngu_canh_rong_la_incorrect() -> None:
    llm = ScriptedChat(replies=[])
    deps = AgentDeps(settings=settings(), retriever=make_retriever([]), llm=llm)
    out = grade_context(new_state("q"), deps)
    assert out["retrieval_eval"] == "incorrect" and llm.seen == []


def test_json_hong_thi_coi_nhu_du() -> None:
    bad = AIMessage(content="không phải json")
    out, _ = grade([bad, bad], score=0.5)
    assert out["retrieval_eval"] == "correct" and out["warnings"][0].startswith("grade_context lỗi")


def test_route_sau_grade() -> None:
    cfg = settings(max_iterations=3, max_tool_calls_total=12)
    s = new_state("q")
    assert route_after_grade({**s, "retrieval_eval": "correct"}, cfg) == "generate"
    assert route_after_grade({**s, "retrieval_eval": "ambiguous"}, cfg) == "expand_or_rewrite"
    last = {**s, "iteration": 2}
    asked = {**last, "retrieval_eval": "ambiguous", "clarify_question": "Bạn ở vùng nào?"}
    assert route_after_grade(asked, cfg) == "ask_user"
    # Deviation #66: mơ hồ mà không thiếu chi tiết nào của người hỏi thì trả lời theo ngữ cảnh đang có
    assert route_after_grade({**last, "retrieval_eval": "ambiguous"}, cfg) == "generate"
    assert route_after_grade({**last, "retrieval_eval": "incorrect"}, cfg) == "finalize"
    assert not can_loop({**s, "tool_call_count": 12}, cfg)


def test_doan_kem_nhan_hieu_luc_theo_thoi_diem_ap_dung() -> None:
    from datetime import date

    old = P.model_copy(
        update={
            "eff_effect": "in_force",
            "superseded_by_doc_id": "183939",
            "eff_from": date(2020, 1, 1),
            "eff_to_inferred": date(2022, 7, 1),
        }
    )
    llm = ScriptedChat(replies=[grade_json("correct")])
    deps = AgentDeps(
        settings=settings(), retriever=make_retriever([]), llm=llm, reranker=Reranker()
    )
    s = new_state("Ngày 30/06/2022 lương tối thiểu vùng I?")
    s.update({"context": [old.model_copy(update={"score": 0.5})], "as_of": date(2022, 6, 30)})
    grade_context(s, deps)
    assert "(văn bản có hiệu lực vào ngày 30/06/2022, nay văn bản đã bị thay thế)" in (
        llm.seen[0][-1].content
    )


def test_cau_hoi_lai_cua_vong_truoc_bi_xoa_khi_vong_nay_khong_hoi_lai() -> None:
    out, _ = grade(
        [grade_json("ambiguous", "thiếu tỷ lệ")],
        score=0.5,
        clarify_question="câu hỏi lại của vòng trước",
    )
    assert out["clarify_question"] is None


# --- L3: Điều luật giao quy định chi tiết mà ngữ cảnh chưa có văn bản hướng dẫn (buổi đo 01/11) ---


def _deleg_deps(replies):
    from tests.tools.fakes import make_context

    llm = ScriptedChat(replies=replies)
    tools = make_context()  # kho mẫu: 145/2020/NĐ-CP (152668) hướng dẫn BLLĐ (139264), mã 9
    deps = AgentDeps(
        settings=settings(), retriever=make_retriever([]), llm=llm, reranker=Reranker(), tools=tools
    )
    return deps, llm


DELEG = Passage.from_chunk(
    make_chunk(
        "139264",
        "46",
        "1. Trợ cấp thôi việc mỗi năm làm việc một nửa tháng tiền lương. 3. Chính phủ quy định chi tiết Điều này.",
        doc_num="45/2019/QH14",
    )
)


def test_dieu_luat_giao_quy_dinh_chi_tiet_ma_thieu_van_ban_huong_dan_thi_mo_ho():
    deps, llm = _deleg_deps([])
    s = new_state("Trợ cấp thôi việc tính thế nào?")
    s.update({"context": [DELEG.model_copy(update={"score": 0.99})]})
    out = grade_context(s, deps)
    assert out["retrieval_eval"] == "ambiguous" and out["clarify_question"] is None
    assert "145/2020/NĐ-CP" in out["grade_feedback"] and llm.seen == []  # tất định, không gọi LLM
    assert route_after_grade({**s, **out}, deps.settings) == "expand_or_rewrite"


def test_da_co_doan_van_ban_huong_dan_hoac_da_qua_vong_dau_thi_cham_nhu_cu():
    guide = Passage.from_chunk(
        make_chunk("152668", "8", "Trợ cấp thôi việc ...", doc_num="145/2020/NĐ-CP")
    )
    deps, _ = _deleg_deps([])
    s = new_state("Trợ cấp thôi việc tính thế nào?")
    s.update({"context": [DELEG.model_copy(update={"score": 0.99}), guide]})
    assert grade_context(s, deps)["retrieval_eval"] == "correct"  # bỏ qua LLM vì điểm cao
    s.update({"context": [DELEG.model_copy(update={"score": 0.99})], "iteration": 1})
    assert grade_context(s, deps)["retrieval_eval"] == "correct"  # chỉ ép một lần, ở vòng đầu


def test_khong_co_engine_thi_khong_kiem_giao_quy_dinh():
    out, _ = grade([], score=0.99, context=[DELEG.model_copy(update={"score": 0.99})])
    assert out["retrieval_eval"] == "correct"


def test_vong_cuoi_mo_ho_cau_tinh_toan_bat_co_bang_thi_sinh_thay_vi_hoi_lai() -> None:
    """Nhánh B (deviation #72): câu tính toán đi generate để thử bảng trường hợp; bảng không đạt thì
    generate trả về ngay và `route_after_generate` vẫn đưa sang hỏi lại."""
    s = new_state("Lương 50.000 đồng/giờ, làm thêm 2 giờ ngày thường được trả bao nhiêu?")
    s.update(retrieval_eval="ambiguous", clarify_question="Bạn làm việc ở đâu?", iteration=2)
    assert route_after_grade(s, settings(calc_table_enabled=True, max_iterations=3)) == "generate"
    assert route_after_grade(s, settings(max_iterations=3)) == "ask_user"
    other = new_state("Mức lương tối thiểu vùng I là bao nhiêu?")
    other.update(retrieval_eval="ambiguous", clarify_question="Bạn làm việc ở đâu?", iteration=2)
    assert (
        route_after_grade(other, settings(calc_table_enabled=True, max_iterations=3)) == "ask_user"
    )
