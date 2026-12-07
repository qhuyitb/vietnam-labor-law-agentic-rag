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
    "115/2015/NĐ-CP": "11515",
    "135/2020/NĐ-CP": "135",
    "33/2023/NĐ-CP": "3323",
    "12/2020/TT-BCT": "1220",
    "37/2018/TT-BCT": "3718",
    "09/2017/TT-BCT": "0917",
    "3733/2002/QĐ-BYT": "3733",
    "30/2016/NĐ-CP": "3016",
    "38/2013/QH13": "3813",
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
    ("line", "target"),
    [
        # thay cụm từ, thay phụ lục, bãi bỏ một Điểm: sửa đổi nội dung, văn bản không chết, không
        # Điều nào chết; chỉ ghi `partial` để không tin cạnh mã 12 "thay cả văn bản" của nguồn
        (
            '3. Bãi bỏ cụm từ "sổ hộ khẩu" tại điểm g khoản 3 Điều 15 Nghị định số 45/2021/NĐ-CP.',
            "45",
        ),
        (
            "6. Thay thế: Phụ lục XII ban hành kèm theo Thông tư số 21/2021/TT-BLĐTBXH bằng Phụ lục XII.",
            "2121",
        ),
        ("Bãi bỏ điểm a khoản 1 Điều 5 của Nghị định số 45/2021/NĐ-CP.", "45"),
        # TT 18/2023/TT-BCT: nguồn ghi cạnh mã 12 tới TT 12/2020/TT-BCT, TT 37/2018/TT-BCT
        ("Bãi bỏ điểm b khoản 5 Điều 1 của Thông tư số 12/2020/TT-BCT.", "1220"),
        (
            "Điều 2. Thay thế, bãi bỏ một số điều của Thông tư số 09/2017/TT-BCT ngày 28 tháng 6 năm "
            "2017 của Bộ trưởng Bộ Công Thương.",
            "0917",
        ),
        # "Thay thế Điều/Khoản" là sửa nội dung điều khoản, không phải bãi bỏ
        ("Thay thế Điều 5 của Nghị định số 45/2021/NĐ-CP như sau:", "45"),
    ],
)
def test_cau_chi_dung_mot_phan_van_ban_ghi_partial(line: str, target: str) -> None:
    assert rels(line) == {(target, "partial", ())}


def test_cau_thay_cum_tu_o_hai_van_ban_chi_nhan_van_ban_dung_ngay_sau_phan() -> None:
    """Số hiệu thứ hai có số hiệu khác đứng trước trong cùng vế: không chắc vế đó nói về nó."""
    line = (
        "Thay thế cụm từ “Thiết bị kiểm tra khuyết tật kim loại bằng phương pháp từ và thẩm thấu” "
        "tại khoản 1 Điều 2 Thông tư số 37/2018/TT-BCT và cụm từ “Thiết bị kiểm tra khuyết tật kim "
        "loại bằng phương pháp từ, dòng điện xoáy và thẩm thấu” tại điểm d, khoản 2 Điều 4 Thông tư "
        "số 09/2017/TT-BCT thành “Thiết bị kiểm tra khuyết tật kim loại bằng phương pháp từ”."
    )
    assert rels(line) == {("3718", "partial", ())}


def test_khong_nhan_so_hieu_trong_mo_ta() -> None:
    line = "Thông tư số 17/2010/TT-BTP hướng dẫn Nghị định số 126/2007/NĐ-CP đã được thay thế."
    assert rels(line) == set()


