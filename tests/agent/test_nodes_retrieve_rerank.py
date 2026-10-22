"""Hai node đầu của bản cơ sở: truy xuất một lần và rerank."""

from __future__ import annotations

from tests.agent.fakes import ScriptedChat, make_retriever, settings
from tests.retrieval.fakes import FakeReranker, make_chunk

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.rerank import rerank
from lawrag.agent.nodes.retrieve import query_of, retrieve_once
from lawrag.agent.state import new_state
from lawrag.tools.base import Passage

CHUNKS = [
    make_chunk("139264", "98", "Người lao động làm thêm giờ được trả lương ít nhất 150%."),
    make_chunk("139264", "105", "Thời giờ làm việc bình thường không quá 08 giờ trong 01 ngày."),
    make_chunk("139264", "113", "Người lao động được nghỉ hằng năm 12 ngày làm việc."),
    make_chunk("139264", "25", "Thời gian thử việc không quá 60 ngày."),
]


def deps(reranker=None, **kw) -> AgentDeps:
    return AgentDeps(
        settings=settings(**kw),
        retriever=make_retriever(CHUNKS),
        llm=ScriptedChat(),
        reranker=reranker,
    )


def test_query_of_uu_tien_cau_doc_lap() -> None:
    state = new_state("nó tính sao?")
    assert query_of(state) == "nó tính sao?"
    state["standalone_question"] = "Lương làm thêm giờ tính thế nào?"
    assert query_of(state) == "Lương làm thêm giờ tính thế nào?"


def test_retrieve_once_ghi_retrieved_va_trace() -> None:
    out = retrieve_once(new_state("làm thêm giờ được trả lương bao nhiêu"), deps())
    assert out["retrieved"] and all(isinstance(p, Passage) for p in out["retrieved"])
    assert out["retrieved"][0].passage_id == "139264:98"
    assert out["tool_call_count"] == 1
    assert out["tool_trace"][0].name == "search_legal"
    assert out["tool_trace"][0].passages == len(out["retrieved"])


def test_retrieve_once_khong_ra_doan_nao_thi_canh_bao() -> None:
    out = retrieve_once(new_state("xyzxyz qwqwqw"), deps())
    if not out["retrieved"]:
        assert any("không tìm thấy" in w for w in out["warnings"])


def test_rerank_giu_rerank_keep_va_sap_theo_diem() -> None:
    d = deps(reranker=FakeReranker(), rerank_keep=2)
    state = new_state("nghỉ hằng năm bao nhiêu ngày làm việc")
    state["retrieved"] = [Passage.from_chunk(c) for c in CHUNKS]
    out = rerank(state, d)
    assert len(out["context"]) == 2
    assert out["context"][0].passage_id == "139264:113"
    assert out["context"][0].score >= out["context"][1].score


def test_rerank_khu_trung_passage_id() -> None:
    d = deps(reranker=FakeReranker())
    state = new_state("thử việc")
    p = Passage.from_chunk(CHUNKS[3])
    state["retrieved"] = [p, p, Passage.from_chunk(CHUNKS[0])]
    ids = [x.passage_id for x in rerank(state, d)["context"]]
    assert ids.count("139264:25") == 1


def test_rerank_khong_co_reranker_thi_giu_thu_tu() -> None:
    d = deps(reranker=None, rerank_keep=2)
    state = new_state("bất kỳ")
    state["retrieved"] = [Passage.from_chunk(c) for c in CHUNKS]
    assert [p.passage_id for p in rerank(state, d)["context"]] == ["139264:98", "139264:105"]


def test_rerank_rong_thi_context_rong() -> None:
    state = new_state("bất kỳ")
    state["retrieved"] = []
    assert rerank(state, deps(reranker=FakeReranker()))["context"] == []
