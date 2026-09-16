"""self_critique (rẽ nhánh sinh lại / truy xuất thêm / chấp nhận) và ba node kết thúc."""

from __future__ import annotations

from tests.retrieval.fakes import make_chunk

from lawrag.agent.nodes.critique import critique_updates, route_after_critique, self_critique
from lawrag.agent.nodes.finalize import DISCLAIMER, clarify, finalize, refuse, route_after_clarify
from lawrag.agent.state import Citation, Critique, ToolCallRecord, initial_state
from lawrag.config import Settings
from lawrag.tools.base import Passage

P98 = Passage.from_chunk(make_chunk("139264", "98", "Làm thêm giờ ít nhất 150%"))


def drafted(**kw) -> dict:
    s = initial_state("làm thêm giờ?")
    s["standalone_question"] = "Làm thêm giờ ngày thường được trả bao nhiêu?"
    s["context"] = [P98]
    s["retrieved"] = [P98]
    s["draft_answer"] = "Ít nhất 150% [1]."
    s["citations"] = [
        Citation(
            chunk_id="139264:98",
            citation=P98.citation,
            quote="150%",
            verified=True,
            source_url="http://x",
        )
    ]
    s["regenerations"] = 1
    s.update(kw)
    return s


# --- self_critique ----------------------------------------------------------


def test_critique_chua_bam_thi_sinh_lai_mot_lan(make_deps) -> None:
    deps = make_deps([Critique(grounded=False, complete=True, note="thêm số 200% không có")])
    s = drafted()
    s.update(self_critique(s, deps))
    assert route_after_critique(s, deps) == "generate"
    assert "chưa bám" in critique_updates(s, deps)["generation_hint"]

    s["regenerations"] = 2
    assert route_after_critique(s, deps) == "finalize"
    assert "Tự kiểm" in critique_updates(s, deps)["warnings"][0]


def test_critique_thieu_y_thi_truy_xuat_them_neu_con_vong(make_deps) -> None:
    deps = make_deps([Critique(grounded=True, complete=False, note="chưa nói nghỉ bù")])
    s = drafted(iteration=0, tool_call_count=3)
    s.update(self_critique(s, deps))
    assert route_after_critique(s, deps) == "retrieve"
    up = critique_updates(s, deps)
    assert up["iteration"] == 1 and "nghỉ bù" in up["retrieval_hint"]

    s["iteration"] = 2  # hết vòng
    assert route_after_critique(s, deps) == "finalize"


def test_critique_bo_qua_khi_khong_co_ban_nhap(make_deps) -> None:
    deps = make_deps([])
    s = drafted(draft_answer="")
    assert self_critique(s, deps) == {"critique": None}
    assert route_after_critique(s, deps) == "finalize" and deps.llm.calls == []


# --- finalize / refuse / clarify -------------------------------------------


def test_finalize_answered_ghep_can_cu_va_luu_y(make_deps) -> None:
    calls: list[dict] = []
    deps = make_deps([], escalate=calls.append)
    s = drafted(warnings=["cảnh báo hiệu lực", "cảnh báo hiệu lực"])
    out = finalize(s, deps)
    assert out["outcome"] == "answered" and calls == []
    text = out["final_answer"]
    assert text.startswith("Ít nhất 150%") and "Căn cứ:\n- Điều 98" in text and "http://x" in text
    assert text.count("cảnh báo hiệu lực") == 1 and text.endswith(DISCLAIMER)
    assert out["related_docs"][0]["doc_id"] == "139264"


def test_finalize_no_basis_liet_ke_van_ban_va_ghi_leo_thang(make_deps) -> None:
    calls: list[dict] = []
    deps = make_deps([], escalate=calls.append)
    s = drafted(draft_answer="", citations=[], outcome=None)
    s["tool_trace"] = [
        ToolCallRecord(
            name="check_source",
            args={"ref": "Thông tư 9/2030"},
            summary="check_source: exists_not_loaded",
        )
    ]
    out = finalize(s, deps)
    assert out["outcome"] == "no_basis" and out["escalation_reason"] == "missing_document"
    assert (
        "chưa tìm được căn cứ" in out["final_answer"] and "Bộ luật Lao động" in out["final_answer"]
    )
    assert "Thông tư 9/2030" in out["final_answer"]
    assert (
        calls[0]["reason"] == "missing_document"
        and calls[0]["missing_doc_ref"] == "Thông tư 9/2030"
    )
    assert "check_source" in calls[0]["tool_trace"]


def test_finalize_no_basis_khong_co_check_source_la_retrieval_miss(make_deps) -> None:
    calls: list[dict] = []
    deps = make_deps([], escalate=calls.append)
    out = finalize(drafted(draft_answer="", citations=[]), deps)
    assert out["escalation_reason"] == "retrieval_miss" and calls[0]["reason"] == "retrieval_miss"


def test_refuse_va_clarify_khi_tat_hitl(make_deps) -> None:
    deps = make_deps([], settings=Settings(hitl_enabled=False))
    s = initial_state("mua đất")
    s["route_reason"] = "đất đai"
    out = refuse(s, deps)
    assert out["outcome"] == "refused" and "đất đai" in out["final_answer"]

    s = initial_state("bị đuổi việc")
    s["clarify_question"] = "Chấm dứt theo hình thức nào?"
    out = clarify(s, deps)
    assert out["outcome"] == "clarify" and out["final_answer"] == "Chấm dứt theo hình thức nào?"
    s.update(out)
    assert route_after_clarify(s) == "end"


def test_route_after_clarify_theo_giai_doan() -> None:
    s = initial_state("x")
    s["clarification"] = "công ty cho nghỉ"
    assert route_after_clarify(s) == "intake"
    s["retrieval_eval"] = "ambiguous"
    assert route_after_clarify(s) == "retrieve"
