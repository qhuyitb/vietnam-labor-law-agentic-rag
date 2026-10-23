"""Node filter_validity: lọc theo ngày, Điều đã chết, văn bản thay thế, cảnh báo."""

from __future__ import annotations

from datetime import date

from tests.agent.fakes import ScriptedChat, settings
from tests.retrieval.fakes import make_chunk

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.validity import detect_as_of, filter_validity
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
            if not filters
            or (not filters.doc_ids or c.doc_id in filters.doc_ids)
            and (not filters.doc_nums or c.metadata.doc_num in filters.doc_nums)
        ]
        return HybridResult(hits=hits, expanded_query=query, hidden_doc_nums=[])


QUESTION = "Ngày 01/07/2024 lương tối thiểu vùng I là bao nhiêu?"


def run(retrieved, *, as_of=None, retriever=None):
    deps = AgentDeps(
        settings=settings(), retriever=retriever or StubRetriever(), llm=ScriptedChat()
    )
    state = new_state(QUESTION)
    state["retrieved"], state["as_of"] = retrieved, as_of
    return filter_validity(state, deps)


def ids(out):
    return [p.passage_id for p in out["validated"]]


def test_detect_as_of_doc_tu_cau_hoi() -> None:
    assert detect_as_of(new_state("Ngày 01/07/2024 lương tối thiểu?"))["as_of"] == date(2024, 7, 1)
    assert detect_as_of(new_state("Lương làm thêm giờ?"))["as_of"] is None


def test_detect_as_of_ngay_day_du_khong_canh_bao_do_chinh_xac() -> None:
    assert "warnings" not in detect_as_of(new_state("Ngày 01/07/2024 lương tối thiểu?"))


def test_detect_as_of_chi_co_nam_thi_canh_bao() -> None:
    out = detect_as_of(new_state("Năm 2024 tuổi nghỉ hưu của lao động nam là bao nhiêu?"))
    assert out["as_of"] == date(2024, 1, 1)
    assert out["warnings"] == [
        "Câu hỏi chỉ nêu năm 2024; hệ thống áp dụng quy định có hiệu lực ngày 01/01/2024. Nếu quy "
        "định thay đổi trong năm, cần nêu ngày cụ thể."
    ]


def test_detect_as_of_chi_co_thang_thi_canh_bao() -> None:
    out = detect_as_of(new_state("Tháng 7/2024 lương tối thiểu vùng I là bao nhiêu?"))
    assert out["as_of"] == date(2024, 7, 1)
    assert out["warnings"] == [
        "Câu hỏi chỉ nêu tháng 7/2024; hệ thống áp dụng quy định có hiệu lực ngày 01/07/2024."
    ]


def test_as_of_giu_dung_van_ban_co_hieu_luc_ngay_do() -> None:
    out = run([ND293, ND38, ND74], as_of=date(2024, 7, 1))
    assert ids(out) == ["168670:3"]
    assert out["validity_notes"]["168670"].startswith("quy định tại thời điểm 01/07/2024")
    assert "74/2024" in out["validity_notes"]["168670"]
    assert out["warnings"] == []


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
    assert "không ghi ngày hết hiệu lực" in out["validity_notes"]["1"]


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
    assert "kho không có ngày cụ thể" in out["validity_notes"]["2:7"]


def test_as_of_hai_khoan_cung_dieu_da_chet_chi_mot_ghi_chu() -> None:
    def clause(n):
        base = passage(
            "2", "7", doc_num="2/2020/NĐ-CP", frm=date(2020, 1, 1), art_eff="expired_total"
        )
        return base.model_copy(
            update={"passage_id": f"2:7:{n}", "clause_number": str(n), "level": "clause"}
        )

    out = run([clause(1), clause(2)], as_of=date(2021, 1, 1))
    assert ids(out) == ["2:7:1", "2:7:2"]
    assert list(out["validity_notes"]) == ["2:7"]
    assert ";" not in out["validity_notes"]["2:7"]