def test_muc_liet_ke_mo_dau_bang_dieu_khoan_duoi_dong_dan() -> None:
    """NĐ 158/2025 Điều 44: mục c) chỉ cho vài Khoản của NĐ 135/2020 hết hiệu lực. Trước đây mục
    này bị bỏ qua, nên cạnh mã 12 sai của nguồn làm cả NĐ 135/2020 (lộ trình tuổi nghỉ hưu) bị ẩn."""
    lines = (
        "2. Kể từ ngày Nghị định này có hiệu lực thi hành, các Nghị định của Chính phủ và các điều "
        "khoản sau đây hết hiệu lực thi hành:",
        "a) Nghị định số 115/2015/NĐ-CP ngày 11 tháng 11 năm 2015 của Chính phủ quy định chi tiết "
        "một số điều của Luật Bảo hiểm xã hội về bảo hiểm xã hội bắt buộc;",
        "c) Khoản 2 Điều 3; các khoản 1, 3 Điều 7 và khoản 2 Điều 8 của Nghị định số 135/2020/NĐ-CP "
        "ngày 18 tháng 11 năm 2020 của Chính phủ quy định về tuổi nghỉ hưu.",
        "d) Các khoản 7, 8 và 9 Điều 38 của Nghị định số 33/2023/NĐ-CP ngày 10 tháng 6 năm 2023.",
    )
    assert rels(*lines) == {
        ("11515", "expire", ()),
        ("135", "repeal_provisions", (("3", "2"), ("7", "1"), ("7", "3"), ("8", "2"))),
        ("3323", "repeal_provisions", (("38", "7"), ("38", "8"), ("38", "9"))),
    }


def test_danh_sach_diem_khong_bien_thanh_ca_khoan() -> None:
    """NĐ 135/2020 Điều 8: chỉ điểm a, b khoản 1 Điều 8 của NĐ 33/2016 hết hiệu lực."""
    assert parse_provisions(
        "Các điểm a, b khoản 1 Điều 8; khoản 3 Điều 9 và khoản 2 Điều 12 của "
    ) == (
        ("9", "3"),
        ("12", "2"),
    )


def test_muc_liet_ke_duoi_dong_dan_thay_the_chi_la_partial() -> None:
    lines = ("Thông tư này thay thế các quy định sau:", "a) Điều 5 của Nghị định số 45/2021/NĐ-CP.")
    assert rels(*lines) == {("45", "partial", ())}


def test_phan_khong_phai_dieu_khoan_dung_truoc_so_hieu_het_hieu_luc() -> None:
    line = "Mục V và Mục VII Thông tư số 37/2021/TT-BLĐTBXH hết hiệu lực kể từ ngày 01/7/2025."
    assert rels(line) == {("37", "partial", ())}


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


def test_danh_sach_noi_bang_cham_phay_dung_chung_dong_tu_cuoi_dong() -> None:
    """TT 15/2016/TT-BYT Điều 6: "Các văn bản: A; B; Bảng 3 ... tại C; Mục V và Mục VII D, hết hiệu lực"."""
    line = (
        "2. Các văn bản: Thông tư số 08/2013/TT-BLĐTBXH ngày 10/6/2013 của Bộ trưởng quy định danh mục; "
        "Thông tư số 30/2013/TT-BLĐTBXH ngày 25/10/2013 hướng dẫn chẩn đoán; Bảng 3 tỷ lệ tổn thương cơ "
        "thể do bệnh nghề nghiệp tại Thông tư số 37/2021/TT-BLĐTBXH ngày 31/12/2021; Mục V và Mục VII "
        "Thông tư số 21/2007/TT-BLĐTBXH ngày 08/10/2007, hết hiệu lực kể từ ngày Thông tư này có hiệu lực."
    )
    assert rels(line) == {
        ("8", "expire", ()),
        ("30", "expire", ()),
        ("37", "partial", ()),
        ("21", "partial", ()),
    }


def test_ve_con_hieu_luc_khong_dung_chung_dong_tu_cua_ve_sau() -> None:
    line = (
        "Thông tư số 08/2013/TT-BLĐTBXH tiếp tục có hiệu lực; Thông tư số 30/2013/TT-BLĐTBXH hết hiệu "
        "lực kể từ ngày 01/7/2025."
    )
    assert rels(line) == {("30", "expire", ())}


