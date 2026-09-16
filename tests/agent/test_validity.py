"""Node filter_validity: loại điều khoản chết, giữ khi hỏi quá khứ, tự lấy quy định thay thế, cảnh báo."""

from __future__ import annotations

from tests.retrieval.fakes import make_chunk

from lawrag.agent.nodes.validity import filter_validity, legal_rank
from lawrag.agent.state import initial_state
from lawrag.tools.base import Passage


def passage(**kw) -> Passage:
    base = dict(
        chunk_id="139264:98",
        doc_id="139264",
        doc_num="45/2019/QH14",
        doc_title="Bộ luật Lao động",
        doc_type="Luật",
        article_number="98",
        citation="Điều 98 Bộ luật Lao động 45/2019/QH14",
        text="Làm thêm giờ",
        eff_effect="in_force",
    )
    base.update(kw)
    if "citation" not in kw:
        base["citation"] = f"Điều {base['article_number']} Bộ luật Lao động 45/2019/QH14"
    return Passage(**base)


def run(deps, passages, **state_kw):
    state = initial_state("x")
    state["retrieved"] = passages
    state.update(state_kw)
    return filter_validity(state, deps)


def test_loai_dieu_da_het_hieu_luc_va_khu_trung(make_deps) -> None:
    deps = make_deps([])
    live = passage()
    dead = passage(chunk_id="139264:60", article_number="60", article_eff_effect="expired_total")
    out = run(deps, [live, dead, live])
    assert [p.chunk_id for p in out["context"]] == ["139264:98"]
    assert any("Bỏ Điều 60" in w and "hết hiệu lực" in w for w in out["warnings"])


def test_hoi_ve_qua_khu_thi_giu_dieu_da_het_hieu_luc(make_deps) -> None:
    dead = passage(chunk_id="46744:1", doc_id="46744", eff_effect="expired_total")
    out = run(make_deps([]), [dead], needs_history=True)
    assert [p.chunk_id for p in out["context"]] == ["46744:1"] and out["warnings"] == []


def test_tu_lay_quy_dinh_thay_the_khi_van_ban_thay_the_co_trong_kho(make_deps) -> None:
    deps = make_deps([])
    dead = passage(
        chunk_id="139264:60",
        article_number="60",
        article_title="hợp đồng lao động tiền lương",
        article_eff_effect="expired_total",
        repealed_by_doc_id="152668",
    )
    out = run(deps, [dead])
    ids = [p.chunk_id for p in out["context"]]
    assert ids and all(i.startswith("152668:") for i in ids)
    assert any("thay bằng" in w for w in out["warnings"])


def test_van_ban_thay_the_chua_nap_thi_noi_ro(make_deps) -> None:
    dead = passage(
        chunk_id="139264:60",
        article_number="60",
        article_eff_effect="expired_total",
        repealed_by_doc_id="999999",
    )
    out = run(make_deps([]), [dead])
    assert out["context"] == []
    assert any("chưa có trong kho" in w for w in out["warnings"])


def test_canh_bao_mau_thuan_va_thu_bac_van_ban(make_deps) -> None:
    law = passage(validity_conflict=True)
    decree = Passage.from_chunk(
        make_chunk(
            "152668", "5", "Nghị định hướng dẫn", doc_num="145/2020/NĐ-CP", doc_type="Nghị định"
        )
    )
    out = run(make_deps([]), [decree, law])
    # Luật lên trước nghị định dù truy xuất ra sau
    assert [p.doc_type for p in out["context"]] == ["Luật", "Nghị định"]
    assert any("mâu thuẫn" in w for w in out["warnings"])
    assert any("nhiều cấp" in w and "nêu cả hai" in w for w in out["warnings"])
    assert legal_rank("Thông tư liên tịch") == legal_rank("Thông tư") > legal_rank("Nghị định")
    assert legal_rank(None) == 9


def test_dinh_chi_thi_giu_kem_canh_bao(make_deps) -> None:
    out = run(make_deps([]), [passage(eff_effect="suspended")])
    assert len(out["context"]) == 1 and any("ngưng hiệu lực" in w for w in out["warnings"])
