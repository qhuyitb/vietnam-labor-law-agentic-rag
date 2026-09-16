"""Node expand_or_rewrite: ba nhánh theo lý do thiếu, tăng vòng, gợi ý cho vòng sau."""

from __future__ import annotations

from tests.retrieval.fakes import make_chunk

from lawrag.agent.nodes.expand import Rewrite, expand_or_rewrite
from lawrag.agent.state import ToolCallRecord, initial_state
from lawrag.tools.base import Passage


def state_with(level: str, kind: str, context=None) -> dict:
    s = initial_state("bị đuổi việc có được đền bù")
    s["standalone_question"] = "Người lao động bị chấm dứt hợp đồng có được bồi thường không?"
    s["retrieval_eval"] = level
    s["missing_kind"] = kind
    s["grade_reason"] = "thiếu mức bồi thường"
    s["context"] = context or []
    s["tool_trace"] = [ToolCallRecord(name="search_legal", args={"query": "đuổi việc đền bù"})]
    return s


def test_tham_chieu_cheo_gom_van_ban_lien_quan_va_giu_ngu_canh(make_deps) -> None:
    deps = make_deps([])
    ctx = [Passage.from_chunk(make_chunk("139264", "46", "Trợ cấp thôi việc"))]
    out = expand_or_rewrite(state_with("ambiguous", "cross_reference", ctx), deps)
    assert out["iteration"] == 1
    hint = out["retrieval_hint"]
    assert "tham chiếu chéo" in hint and "152668" in hint and "CHƯA có trong kho" in hint
    assert "retrieved" not in out and "context" not in out  # giữ nguyên ngữ cảnh
    assert deps.llm.calls == []


def test_dien_dat_thi_llm_viet_lai_truy_van(make_deps) -> None:
    deps = make_deps(
        [
            Rewrite(
                queries=["đơn phương chấm dứt hợp đồng trái pháp luật bồi thường", "  ", "sa thải"]
            )
        ]
    )
    out = expand_or_rewrite(state_with("ambiguous", "phrasing"), deps)
    assert out["iteration"] == 1
    assert (
        '"đơn phương chấm dứt hợp đồng trái pháp luật bồi thường" | "sa thải"'
        in out["retrieval_hint"]
    )
    # Prompt kể lại truy vấn đã thử để không lặp
    assert "đuổi việc đền bù" in deps.llm.calls[0][-1].content

    deps = make_deps([Rewrite(queries=[])])
    assert (
        "thuật ngữ"
        in expand_or_rewrite(state_with("ambiguous", "phrasing"), deps)["retrieval_hint"]
    )


def test_khong_dung_duoc_thi_bo_ngu_canh_va_goi_y_doi_tool(make_deps) -> None:
    deps = make_deps([])
    s = state_with(
        "unusable", "scope", [Passage.from_chunk(make_chunk("999", "1", "Luật đất đai"))]
    )
    s["needs_history"] = True
    s["iteration"] = 1
    out = expand_or_rewrite(s, deps)
    assert out["iteration"] == 2 and out["retrieved"] is None and out["context"] == []
    assert "keyword_search" in out["retrieval_hint"] and "validity='all'" in out["retrieval_hint"]
