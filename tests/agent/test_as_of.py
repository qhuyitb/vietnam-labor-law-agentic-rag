"""Tách thời điểm áp dụng từ câu hỏi (tất định)."""

from __future__ import annotations

from datetime import date

import pytest

from lawrag.agent.as_of import extract_as_of, extract_as_of_detail, precision_warning


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Ngày 01/07/2024, mức lương tối thiểu vùng I là bao nhiêu?", date(2024, 7, 1)),
        ("Từ ngày 01/07/2025, Luật Bảo hiểm xã hội nào có hiệu lực?", date(2025, 7, 1)),
        ("Ngày 9/9/2026 nghị định nào đang được áp dụng?", date(2026, 9, 9)),
        ("Kể từ ngày 1-1-2021 thì sao?", date(2021, 1, 1)),
        ("Ngày 30 tháng 6 năm 2024 lương tối thiểu là bao nhiêu?", date(2024, 6, 30)),
        ("Tháng 7/2024 lương tối thiểu vùng I là bao nhiêu?", date(2024, 7, 1)),
        ("Năm 2024 tuổi nghỉ hưu của lao động nam là bao nhiêu?", date(2024, 1, 1)),
        ("Tuổi nghỉ hưu vào năm 2028 của lao động nữ?", date(2028, 1, 1)),
    ],
)
def test_tach_thoi_diem(question: str, expected: date) -> None:
    assert extract_as_of(question) == expected


@pytest.mark.parametrize(
    "question",
    [
        "Bộ luật Lao động năm 2019 quy định thời gian thử việc thế nào?",
        "Luật Bảo hiểm xã hội năm 2014 còn hiệu lực không?",
        "Nghị định 74/2024/NĐ-CP quy định gì?",
        "Lương làm thêm giờ ngày thường tính thế nào?",
        "Ngày 31/02/2024 là ngày gì?",
    ],
)
def test_khong_co_thoi_diem(question: str) -> None:
    assert extract_as_of(question) is None


def test_ngay_day_du_uu_tien_hon_nam() -> None:
    q = "Ngày 01/01/2021 Bộ luật Lao động năm 2019 có hiệu lực không?"
    assert extract_as_of(q) == date(2021, 1, 1)


@pytest.mark.parametrize(
    "question",
    [
        "Nghị định 145/2020/NĐ-CP ngày 14/12/2020 quy định gì về thời giờ làm việc?",
        "Thông tư 10/2020/TT-BLĐTBXH  ngày 12/11/2020 hướng dẫn gì?",
        "Nghị định về hợp đồng lao động ban hành ngày 14/12/2020 có gì mới?",
        "Người sinh tháng 5/1965 nghỉ hưu năm nào?",
        "Người sinh ngày 01/05/1965 nghỉ hưu năm nào?",
        "Người sinh vào năm 1965 nghỉ hưu khi nào?",
        "Văn bản ký ngày 01/07/2024 có hiệu lực khi nào?",
        "Người vào làm từ năm 2010 được bao nhiêu ngày phép?",
        "Tôi làm việc từ năm 2010 đến nay thì trợ cấp thôi việc tính thế nào?",
        "Tôi làm từ ngày 01/03/2015 cho đến nay, nghỉ việc được trợ cấp gì?",
    ],
)
def test_ngay_khong_phai_thoi_diem_ap_dung(question: str) -> None:
    assert extract_as_of(question) is None


def test_phat_sinh_khong_phai_ngay_sinh() -> None:
    q = "Tranh chấp phát sinh ngày 01/03/2023 thì thời hiệu giải quyết là bao lâu?"
    assert extract_as_of(q) == date(2023, 3, 1)


def test_bo_qua_ngay_ban_hanh_nhung_giu_ngay_sau() -> None:
    q = "Nghị định 145/2020/NĐ-CP ngày 14/12/2020 áp dụng ngày 01/07/2024 thế nào?"
    assert extract_as_of(q) == date(2024, 7, 1)


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Ngày 01/07/2024, mức lương tối thiểu vùng I là bao nhiêu?", (date(2024, 7, 1), "day")),
        ("Tháng 7/2024 lương tối thiểu vùng I là bao nhiêu?", (date(2024, 7, 1), "month")),
        ("Năm 2024 tuổi nghỉ hưu của lao động nam là bao nhiêu?", (date(2024, 1, 1), "year")),
        ("Lương làm thêm giờ ngày thường tính thế nào?", None),
    ],
)
def test_do_chinh_xac_thoi_diem(question: str, expected: object) -> None:
    assert extract_as_of_detail(question) == expected


def test_precision_warning_theo_do_chinh_xac() -> None:
    assert precision_warning(date(2024, 7, 1), "day") is None
    assert precision_warning(date(2024, 1, 1), "year") == (
        "Câu hỏi chỉ nêu năm 2024; hệ thống áp dụng quy định có hiệu lực ngày 01/01/2024. "
        "Nếu quy định thay đổi trong năm, cần nêu ngày cụ thể."
    )
    assert precision_warning(date(2024, 7, 1), "month") == (
        "Câu hỏi chỉ nêu tháng 7/2024; hệ thống áp dụng quy định có hiệu lực ngày 01/07/2024."
    )
