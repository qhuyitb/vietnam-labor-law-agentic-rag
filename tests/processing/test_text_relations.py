"""Quan hệ hiệu lực đọc từ câu chữ: câu mẫu lấy từ văn bản thật trong kho (23/10/2026)."""

from __future__ import annotations

from datetime import date

import pytest

from lawrag.docnum import normalize_doc_num
from lawrag.processing.text_relations import extract_text_relations, parse_provisions

KHO = {
    "90/2019/NĐ-CP": "90",
    "122/2015/NĐ-CP": "122",
    "17/2010/TT-BTP": "17",
    "08/2013/TT-BLĐTBXH": "8",
    "30/2013/TT-BLĐTBXH": "30",
    "44/2013/NĐ-CP": "44",
    "46/2013/NĐ-CP": "46",
    "128/2025/NĐ-CP": "128",
    "40/2016/TT-BGTVT": "40",
    "37/2021/TT-BLĐTBXH": "37",
    "11/2022/QH15": "11",
    "45/2021/NĐ-CP": "45",
    "21/2007/TT-BLĐTBXH": "21",
    "126/2007/NĐ-CP": "126",
    "115/2013/TT-BTC": "115",
    "21/2021/TT-BLĐTBXH": "2121",
    "102/NQ-CP": "102",
    "04/2019/TT-BNV": "0419",
}
INDEX = {normalize_doc_num(k): v for k, v in KHO.items()}


def rels(*lines: str, doc_id: str = "new", issue_dates: dict | None = None):
    out = extract_text_relations(
        doc_id,
        [("5", "\n".join(lines))],
        lambda n: INDEX.get(normalize_doc_num(n)),
        issue_dates=issue_dates,
    )
    return {(r.target_doc_id, r.kind, r.provisions) for r in out}


def test_so_hieu_mo_dau_cau_het_hieu_luc() -> None:
    line = (
        "2. Nghị định số 90/2019/NĐ-CP ngày 15 tháng 11 năm 2019 của Chính phủ quy định mức lương "
        "tối thiểu vùng đối với người lao động làm việc theo hợp đồng lao động hết hiệu lực kể từ "
        "ngày Nghị định này có hiệu lực thi hành."
    )
    assert rels(line) == {("90", "expire", ())}


def test_cau_thu_hai_sau_dau_cham() -> None:
    line = (
        "1. Nghị định này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2017. Nghị định số "
        "122/2015/NĐ-CP ngày 14 tháng 11 năm 2015 của Chính phủ quy định mức lương tối thiểu vùng "
        "hết hiệu lực kể từ ngày Nghị định này có hiệu lực thi hành."
    )
    assert rels(line) == {("122", "expire", ())}


def test_thay_the_ca_van_ban() -> None:
    line = (
        "Thông tư này có hiệu lực kể từ ngày 10 tháng 8 năm 2015 và thay thế Thông tư số "
        "17/2010/TT-BTP ngày 11 tháng 10 năm 2010 của Bộ trưởng Bộ Tư pháp."
    )
    assert rels(line) == {("17", "replace", ())}


def test_danh_sach_bai_bo_toan_bo_chi_nhan_so_hieu_dau_muc() -> None:
    lines = (
        "Bãi bỏ toàn bộ 14 văn bản quy phạm pháp luật do Bộ trưởng ban hành sau đây:",
        "1. Thông tư số 08/2013/TT-BLĐTBXH ngày 10/6/2013 của Bộ trưởng hướng dẫn Nghị định số "
        "46/2013/NĐ-CP ngày 10/5/2013 của Chính phủ về tranh chấp lao động.",
        "2. Thông tư số 30/2013/TT-BLĐTBXH ngày 25/10/2013 hướng dẫn thi hành một số điều của Nghị "
        "định số 44/2013/NĐ-CP ngày 10/5/2013 của Chính phủ.",
    )
    assert rels(*lines) == {("8", "repeal", ()), ("30", "repeal", ())}


def test_danh_sach_bai_bo_mot_phan_khong_suy_ca_van_ban() -> None:
    lines = (
        "Bãi bỏ một phần các văn bản sau đây:",
        "1. Thông tư số 08/2013/TT-BLĐTBXH ngày 10/6/2013.",
    )
    assert rels(*lines) == set()


def test_bai_bo_dieu_khoan_cu_the() -> None:
    assert rels("Điều 9. Bãi bỏ Điều 17 của Thông tư số 40/2016/TT-BGTVT .") == {
        ("40", "repeal_provisions", (("17", None),))
    }
    assert rels(
        "3. Bãi bỏ khoản 7 Điều 15 và Phụ lục I kèm theo của Nghị định số 128/2025/NĐ-CP ngày 11 "
        "tháng 6 năm 2025 của Chính phủ."
    ) == {("128", "repeal_provisions", (("15", "7"),))}


def test_dieu_khoan_het_hieu_luc_dung_truoc_so_hieu() -> None:
    line = (
        "2. Các quy định tại khoản 1, khoản 2 Điều 1, Điều 2, Điều 4 và khoản 2 Điều 5 Thông tư số "
        "37/2021/TT-BLĐTBXH ngày 31 tháng 12 năm 2021 hết hiệu lực thi hành kể từ ngày Thông tư này "
        "có hiệu lực."
    )
    assert rels(line) == {
        ("37", "repeal_provisions", (("1", "1"), ("1", "2"), ("2", None), ("4", None), ("5", "2")))
    }


