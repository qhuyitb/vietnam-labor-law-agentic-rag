"""Node filter_validity: lọc theo ngày, Điều đã chết, văn bản thay thế, cảnh báo."""

from __future__ import annotations

from datetime import date

from tests.agent.fakes import ScriptedChat, settings
from tests.retrieval.fakes import make_chunk

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.validity import detect_as_of, filter_validity, legal_rank
from lawrag.agent.state import new_state
from lawrag.retrieval.hit import Hit
from lawrag.retrieval.keyword import HybridResult
from lawrag.tools.base import Passage


def passage(
    doc_id,
    article,
    *,
    doc_num,
    doc_type="Nghị định",
    eff="in_force",
    frm=None,
    to=None,
    art_eff=None,
    superseded=None,
    repealed=None,
    conflict=False,
):
    chunk = make_chunk(
        doc_id,
        article,
        f"Nội dung {doc_num} Điều {article}",
        doc_num=doc_num,
        doc_type=doc_type,
        eff_effect=eff,
        article_eff_effect=art_eff,
    )
    meta = chunk.metadata.model_copy(
        update={
            "eff_from": frm,
            "eff_to": to,
            "superseded_by_doc_id": superseded,
            "repealed_by_doc_id": repealed,
            "validity_conflict": conflict,
        }
    )
    return Passage.from_chunk(chunk.model_copy(update={"metadata": meta}))


ND38 = passage(
    "154245",
    "3",
    doc_num="38/2022/NĐ-CP",
    eff="expired_total",
    frm=date(2022, 7, 1),
    to=date(2024, 7, 1),
)
ND74 = passage(
    "168670",
    "3",
    doc_num="74/2024/NĐ-CP",
    eff="expired_total",
    frm=date(2024, 7, 1),
    to=date(2026, 1, 1),
)
ND293 = passage("183939", "3", doc_num="293/2025/NĐ-CP", frm=date(2026, 1, 1))


class StubRetriever:
    def __init__(self, chunks=(), error=None):
        self.chunks, self.error, self.calls = list(chunks), error, []

    def candidates(self, query, *, filters=None):
        self.calls.append((query, filters))
        if self.error:
            raise self.error
        hits = [
            Hit(chunk=c, score=1.0, source="hybrid")
            for c in self.chunks
            if not filters or not filters.doc_ids or c.doc_id in filters.doc_ids
        ]
        return HybridResult(hits=hits, expanded_query=query, hidden_doc_nums=[])


def run(retrieved, *, as_of=None, retriever=None):
    deps = AgentDeps(
        settings=settings(), retriever=retriever or StubRetriever(), llm=ScriptedChat()
    )
    state = new_state("Ngày 01/07/2024 lương tối thiểu vùng I là bao nhiêu?")
    state["retrieved"], state["as_of"] = retrieved, as_of
    return filter_validity(state, deps)


def ids(out):
    return [p.passage_id for p in out["validated"]]


def test_detect_as_of_doc_tu_cau_hoi() -> None:
    assert detect_as_of(new_state("Ngày 01/07/2024 lương tối thiểu?"))["as_of"] == date(2024, 7, 1)
    assert detect_as_of(new_state("Lương làm thêm giờ?"))["as_of"] is None


def test_as_of_giu_dung_van_ban_co_hieu_luc_ngay_do() -> None:
    out = run([ND293, ND38, ND74], as_of=date(2024, 7, 1))
    assert ids(out) == ["168670:3"]
    assert any(
        w.startswith("quy định tại thời điểm 01/07/2024") and "74/2024" in w
        for w in out["warnings"]
    )


def test_as_of_rong_sau_loc_thi_giu_goc_va_canh_bao() -> None:
    out = run([ND293], as_of=date(2020, 1, 1))
    assert ids(out) == ["183939:3"]
    assert any(
        w.startswith("không có văn bản nào có hiệu lực vào ngày 01/01/2020")
        for w in out["warnings"]
    )


def test_as_of_het_hieu_luc_thieu_ngay_het_thi_giu_kem_canh_bao() -> None:
    old = passage("1", "5", doc_num="1/2010/NĐ-CP", eff="expired_total", frm=date(2010, 1, 1))
    out = run([old], as_of=date(2015, 1, 1))
    assert ids(out) == ["1:5"]
    assert any("không ghi ngày hết hiệu lực" in w for w in out["warnings"])


def test_as_of_dieu_da_chet_giu_kem_canh_bao_va_khong_tim_thay_the() -> None:
    dead = passage(
        "2",
        "7",
        doc_num="2/2020/NĐ-CP",
        frm=date(2020, 1, 1),
        art_eff="expired_total",
        repealed="3",
    )
    stub = StubRetriever()
    out = run([dead], as_of=date(2021, 1, 1), retriever=stub)
    assert ids(out) == ["2:7"] and stub.calls == []
    assert any("kho không có ngày cụ thể" in w for w in out["warnings"])


def test_khong_as_of_bo_dieu_da_chet_va_lay_van_ban_thay_the() -> None:
    dead = passage("2", "7", doc_num="2/2020/NĐ-CP", art_eff="expired_total", repealed="3")
    new = make_chunk("3", "4", "Quy định mới thay thế", doc_num="3/2024/NĐ-CP")
    stub = StubRetriever(chunks=[new])
    out = run([dead, ND293], retriever=stub)
    assert ids(out) == ["183939:3", "3:4"]
    assert stub.calls[0][1].doc_ids == ["3"]
    assert any(w.startswith("đã được thay thế") and "3/2024/NĐ-CP" in w for w in out["warnings"])


def test_van_ban_thay_the_khong_co_trong_kho_thi_canh_bao() -> None:
    dead = passage("2", "7", doc_num="2/2020/NĐ-CP", art_eff="expired_total", repealed="999")
    out = run([dead], retriever=StubRetriever())
    assert ids(out) == []
    assert any("999" in w and "chưa có trong kho" in w for w in out["warnings"])


def test_loi_tim_thay_the_khong_lam_hong_buoc_loc() -> None:
    dead = passage("2", "7", doc_num="2/2020/NĐ-CP", art_eff="expired_total", repealed="3")
    out = run([dead, ND293], retriever=StubRetriever(error=RuntimeError("qdrant tắt")))
    assert ids(out) == ["183939:3"]
    assert any("không tìm được văn bản thay thế" in w for w in out["warnings"])


def test_gioi_han_ba_van_ban_thay_the() -> None:
    deads = [
        passage(str(i), "1", doc_num=f"{i}/2020/NĐ-CP", art_eff="expired_total", repealed=f"r{i}")
        for i in range(5)
    ]
    stub = StubRetriever()
    run(deads, retriever=stub)
    assert len(stub.calls) == 3


def test_canh_bao_mau_thuan_nguon_va_nhieu_cap_va_khong_trung() -> None:
    law = passage("10", "1", doc_num="41/2024/QH15", doc_type="Luật", conflict=True)
    law2 = passage("10", "2", doc_num="41/2024/QH15", doc_type="Luật", conflict=True)
    out = run([law, law2, ND293])
    conflicts = [w for w in out["warnings"] if w.startswith("dữ liệu hiệu lực của")]
    assert len(conflicts) == 1
    assert any(w.startswith("ngữ cảnh có văn bản ở nhiều cấp") for w in out["warnings"])


def test_legal_rank_theo_tien_to() -> None:
    assert legal_rank("Bộ luật") < legal_rank("Nghị định") < legal_rank("Thông tư liên tịch")
    assert legal_rank(None) == legal_rank("Công văn")
