"""Node filter_validity: lọc theo ngày, Điều đã chết, văn bản thay thế, cảnh báo."""

from __future__ import annotations

from datetime import date

from tests.agent.fakes import ScriptedChat, settings
from tests.retrieval.fakes import make_chunk

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.validity import filter_validity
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
    inferred=None,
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
            "eff_to_inferred": inferred,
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


def test_as_of_dung_ngay_het_hieu_luc_suy_ra_khi_nguon_de_trong() -> None:
    """q3-12 (01/07/2022): 157/2018 và 90/2019 đều có `superseded_by` là 293/2025 (cuối chuỗi, chưa có
    hiệu lực năm 2022), nguồn để trống `eff_to`; ngày suy ra loại được cả hai."""
    nd157 = passage(
        "132862",
        "3",
        doc_num="157/2018/NĐ-CP",
        frm=date(2019, 1, 1),
        superseded="183939",
        inferred=date(2020, 1, 1),
    )
    nd90 = passage(
        "139094",
        "3",
        doc_num="90/2019/NĐ-CP",
        frm=date(2020, 1, 1),
        superseded="183939",
        inferred=date(2022, 7, 1),
    )
    out = run([nd157, nd90, ND38], as_of=date(2022, 7, 1))
    assert ids(out) == ["154245:3"]
    assert ids(run([nd157, nd90, ND38], as_of=date(2021, 3, 1))) == ["139094:3"]


def test_as_of_van_ban_bi_thay_the_biet_ngay_thi_ghi_chu_noi_ngay() -> None:
    old = passage(
        "50",
        "1",
        doc_num="50/2015/NĐ-CP",
        frm=date(2015, 1, 1),
        superseded="70",
        inferred=date(2020, 1, 1),
    )
    out = run([old], as_of=date(2018, 1, 1))
    assert ids(out) == ["50:1"]
    assert out["validity_notes"]["50"] == (
        "50/2015/NĐ-CP còn áp dụng vào ngày 01/01/2018, bị văn bản khác thay thế từ ngày 01/01/2020"
    )


