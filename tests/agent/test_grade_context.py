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
    assert route_after_grade({**last, "retrieval_eval": "ambiguous"}, cfg) == "ask_user"
    assert route_after_grade({**last, "retrieval_eval": "incorrect"}, cfg) == "finalize"
    assert not can_loop({**s, "tool_call_count": 12}, cfg)
