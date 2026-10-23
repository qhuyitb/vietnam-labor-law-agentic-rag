"""Node retrieve_queries: câu độc lập + câu hỏi con, gộp và khử trùng."""

from __future__ import annotations

from datetime import date

from tests.agent.fakes import settings
from tests.retrieval.fakes import make_chunk

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.retrieve import retrieve_queries
from lawrag.agent.state import new_state
from lawrag.retrieval.hit import Hit
from lawrag.retrieval.keyword import HybridResult

A = make_chunk("1", "10", "Đoạn A", doc_num="1/2020/NĐ-CP")
B = make_chunk("2", "20", "Đoạn B", doc_num="2/2020/NĐ-CP")


class Stub:
    def __init__(self, by_query, hidden=()):
        self.by_query, self.hidden, self.calls = by_query, list(hidden), []

    def candidates(self, query, *, filters=None):
        self.calls.append((query, filters))
        chunks = self.by_query.get(query, [])
        return HybridResult(
            hits=[Hit(chunk=c, score=1.0, source="hybrid") for c in chunks],
            expanded_query=query,
            hidden_doc_nums=self.hidden,
        )


def state(standalone, subs, **kw):
    s = new_state("câu gốc")
    s.update({"standalone_question": standalone, "sub_questions": subs, **kw})
    return s


def deps(stub, **over):
    return AgentDeps(settings=settings(**over), retriever=stub, llm=None)


def test_moi_truy_van_mot_luot_va_gop_khu_trung() -> None:
    stub = Stub({"chính": [A], "con 1": [A, B], "con 2": [B]})
    out = retrieve_queries(state("chính", ["con 1", "CON 1 ", "con 2", "chính"]), deps(stub))
    assert [q for q, _ in stub.calls] == ["chính", "con 1", "con 2"]
    assert [p.passage_id for p in out["retrieved"]] == ["1:10", "2:20"]
    assert [r.args["query"] for r in out["tool_trace"]] == ["chính", "con 1", "con 2"]
    assert out["tool_call_count"] == 3
    assert out["warnings"] == []
    assert out["passage_query"] == {"1:10": 0, "2:20": 1}


def test_tran_tong_so_luot_tool() -> None:
    stub = Stub({})
    out = retrieve_queries(
        state("chính", ["a", "b", "c"], tool_call_count=10), deps(stub, max_tool_calls_total=12)
    )
    assert [q for q, _ in stub.calls] == ["chính", "a"]
    assert out["tool_call_count"] == 12
    assert out["warnings"] == ["không tìm thấy đoạn nào cho câu hỏi"]


def test_as_of_va_canh_bao_an_khu_trung() -> None:
    stub = Stub({"chính": [A]}, hidden=["9/2019/NĐ-CP"])
    out = retrieve_queries(state("chính", ["con"], as_of=date(2024, 7, 1)), deps(stub))
    assert all(f.validity == "all" for _, f in stub.calls)
    assert out["warnings"] == ["văn bản được hỏi bị bộ lọc hiệu lực ẩn: 9/2019/NĐ-CP"]
    assert all(r.args["as_of"] == "2024-07-01" for r in out["tool_trace"])


def test_het_ngan_sach_van_chay_cau_doc_lap() -> None:
    stub = Stub({"chính": [A], "a": [B]})
    for used in (12, 13):
        stub.calls.clear()
        out = retrieve_queries(
            state("chính", ["a"], tool_call_count=used), deps(stub, max_tool_calls_total=12)
        )
        assert [q for q, _ in stub.calls] == ["chính"]
        assert out["tool_call_count"] == used + 1
        assert out["passage_query"] == {"1:10": 0}
