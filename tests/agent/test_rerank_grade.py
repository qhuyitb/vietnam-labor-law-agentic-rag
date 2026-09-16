"""Node rerank (khử trùng, chấm lại, cắt) và grade_context (ngưỡng bỏ qua LLM, ba mức)."""

from __future__ import annotations

from tests.retrieval.fakes import make_chunk

from lawrag.agent.nodes.grade import Grade, grade_context
from lawrag.agent.nodes.rerank import rerank
from lawrag.agent.state import initial_state
from lawrag.config import Settings
from lawrag.tools.base import Passage

P98 = Passage.from_chunk(make_chunk("139264", "98", "Người lao động làm thêm giờ được trả lương"))
P46 = Passage.from_chunk(make_chunk("139264", "46", "Trợ cấp thôi việc nửa tháng lương"))
P5 = Passage.from_chunk(
    make_chunk("152668", "5", "Nghị định về hợp đồng", doc_num="145/2020/NĐ-CP")
)


def state_with(context, question="làm thêm giờ trả lương") -> dict:
    s = initial_state(question)
    s["standalone_question"] = question
    s["context"] = context
    return s


def test_rerank_xep_theo_diem_va_cat(make_deps) -> None:
    deps = make_deps([], settings=Settings(rerank_keep=2, hitl_enabled=False))
    out = rerank(state_with([P46, P5, P98]), deps)
    assert [p.chunk_id for p in out["context"]] == ["139264:98", "139264:46"]
    assert out["context"][0].score is not None and out["context"][0].score > out["context"][1].score


def test_rerank_khong_co_reranker_thi_giu_thu_tu(make_deps) -> None:
    deps = make_deps([], reranker=None, settings=Settings(rerank_keep=2, hitl_enabled=False))
    out = rerank(state_with([P46, P5, P98]), deps)
    assert [p.chunk_id for p in out["context"]] == ["139264:46", "152668:5"]
    assert rerank(state_with([]), deps)["context"] == []


def test_grade_bo_qua_llm_khi_diem_vuot_nguong(make_deps) -> None:
    deps = make_deps([], grade_skip_threshold=2.0)
    top = P98.model_copy(update={"score": 3.0})
    out = grade_context(state_with([top]), deps)
    assert out["retrieval_eval"] == "sufficient" and "bỏ qua" in out["grade_reason"]
    assert deps.llm.calls == []


def test_grade_goi_llm_khi_duoi_nguong_va_chuan_hoa_missing_kind(make_deps) -> None:
    deps = make_deps(
        [Grade(level="ambiguous", missing_kind="none", reason="thiếu mức cụ thể")],
        grade_skip_threshold=5.0,
    )
    out = grade_context(state_with([P98.model_copy(update={"score": 1.0})]), deps)
    assert out["retrieval_eval"] == "ambiguous" and out["missing_kind"] == "phrasing"
    assert "Điều 98" in deps.llm.calls[0][-1].content

    deps = make_deps([Grade(level="sufficient", missing_kind="cross_reference")])
    out = grade_context(state_with([P98]), deps)
    assert out["retrieval_eval"] == "sufficient" and out["missing_kind"] == "none"


def test_grade_ngu_canh_rong_khong_hoi_llm(make_deps) -> None:
    deps = make_deps([])
    out = grade_context(state_with([]), deps)
    assert out["retrieval_eval"] == "unusable" and out["missing_kind"] == "phrasing"
    s = state_with([])
    s["iteration"] = 2
    assert grade_context(s, deps)["missing_kind"] == "scope"
    assert deps.llm.calls == []
