"""Đọc số tiếng Việt (`numbers.py`)."""

from __future__ import annotations

from lawrag.numbers import numbers_in, numbers_with_unit


def test_so_bat_dau_bang_0_la_so_thap_phan_khong_phai_hang_nghin() -> None:
    # "0,005 x L" của Thông tư 28/2021 từng bị đọc thành 5
    assert numbers_in("0,005 x L + (t - 1) x 0,003 x L") == [0.005, 1.0, 0.003]


def test_dau_phan_cach_hang_nghin_van_dung() -> None:
    assert numbers_in("3.500.000 đồng, 1,5 tháng, 28 triệu") == [3500000.0, 1.5, 28000000.0]


def test_chi_lay_so_co_don_vi_dung_ngay_sau() -> None:
    text = "2 x 6.000.000 = 12.000.000 đồng; nghỉ 12 ngày sau 12 tháng; thêm 28 triệu Đồng"
    assert numbers_with_unit(text, "đồng") == [12_000_000.0, 28_000_000.0]
    assert numbers_with_unit(text, "ngày") == [12.0]
    # Đơn vị ghép so theo từ đầu; "đồngx" không phải đơn vị đồng
    assert numbers_with_unit("6.000.000 đồng/tháng, 5 đồngx", "đồng/tháng") == [6_000_000.0]
    # Số vị trí (Điều 113) vẫn bị bỏ như `numbers_in`
    assert numbers_with_unit("Điều 113 ngày nghỉ", "ngày") == []