def test_luat_co_ten_xen_giua_va_ngoai_le_tru() -> None:
    line = (
        "2. Luật Thanh tra số 11/2022/QH15 hết hiệu lực kể từ ngày Luật này có hiệu lực thi hành, "
        "trừ quy định tại khoản 1 và khoản 3 Điều 64 của Luật này."
    )
    assert rels(line) == {("11", "whole_except", ())}
    assert (
        rels(
            "e) Thông tư số 115/2013/TT-BTC ngày 20 tháng 8 năm 2013 của Bộ Tài chính trừ Phụ lục IV.",
        )
        == set()
    )  # không có dòng dẫn liệt kê thì không có động từ
    lines = (
        "Thông tư này thay thế các văn bản sau:",
        "e) Thông tư số 115/2013/TT-BTC ngày 20/8/2013 trừ Phụ lục IV.",
    )
    assert rels(*lines) == {("115", "whole_except", ())}


@pytest.mark.parametrize(
    "line",
    [
        # thay cụm từ, thay phụ lục: sửa đổi nội dung, không phải văn bản chết
        '3. Bãi bỏ cụm từ "sổ hộ khẩu" tại điểm g khoản 3 Điều 15 Nghị định số 45/2021/NĐ-CP.',
        "6. Thay thế: Phụ lục XII ban hành kèm theo Thông tư số 21/2021/TT-BLĐTBXH bằng Phụ lục XII.",
        "Bãi bỏ điểm a khoản 1 Điều 5 của Nghị định số 45/2021/NĐ-CP.",
        # số hiệu nằm trong phần mô tả của văn bản khác
        "Thông tư số 17/2010/TT-BTP hướng dẫn Nghị định số 126/2007/NĐ-CP đã được thay thế.",
    ],
)
def test_khong_nhan_cau_sua_doi_hoac_so_hieu_trong_mo_ta(line: str) -> None:
    assert rels(line) == set()


def test_so_hieu_sau_va_trong_mo_ta_van_ban_truoc_khong_nhan() -> None:
    lines = (
        "Các văn bản sau đây hết hiệu lực:",
        "a) Thông tư số 21/2007/TT-BLĐTBXH ngày 08 tháng 10 năm 2007 hướng dẫn chi tiết một số điều "
        "của Luật Người lao động Việt Nam đi làm việc ở nước ngoài và Nghị định số 126/2007/NĐ-CP;",
    )
    assert rels(*lines) == {("21", "expire", ())}


def test_bo_qua_van_ban_tu_noi_ve_minh() -> None:
    line = "Nghị định số 90/2019/NĐ-CP hết hiệu lực kể từ ngày 01/01/2021."
    assert rels(line, doc_id="90") == set()


def test_parse_provisions() -> None:
    assert parse_provisions("các khoản 4, 5, 6 và 24 Điều 1; khoản 2 Điều 3 của ") == (
        ("1", "4"),
        ("1", "5"),
        ("1", "6"),
        ("1", "24"),
        ("3", "2"),
    )
    assert parse_provisions("điểm a khoản 1 Điều 5 của ") is None
    assert parse_provisions('cụm từ "sổ hộ khẩu" tại Điều 5 ') is None


# ---- số hiệu trùng nhau: ngày ghi ngay sau số hiệu phải khớp văn bản trong kho -------------------

NQ102 = (
    "d) Nghị quyết số 102/NQ-CP ngày 03 tháng 7 năm 2020 của Chính phủ về giải pháp đối với biên "
    "chế sự nghiệp giáo dục và y tế hết hiệu lực kể từ ngày Nghị định này có hiệu lực."
)


def test_nam_ban_hanh_lech_thi_la_van_ban_khac_cung_so_hieu() -> None:
    """111/2022/NĐ-CP nói Nghị quyết 102/NQ-CP năm 2020; kho có Nghị quyết 102/NQ-CP năm 2018."""
    assert rels(NQ102, issue_dates={"102": date(2018, 8, 3)}) == set()
    assert rels(NQ102, issue_dates={"102": date(2020, 7, 3)}) == {("102", "expire", ())}


def test_khong_biet_ngay_ban_hanh_hoac_cau_khong_ghi_ngay_thi_giu_nhu_cu() -> None:
    assert rels(NQ102) == {("102", "expire", ())}
    assert rels(NQ102, issue_dates={}) == {("102", "expire", ())}
    line = "Nghị quyết số 102/NQ-CP hết hiệu lực kể từ ngày Nghị định này có hiệu lực."
    assert rels(line, issue_dates={"102": date(2018, 8, 3)}) == {("102", "expire", ())}


def test_so_hieu_chua_nam_cua_cau_thi_tin_so_hieu_hon_ngay_ban_hanh_trong_kho() -> None:
    """04/2019/TT-BNV trong kho ghi ngày ban hành 2001: lỗi metadata, không phải văn bản khác."""
    line = (
        "Thông tư này thay thế Thông tư số 04/2019/TT-BNV ngày 24 tháng 5 năm 2019 của Bộ trưởng "
        "Bộ Nội vụ hướng dẫn thực hiện mức lương cơ sở."
    )
    assert rels(line, issue_dates={"0419": date(2001, 4, 1)}) == {("0419", "replace", ())}


def test_ngay_viet_tat_va_loi_go_nam_van_doc_duoc() -> None:
    short = "Bãi bỏ Nghị quyết số 102/NQ-CP ngày 03/7/2020 của Chính phủ."
    typo = (
        "Nghị quyết số 102/NQ-CP ngày 03 tháng 7 nãm 2020 của Chính phủ hết hiệu lực kể từ ngày "
        "Nghị định này có hiệu lực."
    )
    assert rels(short, issue_dates={"102": date(2018, 8, 3)}) == set()
    assert rels(typo, issue_dates={"102": date(2018, 8, 3)}) == set()