def test_as_of_van_ban_bi_thay_the_boi_ung_vien_da_co_hieu_luc_thi_bo() -> None:
    old = passage("50", "1", doc_num="50/2015/NĐ-CP", frm=date(2015, 1, 1), superseded="60")
    new = passage("60", "1", doc_num="60/2020/NĐ-CP", frm=date(2020, 1, 1))
    out = run([old, new], as_of=date(2021, 1, 1))
    assert ids(out) == ["60:1"]
    # Trước ngày văn bản mới có hiệu lực thì văn bản cũ vẫn là quy định áp dụng
    assert ids(run([old, new], as_of=date(2018, 1, 1))) == ["50:1"]


def test_as_of_van_ban_bi_thay_the_khong_ro_ngay_thi_giu_kem_ghi_chu() -> None:
    old = passage("50", "1", doc_num="50/2015/NĐ-CP", frm=date(2015, 1, 1), superseded="60")
    out = run([old], as_of=date(2021, 1, 1))
    assert ids(out) == ["50:1"]
    assert out["validity_notes"]["50"] == (
        "50/2015/NĐ-CP đã bị thay thế nhưng không rõ ngày; cần kiểm văn bản áp dụng vào ngày "
        "01/01/2021"
    )


def test_khong_as_of_bo_dieu_da_chet_va_lay_van_ban_thay_the() -> None:
    dead = passage("2", "7", doc_num="2/2020/NĐ-CP", art_eff="expired_total", repealed="3")
    new = make_chunk("3", "4", "Quy định mới thay thế", doc_num="3/2024/NĐ-CP")
    stub = StubRetriever(chunks=[new])
    out = run([dead, ND293], retriever=stub)
    assert ids(out) == ["3:4", "183939:3"]  # đoạn thay thế đứng ngay sau đoạn bị thay
    assert stub.calls[0][1].doc_ids == ["3"]
    assert stub.calls[0][0] == QUESTION  # đoạn không có tên Điều thì tìm theo câu hỏi
    assert any(w.startswith("đã được thay thế") and "3/2024/NĐ-CP" in w for w in out["warnings"])


def test_khong_as_of_thay_the_theo_so_hieu_dung_doc_nums() -> None:
    dead = passage(
        "2", "7", doc_num="2/2020/NĐ-CP", art_eff="expired_total", repealed="21/2024/NĐ-CP"
    )
    dead = dead.model_copy(update={"article_title": "Mức lương tối thiểu"})
    new = make_chunk("3", "4", "Quy định mới", doc_num="21/2024/NĐ-CP")
    stub = StubRetriever(chunks=[new])
    out = run([dead], retriever=stub)
    query, filters = stub.calls[0]
    assert query == "Mức lương tối thiểu"
    assert filters.doc_nums == ["21/2024/NĐ-CP"] and filters.doc_ids is None
    assert ids(out) == ["3:4"]
    assert out["warnings"] == ["đã được thay thế: 2/2020/NĐ-CP bởi 21/2024/NĐ-CP"]


def test_khong_as_of_so_hieu_chua_co_trong_kho_khong_ghi_id() -> None:
    dead = passage(
        "2", "7", doc_num="2/2020/NĐ-CP", art_eff="expired_total", repealed="21/2024/NĐ-CP"
    )
    out = run([dead], retriever=StubRetriever())
    assert out["warnings"] == ["đã được thay thế: 2/2020/NĐ-CP bởi 21/2024/NĐ-CP chưa có trong kho"]


def test_khong_as_of_van_ban_bi_thay_the_bi_bo_va_lay_ban_moi_theo_id() -> None:
    old = passage("50", "1", doc_num="50/2015/NĐ-CP", superseded="60")
    new = make_chunk("60", "2", "Quy định mới", doc_num="60/2020/NĐ-CP")
    stub = StubRetriever(chunks=[new])
    out = run([old, ND293], retriever=stub)
    assert ids(out) == ["60:2", "183939:3"]
    assert stub.calls[0][1].doc_ids == ["60"]
    assert out["warnings"] == ["đã được thay thế: 50/2015/NĐ-CP bởi 60/2020/NĐ-CP"]