def test_mot_phan_van_ban_dinh_kem_truoc_ban_hanh_kem_theo() -> None:
    """TT 09/2025/TT-BYT: tiêu chuẩn của vài yếu tố trong bộ tiêu chuẩn kèm QĐ 3733/2002/QĐ-BYT."""
    line = (
        "2. Tiêu chuẩn vệ sinh lao động đối với các yếu tố: Acrolein, Acrylamid, Asphalt (dạng khói), "
        "1,3-Butadien trong Tiêu chuẩn Vệ sinh lao động ban hành kèm theo Quyết định số "
        "3733/2002/QĐ-BYT ngày 10 tháng 10 năm 2002 của Bộ trưởng Bộ Y tế hết hiệu lực kể từ ngày "
        "Thông tư này có hiệu lực."
    )
    assert rels(line) == {("3733", "partial", ())}
    # cả văn bản đính kèm hết hiệu lực: không đoán là một phần
    assert (
        rels("Quy chế quản lý ban hành kèm theo Quyết định số 3733/2002/QĐ-BYT hết hiệu lực.")
        == set()
    )


def test_dong_khong_danh_muc_chen_giua_danh_sach_khong_lam_mat_dong_dan() -> None:
    """NĐ 158/2025 Điều 44: nguồn tách mục c) làm hai dòng, dòng sau không có chữ đánh mục."""
    lines = (
        "2. Kể từ ngày Nghị định này có hiệu lực thi hành, các điều khoản sau đây hết hiệu lực thi hành:",
        "c) Khoản 2 Điều 3 của Nghị định số 135/2020/NĐ-CP ngày 18 tháng 11 năm 2020.",
        "Phụ lục III ban hành kèm theo Nghị định số 135/2020/NĐ-CP ngày 18 tháng 11 năm 2020;",
        "d) Các khoản 7, 8 và 9 Điều 38 của Nghị định số 33/2023/NĐ-CP ngày 10 tháng 6 năm 2023.",
    )
    assert rels(*lines) == {
        ("135", "repeal_provisions", (("3", "2"),)),
        ("135", "partial", ()),
        ("3323", "repeal_provisions", (("38", "7"), ("38", "8"), ("38", "9"))),
    }


def test_parse_provisions_so_dung_tron_noi_tiep_dieu_hoac_khoan() -> None:
    # NĐ 45/2013: trước đây chỉ ra Điều 9
    assert parse_provisions("Các quy định tại Điều 9, 10, 11 và 14 của ") == (
        ("9", None),
        ("10", None),
        ("11", None),
        ("14", None),
    )
    assert parse_provisions("Điều 5 khoản 1, 2 của ") == (("5", "1"), ("5", "2"))


def test_parse_provisions_diem_viet_tach_khoi_khoan_bang_dau_phay() -> None:
    # "điểm d, khoản 2 Điều 4" là một Điểm, không phải cả khoản 2
    assert parse_provisions("điểm d, khoản 2 Điều 4; khoản 3 Điều 5 của ") == (("5", "3"),)
    # Điểm đã đủ khoản và Điều thì mục sau là khoản riêng
    assert parse_provisions("điểm a khoản 2 Điều 5, khoản 3 Điều 5 của ") == (("5", "3"),)


def test_tiep_tuc_thuc_hien_den_khi_van_ban_khac_het_hieu_luc() -> None:
    """Văn bản 180943 Điều 24: Điều 4, Điều 11 NĐ 30/2016 được giữ tới khi Luật Việc làm 38/2013
    hết hiệu lực. "Hết hiệu lực" là của Luật Việc làm, NĐ 30/2016 không chết (review #133)."""
    line = (
        "Đối với quy định tại điểm đ khoản 1, khoản 2 Điều 4 và Điều 11 Nghị định số "
        "30/2016/NĐ-CP tiếp tục thực hiện cho đến khi Luật Việc làm số 38/2013/QH13 ngày 16 tháng "
        "11 năm 2013 hết hiệu lực thi hành."
    )
    assert not any(target == "3016" for target, _, _ in rels(line))
    # câu ngắn hơn, chỉ "đến khi"
    assert (
        rels("Nghị định số 90/2019/NĐ-CP được áp dụng đến khi Nghị định khác hết hiệu lực.")
        == set()
    )
    # câu hết hiệu lực thường vẫn nhận như trước
    assert rels("Nghị định số 90/2019/NĐ-CP hết hiệu lực kể từ ngày 01/01/2021.") == {
        ("90", "expire", ())
    }
