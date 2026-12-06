"""Bước kết thúc: answered / no_basis / refused / clarify và nối lịch sử hội thoại."""

from __future__ import annotations

from tests.retrieval.fakes import make_chunk

from lawrag.agent.nodes.finalize import (
    MAX_CHITCHAT_CHARS,
    MISSING_NOTE,
    NO_BASIS_NOTE,
    finalize,
)
from lawrag.agent.nodes.intake import refusal_message
from lawrag.agent.state import (
    MAX_HISTORY_TURNS,
    ChatTurn,
    Citation,
    Critique,
    MissingDoc,
    new_state,
)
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
    assert out["escalation_reason"] == "retrieval_miss"
    assert out["warnings"] == ["không đủ căn cứ: không truy xuất được đoạn nào"]
    assert out["related_docs"] == []


def test_no_basis_khi_mo_hinh_bao_khong_du_can_cu() -> None:
    out = finalize(state(has_basis=False, draft_answer="Ngữ cảnh không nói về X."), verify=False)
    assert out["outcome"] == "no_basis"
    assert out["related_docs"] == ["45/2019/QH14"]
    assert "Ngữ cảnh không nói về X." in out["final_answer"]


def test_no_basis_khi_verify_khong_con_trich_dan_nao() -> None:
    out = finalize(state(citations=[]), verify=True)
    assert out["outcome"] == "no_basis"
    assert out["escalation_reason"] == "retrieval_miss"
    assert out["warnings"] == ["không đủ căn cứ: không còn trích dẫn nào kiểm chứng được"]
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


def test_thieu_van_ban_trong_kho_neu_ro_kem_link() -> None:
    missing = MissingDoc(
        ref="999/2020/NĐ-CP",
        doc_num="999/2020/NĐ-CP",
        title="Nghị định 999/2020/NĐ-CP",
        url="https://vbpl.vn/x--99123",
    )
    s = state(context=[], draft_answer=None, missing_docs=[missing])
    out = finalize(s, verify=True)
    assert out["outcome"] == "no_basis" and out["escalation_reason"] == "missing_document"
    assert MISSING_NOTE in out["final_answer"] and "https://vbpl.vn/x--99123" in out["final_answer"]


def test_mo_ho_het_vong_chua_hoi_thi_clarify_da_hoi_thi_no_basis() -> None:
    s = state(draft_answer=None, retrieval_eval="ambiguous", clarify_question="Vùng nào?")
    out = finalize(s, verify=True)
    assert out["outcome"] == "clarify" and out["final_answer"] == "Vùng nào?"
    out = finalize({**s, "clarifications": 1}, verify=True)
    assert out["outcome"] == "no_basis" and out["escalation_reason"] == "retrieval_miss"


def test_khong_dung_duoc_het_vong_thi_no_basis() -> None:
    out = finalize(state(draft_answer=None, retrieval_eval="incorrect", iteration=2), verify=True)
    assert out["outcome"] == "no_basis"
    assert out["warnings"] == ["không đủ căn cứ: ngữ cảnh không dùng được sau 3 vòng truy xuất"]


def test_self_critique_khong_bam_thi_no_basis_bam_mot_phan_thi_canh_bao() -> None:
    none = Critique(grounded="none", complete=False, feedback="bịa")
    out = finalize(state(citations=[OK], critique=none), verify=True)
    assert out["outcome"] == "no_basis" and "Ít nhất 150%." not in out["final_answer"]
    partial = Critique(grounded="partial", complete=True, feedback="Có ý ngoài ngữ cảnh.")
    out = finalize(state(citations=[OK], critique=partial), verify=True)
    assert out["outcome"] == "answered" and out["final_answer"] == "Ít nhất 150%."
    assert out["warnings"] == ["câu trả lời có thể chưa đầy đủ: Có ý ngoài ngữ cảnh."]


def test_answered_luu_session_context_con_nhanh_khac_khong_ghi_de() -> None:
    out = finalize(state(citations=[OK]), verify=True)
    assert out["session_context"] == [P]
    refuse = new_state("chào bạn")
    refuse.update(
        {
            "route_label": "refuse",
            "refuse_kind": "chitchat",
            "chitchat_reply": "Chào bạn, mình hỗ trợ tra cứu luật lao động!",
        }
    )
    out_chat = finalize(refuse, verify=True)
    assert out_chat["final_answer"] == "Chào bạn, mình hỗ trợ tra cứu luật lao động!"
    assert "session_context" not in out_chat
    # out_of_scope luôn dùng mẫu cố định kể cả khi chitchat_reply lỡ có giá trị
    oos = new_state("Chủ tịch nước tên gì?")
    oos.update(
        {
            "route_label": "refuse",
            "refuse_kind": "out_of_scope",
            "chitchat_reply": "không được dùng",
        }
    )
    assert finalize(oos, verify=True)["final_answer"] == refusal_message("out_of_scope")


def test_chitchat_reply_qua_dai_thi_dung_cau_co_dinh() -> None:
    chat = new_state("bạn là ai")
    chat.update(
        {
            "route_label": "refuse",
            "refuse_kind": "chitchat",
            "chitchat_reply": "x" * (MAX_CHITCHAT_CHARS + 1),
        }
    )
    assert finalize(chat, verify=True)["final_answer"] == refusal_message("chitchat")
    chat["chitchat_reply"] = "x" * MAX_CHITCHAT_CHARS
    assert finalize(chat, verify=True)["final_answer"] == "x" * MAX_CHITCHAT_CHARS


def test_chitchat_reply_co_noi_dung_luat_thi_dung_cau_co_dinh() -> None:
    """chitchat_reply không qua bước kiểm nào: có dấu hiệu quy định (Điều, khoản, số hiệu, tiền, tỷ
    lệ) thì quay về câu cố định, để không có nhánh trả lời luật bằng kiến thức nội tại."""
    leaks = [
        "Theo Điều 98 Bộ luật Lao động, làm thêm giờ ngày thường được trả ít nhất 150% lương.",
        "Thời gian thử việc tối đa 180 ngày theo khoản 1 điều 25.",
        "Mức lương tối thiểu vùng I là 4.960.000 đồng/tháng.",
        "Bạn xem Nghị định 145/2020/NĐ-CP nhé.",
        "Người lao động đóng 8% vào quỹ hưu trí.",
    ]
    chat = new_state("hỏi gì đó")
    chat.update({"route_label": "refuse", "refuse_kind": "chitchat"})
    for reply in leaks:
        chat["chitchat_reply"] = reply
        assert finalize(chat, verify=True)["final_answer"] == refusal_message("chitchat"), reply
    # câu xã giao bình thường, kể cả nhắc "Điều/Khoản" chung chung và năm, vẫn giữ
    ok = (
        "Chào bạn! Mình là trợ lý tra cứu pháp luật lao động Việt Nam, dữ liệu từ vbpl.vn, trả "
        "lời kèm trích dẫn Điều, Khoản để bạn đối chiếu."
    )
    chat["chitchat_reply"] = ok
    assert finalize(chat, verify=True)["final_answer"] == ok