def test_khong_as_of_ban_thay_the_da_co_trong_ngu_canh() -> None:
    old = passage("50", "1", doc_num="50/2015/NĐ-CP", superseded="60")
    new = passage("60", "2", doc_num="60/2020/NĐ-CP")
    stub = StubRetriever(chunks=[make_chunk("60", "2", "x", doc_num="60/2020/NĐ-CP")])
    out = run([old, new], retriever=stub)
    assert ids(out) == ["60:2"]
    assert out["warnings"] == [
        "đã được thay thế: 50/2015/NĐ-CP bởi 60/2020/NĐ-CP (đã có trong ngữ cảnh)"
    ]


def test_khong_as_of_dieu_het_hieu_luc_mot_phan_van_giu() -> None:
    partial = passage(
        "2", "7", doc_num="2/2020/NĐ-CP", art_eff="expired_partial", repealed="21/2024/NĐ-CP"
    )
    stub = StubRetriever()
    out = run([partial], retriever=stub)
    assert ids(out) == ["2:7"] and stub.calls == []


def test_van_ban_thay_the_khong_co_trong_kho_thi_canh_bao() -> None:
    dead = passage("2", "7", doc_num="2/2020/NĐ-CP", art_eff="expired_total", repealed="999")
    out = run([dead], retriever=StubRetriever())
    assert ids(out) == []
    assert any("999" in w and "chưa có trong kho" in w for w in out["warnings"])
    assert not any("id 999/" in w for w in out["warnings"])


def test_loi_tim_thay_the_khong_lam_hong_buoc_loc() -> None:
    dead = passage("2", "7", doc_num="2/2020/NĐ-CP", art_eff="expired_total", repealed="3")
    out = run([dead, ND293], retriever=StubRetriever(error=RuntimeError("qdrant tắt")))
    assert ids(out) == ["183939:3"]
    assert out["warnings"] == [
        "đã được thay thế: không tra được văn bản thay thế của 2/2020/NĐ-CP (lỗi truy xuất)"
    ]


def test_gioi_han_ba_van_ban_thay_the() -> None:
    deads = [
        passage(str(i), "1", doc_num=f"{i}/2020/NĐ-CP", art_eff="expired_total", repealed=f"r{i}")
        for i in range(5)
    ]
    stub = StubRetriever()
    run(deads, retriever=stub)
    assert len(stub.calls) == 3


def test_mau_thuan_nguon_thanh_ghi_chu_van_ban_khong_trung_khong_canh_bao_nhieu_cap() -> None:
    law = passage("10", "1", doc_num="41/2024/QH15", doc_type="Luật", conflict=True)
    law2 = passage("10", "2", doc_num="41/2024/QH15", doc_type="Luật", conflict=True)
    out = run([law, law2, ND293])
    assert out["validity_notes"] == {
        "10": "dữ liệu hiệu lực của 41/2024/QH15 trên nguồn mâu thuẫn; trạng thái nêu ra cần "
        "người dùng kiểm lại"
    }
    assert out["warnings"] == []


def test_nhieu_ghi_chu_cung_van_ban_noi_bang_cham_phay() -> None:
    old = passage(
        "1", "5", doc_num="1/2010/NĐ-CP", eff="expired_total", frm=date(2010, 1, 1), conflict=True
    )
    note = run([old], as_of=date(2015, 1, 1))["validity_notes"]["1"]
    assert "không ghi ngày hết hiệu lực; dữ liệu hiệu lực của 1/2010/NĐ-CP" in note


def test_validity_hint_thanh_ghi_chu_khong_loai_doan() -> None:
    p = passage("1", "3", doc_num="122/2015/NĐ-CP").model_copy(
        update={"validity_hint": "122/2015/NĐ-CP có thể đã được thay bởi 153/2016/NĐ-CP"}
    )
    out = run([p])
    assert ids(out) == [p.passage_id]
    assert out["validity_notes"]["1"] == (
        "cần kiểm hiệu lực: 122/2015/NĐ-CP có thể đã được thay bởi 153/2016/NĐ-CP"
    )
