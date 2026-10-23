"""Node self_critique và cạnh điều kiện sau nó."""

from __future__ import annotations

from tests.agent.fakes import ScriptedChat, critique_json, make_retriever, settings
from tests.retrieval.fakes import make_chunk

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.self_critique import route_after_critique, self_critique
from lawrag.agent.state import Calculation, Critique, new_state
from lawrag.tools.base import Passage

P = Passage.from_chunk(make_chunk("139264", "98", "ít nhất bằng 150%", doc_num="45/2019/QH14"))


def critique(replies, **fields):
    llm = ScriptedChat(replies=replies)
    deps = AgentDeps(settings=settings(), retriever=make_retriever([]), llm=llm)
    s = new_state("Làm thêm giờ ngày thường?")
    s.update({"context": [P], "draft_answer": "Ít nhất 150%.", "has_basis": True, **fields})
    return self_critique(s, deps), llm


def test_goi_llm_voi_ngu_canh_cau_tra_loi_va_ket_qua_tinh() -> None:
    calc = Calculation(
        expression="a * 150%",
        variables={"a": 100},
        passage_id="139264:98",
        doc_id="139264",
        result_text="150",
    )
    out, llm = critique([critique_json()], calculations=[calc])
    assert out["critique"].grounded == "full"
    prompt = llm.seen[0][-1].content
    assert "Ít nhất 150%." in prompt and "[passage_id=139264:98]" in prompt and "= 150" in prompt


def test_khong_du_can_cu_thi_khong_goi_llm() -> None:
    out, llm = critique([], has_basis=False)
    assert out["critique"].grounded == "none" and llm.seen == []


def test_route_sau_critique() -> None:
    cfg = settings(max_iterations=3)
    s = {**new_state("q"), "has_basis": True}
    ok = Critique(grounded="full", complete=True)
    partial = Critique(grounded="partial", complete=True, feedback="x")
    incomplete = Critique(grounded="full", complete=False, feedback="x")
    assert route_after_critique({**s, "critique": ok}, cfg) == "finalize"
    assert route_after_critique({**s, "critique": partial}, cfg) == "generate"
    assert route_after_critique({**s, "critique": partial, "critique_rounds": 1}, cfg) == "finalize"
    assert route_after_critique({**s, "critique": incomplete}, cfg) == "expand_or_rewrite"
    assert route_after_critique({**s, "critique": incomplete, "iteration": 2}, cfg) == "finalize"
    none = Critique(grounded="none", complete=False)
    assert (
        route_after_critique({**s, "has_basis": False, "critique": none}, cfg)
        == "expand_or_rewrite"
    )
