"""Bước kết thúc: answered / no_basis / refused / clarify và nối lịch sử hội thoại."""

from __future__ import annotations

from tests.retrieval.fakes import make_chunk

from lawrag.agent.nodes.finalize import NO_BASIS_NOTE, finalize
from lawrag.agent.nodes.intake import refusal_message
from lawrag.agent.state import MAX_HISTORY_TURNS, ChatTurn, Citation, new_state
from lawrag.tools.base import Passage

P = Passage.from_chunk(make_chunk("139264", "98", "150%", doc_num="45/2019/QH14"))
OK = Citation(passage_id=P.passage_id, doc_id="139264", quote="150%", verified=True)
UNCHECKED = Citation(passage_id=P.passage_id, doc_id="139264", quote="150%")


def state(**kw):
    s = new_state("q")
    s.update({"context": [P], "draft_answer": "Ít nhất 150%.", "has_basis": True, **kw})
    return s


def test_answered_khi_co_can_cu() -> None:
    out = finalize(state(citations=[OK]), verify=True)
    assert out["outcome"] == "answered" and out["final_answer"] == "Ít nhất 150%."


def test_khong_verify_thi_trich_dan_chua_kiem_van_answered() -> None:
    assert finalize(state(citations=[UNCHECKED]), verify=False)["outcome"] == "answered"


def test_no_basis_khi_context_rong() -> None:
    out = finalize(state(context=[], draft_answer=""), verify=False)
    assert out["outcome"] == "no_basis" and out["final_answer"].startswith(NO_BASIS_NOTE)
    assert out["escalation_reason"] == "không truy xuất được đoạn nào"
    assert out["related_docs"] == []


def test_no_basis_khi_mo_hinh_bao_khong_du_can_cu() -> None:
    out = finalize(state(has_basis=False, draft_answer="Ngữ cảnh không nói về X."), verify=False)
    assert out["outcome"] == "no_basis"
    assert out["related_docs"] == ["45/2019/QH14"]
    assert "Ngữ cảnh không nói về X." in out["final_answer"]


def test_no_basis_khi_verify_khong_con_trich_dan_nao() -> None:
    out = finalize(state(citations=[]), verify=True)
    assert out["outcome"] == "no_basis"
    assert out["escalation_reason"] == "không còn trích dẫn nào kiểm chứng được"
    assert "Ít nhất 150%." not in out["final_answer"]
    assert out["final_answer"].startswith(NO_BASIS_NOTE) and "45/2019/QH14" in out["final_answer"]


def test_refused_out_of_scope_va_chitchat() -> None:
    s = new_state("Mua đất?")
    s.update({"route_label": "refuse", "refuse_kind": "out_of_scope"})
    out = finalize(s, verify=True)
    assert out["outcome"] == "refused" and out["final_answer"] == refusal_message("out_of_scope")
    assert out["escalation_reason"] == "out_of_scope" and out["related_docs"] == []
    s.update({"refuse_kind": "chitchat"})
    out = finalize(s, verify=True)
    assert out["final_answer"] == refusal_message("chitchat") and out["escalation_reason"] is None


def test_clarify_tra_cau_hoi_lai() -> None:
    s = new_state("Bị đuổi việc?")
    s.update({"route_label": "clarify", "clarify_question": "Bạn bị sa thải hay hết hạn hợp đồng?"})
    out = finalize(s, verify=True)
    assert out["outcome"] == "clarify"
    assert out["final_answer"] == "Bạn bị sa thải hay hết hạn hợp đồng?"


def test_refuse_khong_co_refuse_kind_thi_la_ngoai_pham_vi() -> None:
    s = new_state("Mua đất?")
    s.update({"route_label": "refuse", "refuse_kind": None})
    out = finalize(s, verify=True)
    assert out["final_answer"] == refusal_message("out_of_scope")
    assert out["escalation_reason"] == "out_of_scope"


def test_moi_nhanh_noi_luot_hoi_va_tra_loi_vao_lich_su() -> None:
    clarify = new_state("Bị đuổi việc?")
    clarify.update({"route_label": "clarify", "clarify_question": "Bạn bị sa thải?"})
    for s in (state(citations=[OK]), state(context=[], draft_answer=""), clarify):
        out = finalize(s, verify=True)
        assert out["chat_history"][-2:] == [
            ChatTurn(role="user", content=s["question"]),
            ChatTurn(role="assistant", content=out["final_answer"]),
        ]


def test_lich_su_chi_giu_cac_luot_cuoi() -> None:
    old = [ChatTurn(role="user", content=f"cũ {i}") for i in range(MAX_HISTORY_TURNS)]
    s = state(citations=[OK])
    s["chat_history"] = old
    history = finalize(s, verify=True)["chat_history"]
    assert len(history) == MAX_HISTORY_TURNS
    assert history[0].content == "cũ 2" and history[-1].content == "Ít nhất 150%."
