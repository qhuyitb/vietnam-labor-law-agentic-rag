"""Tách thời điểm áp dụng từ câu hỏi (tất định)."""

from __future__ import annotations

from datetime import date

import pytest

from lawrag.agent.as_of import extract_as_of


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
