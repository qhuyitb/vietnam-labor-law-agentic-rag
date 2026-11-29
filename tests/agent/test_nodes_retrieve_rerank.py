"""Hai node đầu của bản cơ sở: truy xuất một lần và rerank."""

from __future__ import annotations

from tests.agent.fakes import ScriptedChat, make_retriever, settings
from tests.retrieval.fakes import FakeReranker, make_chunk

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.rerank import rerank
from lawrag.agent.nodes.retrieve import query_of, retrieve_once
from lawrag.agent.state import Calculation, new_state
from lawrag.retrieval.keyword import HybridResult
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
    assert out["tool_trace"][0].passage_ids == [p.passage_id for p in out["retrieved"]]


class StubRetriever:
    """Retriever giả trả một `HybridResult` viết sẵn và ghi lại bộ lọc mỗi lần gọi."""

    def __init__(self, result: HybridResult) -> None:
        self._result = result
        self.filters: list[object] = []

    def candidates(self, query: str, *, filters=None, **_: object) -> HybridResult:
        self.filters.append(filters)
        return self._result


def stub_deps(result: HybridResult) -> AgentDeps:
    return AgentDeps(
        settings=settings(), retriever=StubRetriever(result), llm=ScriptedChat(), reranker=None
    )


def test_retrieve_once_khong_ra_doan_nao_thi_canh_bao() -> None:
    out = retrieve_once(
        new_state("xyzxyz qwqwqw"),
        stub_deps(HybridResult(hits=[], expanded_query="xyzxyz qwqwqw", hidden_doc_nums=[])),
    )
    assert out["retrieved"] == []
    assert any("không tìm thấy" in w for w in out["warnings"])
    assert out["tool_trace"][0].passages == 0


def test_retrieve_once_van_ban_bi_loc_hieu_luc_thi_canh_bao_so_hieu() -> None:
    result = HybridResult(hits=[], expanded_query="bhxh", hidden_doc_nums=["27/2014/NĐ-CP"])
    out = retrieve_once(new_state("bhxh"), stub_deps(result))
    assert any("27/2014/NĐ-CP" in w for w in out["warnings"])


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


def test_retrieve_once_co_as_of_thi_tim_ca_van_ban_het_hieu_luc() -> None:
    from datetime import date

    d = stub_deps(HybridResult(hits=[], expanded_query="q", hidden_doc_nums=[]))
    state = new_state("Ngày 01/07/2024 lương tối thiểu?")
    state["as_of"] = date(2024, 7, 1)
    out = retrieve_once(state, d)
    assert d.retriever.filters[-1].validity == "all"
    assert d.retriever.filters[-1].as_of == date(2024, 7, 1)
    assert out["tool_trace"][0].args["as_of"] == "2024-07-01"


def test_retrieve_once_khong_as_of_thi_giu_bo_loc_mac_dinh() -> None:
    d = stub_deps(HybridResult(hits=[], expanded_query="q", hidden_doc_nums=[]))
    out = retrieve_once(new_state("Lương làm thêm giờ?"), d)
    assert d.retriever.filters[-1] is None
    assert "as_of" not in out["tool_trace"][0].args


def test_rerank_doc_tu_validated_khi_duoc_chi_dinh() -> None:
    d = deps(reranker=None, rerank_keep=5)
    state = new_state("bất kỳ")
    state["retrieved"] = [Passage.from_chunk(c) for c in CHUNKS]
    state["validated"] = [Passage.from_chunk(CHUNKS[2])]
    assert [p.passage_id for p in rerank(state, d, source="validated")["context"]] == ["139264:113"]
    assert len(rerank(state, d)["context"]) == 4


def test_rerank_giu_doan_chua_cong_thuc_cua_calculate() -> None:
    d = deps(reranker=None, rerank_keep=2)
    state = new_state("bất kỳ")
    state["retrieved"] = [Passage.from_chunk(c) for c in CHUNKS]
    state["calculations"] = [
        Calculation(
            expression="a",
            variables={"a": 1},
            passage_id="139264:25",
            doc_id="139264",
            result_text="1",
        )
    ]
    ids = [p.passage_id for p in rerank(state, d)["context"]]
    assert ids == ["139264:98", "139264:105", "139264:25"]


def _hinted(chunk) -> Passage:
    return Passage.from_chunk(chunk).model_copy(
        update={"validity_hint": "hướng dẫn văn bản đã hết"}
    )


def test_rerank_khong_as_of_day_doan_can_kiem_hieu_luc_xuong_sau() -> None:
    # Buổi đo 29/11, q2-29 và q2-51: thông tư cũ có validity_hint lấn chỗ BLLĐ 2019 trong ngữ cảnh
    d = deps(reranker=FakeReranker(), rerank_keep=2)
    state = new_state("nghỉ hằng năm bao nhiêu ngày làm việc")
    state["validated"] = [_hinted(CHUNKS[2])] + [Passage.from_chunk(c) for c in CHUNKS[:2]]
    ids = [p.passage_id for p in rerank(state, d, source="validated")["context"]]
    assert "139264:113" not in ids
    assert len(ids) == 2


def test_rerank_khong_as_of_toan_doan_can_kiem_thi_van_giu() -> None:
    d = deps(reranker=FakeReranker(), rerank_keep=2)
    state = new_state("nghỉ hằng năm bao nhiêu ngày làm việc")
    state["validated"] = [_hinted(c) for c in CHUNKS]
    ids = [p.passage_id for p in rerank(state, d, source="validated")["context"]]
    assert ids[0] == "139264:113"


def test_rerank_co_as_of_khong_day_doan_can_kiem_xuong() -> None:
    from datetime import date

    d = deps(reranker=FakeReranker(), rerank_keep=2)
    state = new_state("nghỉ hằng năm bao nhiêu ngày làm việc")
    state["as_of"] = date(2015, 1, 1)
    state["validated"] = [_hinted(CHUNKS[2])] + [Passage.from_chunk(c) for c in CHUNKS[:2]]
    ids = [p.passage_id for p in rerank(state, d, source="validated")["context"]]
    assert ids[0] == "139264:113"


def test_rerank_ban_co_so_khong_day_doan_can_kiem_xuong() -> None:
    d = deps(reranker=FakeReranker(), rerank_keep=2)
    state = new_state("nghỉ hằng năm bao nhiêu ngày làm việc")
    state["retrieved"] = [_hinted(CHUNKS[2])] + [Passage.from_chunk(c) for c in CHUNKS[:2]]
    assert rerank(state, d)["context"][0].passage_id == "139264:113"
