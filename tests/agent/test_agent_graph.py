"""Graph agentic v0: detect_as_of → retrieve_once → filter_validity → rerank → generate → verify → finalize."""

from __future__ import annotations

from datetime import date

from langgraph.checkpoint.memory import InMemorySaver
from tests.agent.fakes import ScriptedChat, answer_json, settings
from tests.retrieval.fakes import make_chunk

from lawrag.agent.deps import AgentDeps
from lawrag.agent.graph import build_agent_graph, run_question
from lawrag.retrieval.hit import Hit
from lawrag.retrieval.keyword import HybridResult


def chunk(doc_id, doc_num, frm, to, eff):
    c = make_chunk(
        doc_id, "3", f"Mức lương tối thiểu vùng I theo {doc_num}.", doc_num=doc_num, eff_effect=eff
    )
    return c.model_copy(
        update={"metadata": c.metadata.model_copy(update={"eff_from": frm, "eff_to": to})}
    )


OLD = chunk("168670", "74/2024/NĐ-CP", date(2024, 7, 1), date(2026, 1, 1), "expired_total")
NEW = chunk("183939", "293/2025/NĐ-CP", date(2026, 1, 1), None, "in_force")


class StubRetriever:
    def __init__(self):
        self.filters = []

    def candidates(self, query, *, filters=None):
        self.filters.append(filters)
        chunks = [NEW, OLD] if filters is not None and filters.validity == "all" else [NEW]
        return HybridResult(
            hits=[Hit(chunk=c, score=1.0, source="hybrid") for c in chunks],
            expanded_query=query,
            hidden_doc_nums=[],
        )


def build(replies):
    llm = ScriptedChat(replies=replies)
    stub = StubRetriever()
    deps = AgentDeps(settings=settings(), retriever=stub, llm=llm)
    return build_agent_graph(deps, checkpointer=InMemorySaver()), llm, stub


def test_cau_co_ngay_chi_dua_van_ban_co_hieu_luc_ngay_do_toi_generate() -> None:
    graph, llm, stub = build(
        [answer_json("Theo 74/2024/NĐ-CP.", [("168670:3", "Mức lương tối thiểu vùng I")])]
    )
    state = run_question(
        graph, "Ngày 01/07/2024 mức lương tối thiểu vùng I là bao nhiêu?", thread_id="a1"
    )
    assert state["as_of"] == date(2024, 7, 1)
    assert stub.filters[0].validity == "all"
    assert [p.passage_id for p in state["context"]] == ["168670:3"]
    prompt = llm.seen[0][-1].content
    assert "THỜI ĐIỂM ÁP DỤNG: 01/07/2024" in prompt and "183939:3" not in prompt
    assert state["outcome"] == "answered" and state["citations"][0].verified


def test_cau_khong_co_ngay_giu_bo_loc_mac_dinh() -> None:
    graph, _, stub = build(
        [answer_json("Theo 293/2025.", [("183939:3", "Mức lương tối thiểu vùng I")])]
    )
    state = run_question(graph, "Mức lương tối thiểu vùng I là bao nhiêu?", thread_id="a2")
    assert state["as_of"] is None and stub.filters[0] is None
    assert state["outcome"] == "answered"
