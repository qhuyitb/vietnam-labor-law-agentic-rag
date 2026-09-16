"""search_legal và keyword_search trên retriever giả."""

from __future__ import annotations

import pytest

from lawrag.tools.base import ToolContext, ToolUnavailableError
from lawrag.tools.keyword_search import KeywordSearchInput, keyword_search
from lawrag.tools.search_legal import SearchLegalInput, search_legal


def test_search_legal_tra_passage_du_truong_trich_dan(ctx) -> None:
    out = search_legal(ctx, SearchLegalInput(query="làm thêm giờ trả lương", top_k=3))
    assert out.passages and out.message is None
    top = out.passages[0]
    assert top.doc_id == "139264" and top.article_number == "98"
    assert top.citation.startswith("Điều 98") and top.text and top.eff_effect == "in_force"
    assert top.chunk_id == "139264:98" and top.score is not None


def test_search_legal_mo_rong_viet_tat_va_mac_dinh_chi_con_hieu_luc(ctx) -> None:
    out = search_legal(ctx, SearchLegalInput(query="đóng BHXH theo tiền lương"))
    assert "bảo hiểm xã hội" in out.expanded_query
    # Luật BHXH 2014 (hết hiệu lực toàn bộ) không được trả về khi validity mặc định
    assert all(p.doc_id != "46744" for p in out.passages)

    out_all = search_legal(
        ctx, SearchLegalInput(query="bảo hiểm xã hội tiền lương", validity="all")
    )
    assert any(p.doc_id == "46744" for p in out_all.passages)


def test_search_legal_loc_theo_so_hieu(ctx) -> None:
    out = search_legal(
        ctx, SearchLegalInput(query="tiền lương", doc_nums=["145/2020/NĐ-CP"], top_k=5)
    )
    assert out.passages and {p.doc_num for p in out.passages} == {"145/2020/NĐ-CP"}


def test_search_legal_khong_thay_thi_co_message(ctx) -> None:
    out = search_legal(ctx, SearchLegalInput(query="zzzz qqqq", doc_types=["Thông tư"]))
    assert out.passages == [] and "không tìm thấy" in out.message


def test_keyword_search_khop_so_hieu_va_day_dung_dieu_len_dau(ctx) -> None:
    out = keyword_search(
        ctx, KeywordSearchInput(query="Điều 5 Nghị định 145/2020/NĐ-CP", validity="all")
    )
    assert out.passages[0].article_number == "5"
    assert {p.doc_num for p in out.passages} == {"145/2020/NĐ-CP"}


def test_khong_co_retriever_thi_bao_ro(ctx) -> None:
    bare = ToolContext(settings=ctx.settings)
    with pytest.raises(ToolUnavailableError, match="retriever"):
        search_legal(bare, SearchLegalInput(query="bất kỳ"))
