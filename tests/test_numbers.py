"""Đọc số tiếng Việt (`numbers.py`)."""

from __future__ import annotations

from lawrag.numbers import numbers_in


def test_so_bat_dau_bang_0_la_so_thap_phan_khong_phai_hang_nghin() -> None:
    # "0,005 x L" của Thông tư 28/2021 từng bị đọc thành 5
    assert numbers_in("0,005 x L + (t - 1) x 0,003 x L") == [0.005, 1.0, 0.003]


def test_dau_phan_cach_hang_nghin_van_dung() -> None:
    assert numbers_in("3.500.000 đồng, 1,5 tháng, 28 triệu") == [3500000.0, 1.5, 28000000.0]
