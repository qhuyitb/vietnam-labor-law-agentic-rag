"""Node expand_or_rewrite: chọn nguyên nhân, giao việc, bỏ ngữ cảnh khi không dùng được."""

from __future__ import annotations

from langchain_core.messages import AIMessage
from tests.agent.fakes import ScriptedChat, expand_json, make_retriever, settings
from tests.retrieval.fakes import make_chunk

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.expand_or_rewrite import expand_or_rewrite
from lawrag.agent.state import Critique, new_state
from lawrag.tools.base import Passage

P = Passage.from_chunk(
    make_chunk("139264", "105", "Chính phủ quy định chi tiết", doc_num="45/2019/QH14")
)


def expand(replies, **fields):
    llm = ScriptedChat(replies=replies)
    deps = AgentDeps(settings=settings(), retriever=make_retriever([]), llm=llm)
    s = new_state("Rút ngắn thời giờ làm việc thế nào?")
    s.update({"context": [P], "retrieved": [P], "draft_answer": "nháp", **fields})
    return expand_or_rewrite(s, deps), llm


def test_mo_ho_do_tham_chieu_cheo_giu_ngu_canh() -> None:
    out, llm = expand(
        [
            expand_json(
                "cross_reference", ["Nghị định hướng dẫn Điều 105", "Nghị định hướng dẫn Điều 105"]
            )
        ],
        retrieval_eval="ambiguous",
        grade_feedback="chỉ nói Chính phủ quy định",
    )
    assert out["missing_kind"] == "cross_reference"
    assert out["retrieval_tasks"] == ["Nghị định hướng dẫn Điều 105"]
    assert out["iteration"] == 1 and out["draft_answer"] is None
    assert "retrieved" not in out
    prompt = llm.seen[0][-1].content
    assert (
        "ĐÁNH GIÁ: ambiguous. Thiếu: chỉ nói Chính phủ quy định" in prompt
        and "[139264:105]" in prompt
    )


def test_khong_dung_duoc_thi_bo_ngu_canh_cu() -> None:
    out, _ = expand([expand_json("scope", ["Tìm bằng keyword_search"])], retrieval_eval="incorrect")
    assert out["retrieved"] is None and out["context"] == [] and out["validated"] == []


def test_tu_self_critique_dung_nhan_xet_cua_critique() -> None:
    critique = Critique(grounded="full", complete=False, feedback="Thiếu mức vùng II.")
    _, llm = expand(
        [expand_json("phrasing", ["vùng II"])], retrieval_eval="correct", critique=critique
    )
    assert "câu trả lời chưa đầy đủ. Thiếu: Thiếu mức vùng II." in llm.seen[0][-1].content


def test_json_hong_thi_tra_lai_cau_doc_lap() -> None:
    bad = AIMessage(content="x")
    out, _ = expand([bad, bad], retrieval_eval="ambiguous")
    assert out["missing_kind"] == "scope"
    assert out["retrieval_tasks"] == ["Rút ngắn thời giờ làm việc thế nào?"]
    assert out["warnings"][0].startswith("expand_or_rewrite lỗi")