def test_as_of_het_hieu_luc_co_ngay_suy_ra_khong_bao_thieu_ngay() -> None:
    old = passage(
        "1",
        "5",
        doc_num="1/2010/NĐ-CP",
        eff="expired_total",
        frm=date(2010, 1, 1),
        inferred=date(2016, 1, 1),
    )
    out = run([old], as_of=date(2015, 1, 1))
    assert ids(out) == ["1:5"]
    assert out["validity_notes"]["1"] == (
        "quy định tại thời điểm 01/01/2015: 1/2010/NĐ-CP có hiệu lực vào ngày đó nên áp dụng"
        " được cho câu hỏi; nay đã hết hiệu lực (từ ngày 01/01/2016)"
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


def run_disabled(retrieved, disabled, *, as_of=None, retriever=None):
    deps = AgentDeps(
        settings=settings(),
        retriever=retriever or StubRetriever(),
        llm=ScriptedChat(),
        disabled_doc_ids=lambda: frozenset(disabled),
    )
    state = new_state(QUESTION)
    state["retrieved"], state["as_of"] = retrieved, as_of
    return filter_validity(state, deps)


def test_van_ban_ngung_su_dung_bi_bo_va_co_canh_bao() -> None:
    out = run_disabled([ND293, ND74], {"183939"})
    assert "183939:3" not in ids(out)
    assert any("ngừng sử dụng: 293/2025/NĐ-CP" in w for w in out["warnings"])


def test_loc_theo_ngay_rong_khong_dua_van_ban_ngung_su_dung_tro_lai() -> None:
    # as_of không khớp văn bản nào thì node giữ danh sách gốc; văn bản ngừng dùng không được quay lại
    out = run_disabled([ND38], {"154245"}, as_of=date(2030, 1, 1))
    assert ids(out) == []


def test_doan_cua_van_ban_thay_the_dang_ngung_su_dung_cung_bi_bo() -> None:
    old = passage("1", "5", doc_num="12/2020/NĐ-CP", eff="expired_total", superseded="183939")
    replacement = make_chunk("183939", "5", "Nội dung mới", doc_num="293/2025/NĐ-CP")
    out = run_disabled([old], {"183939"}, retriever=StubRetriever([replacement]))
    assert all(p.doc_id != "183939" for p in out["validated"])


def test_khong_co_van_ban_ngung_su_dung_thi_nhu_cu() -> None:
    assert ids(run_disabled([ND293], set())) == ids(run([ND293]))


def test_tat_co_thi_khong_ap_danh_sach_ngung_su_dung() -> None:
    """Lượt đo tắt `disabled_docs_enabled`: văn bản ngừng dùng vẫn được giữ, không có cảnh báo."""
    deps = AgentDeps(
        settings=settings().model_copy(update={"disabled_docs_enabled": False}),
        retriever=StubRetriever(),
        llm=ScriptedChat(),
        disabled_doc_ids=lambda: frozenset({"183939"}),
    )
    state = new_state(QUESTION)
    state["retrieved"] = [ND293, ND74]
    out = filter_validity(state, deps)
    assert ids(out) == ids(run([ND293, ND74]))
    assert not any("ngừng sử dụng" in w for w in out["warnings"])


def effect(p, title="Hiệu lực thi hành"):
    """Đoạn là Điều hiệu lực của văn bản (như `get_document_status` trả kèm)."""
    return p.model_copy(update={"article_title": title})


OLD_SANCTION = passage(
    "153913",
    "62",
    doc_num="12/2022/NĐ-CP",
    eff="expired_total",
    frm=date(2022, 1, 17),
    to=date(2026, 9, 10),
)
NEW_SANCTION = passage("283", "5", doc_num="283/2026/NĐ-CP", frm=date(2026, 9, 10))
NEW_SANCTION_EFFECT = effect(passage("283", "66", doc_num="283/2026/NĐ-CP", frm=date(2026, 9, 10)))


def test_as_of_giu_dieu_hieu_luc_cua_van_ban_chua_co_hieu_luc() -> None:
    # Điều hiệu lực của văn bản mới là căn cứ cho "ngày đó văn bản nào còn áp dụng" (buổi đo 07/11,
    # q3-22): trước đây bị loại vì văn bản mới chưa có hiệu lực vào ngày hỏi
    out = run([OLD_SANCTION, NEW_SANCTION, NEW_SANCTION_EFFECT], as_of=date(2026, 9, 9))
    assert ids(out) == ["153913:62", "283:66"]
    note = out["validity_notes"]["283:66"]
    assert "chưa có hiệu lực vào ngày 09/09/2026" in note
    assert "10/09/2026" in note
    assert out["warnings"] == []


def test_as_of_chi_con_dieu_hieu_luc_thi_van_canh_bao_rong() -> None:
    out = run([NEW_SANCTION, NEW_SANCTION_EFFECT], as_of=date(2026, 9, 9))
    assert ids(out) == ["283:5", "283:66"]
    assert any(
        w.startswith("không có văn bản nào có hiệu lực vào ngày 09/09/2026")
        for w in out["warnings"]
    )


def test_as_of_dieu_khoan_thi_hanh_co_noi_hieu_luc_cung_duoc_giu() -> None:
    p = NEW_SANCTION_EFFECT.model_copy(
        update={
            "article_title": "Điều khoản thi hành",
            "text": "Nghị định này có hiệu lực từ ngày 10 tháng 9 năm 2026.",
        }
    )
    out = run([OLD_SANCTION, p], as_of=date(2026, 9, 9))
    assert ids(out) == ["153913:62", "283:66"]


def test_as_of_dieu_hieu_luc_cua_van_ban_da_het_truoc_ngay_hoi_van_bi_loai() -> None:
    old = effect(
        passage(
            "9",
            "30",
            doc_num="9/2010/NĐ-CP",
            eff="expired_total",
            frm=date(2010, 1, 1),
            to=date(2015, 1, 1),
        )
    )
    out = run([OLD_SANCTION, old], as_of=date(2026, 9, 9))
    assert ids(out) == ["153913:62"]


def test_as_of_ghi_chu_noi_ro_van_ban_ap_dung_duoc_vao_ngay_hoi() -> None:
    # "quy định tại thời điểm X: Y nay đã hết hiệu lực" bị mô hình đọc thành "Y đã hết hiệu lực vào
    # ngày X" rồi trả no_basis (07/11: h3-01, h3-02; 01/11: q3-16, q3-24, q3-18)
    out = run([OLD_SANCTION], as_of=date(2026, 9, 9))
    note = out["validity_notes"]["153913"]
    assert note.startswith(
        "quy định tại thời điểm 09/09/2026: 12/2022/NĐ-CP có hiệu lực vào ngày đó"
    )
    assert "nên áp dụng được cho câu hỏi" in note and "từ ngày 10/09/2026" in note
