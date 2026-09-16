"""Tool calculate: ba tình huống lao động, và mọi thứ ngoài danh sách trắng bị chặn."""

from __future__ import annotations

import pytest

from lawrag.tools.calculate import CalculateInput, calculate


def test_lam_them_gio_dieu_98() -> None:
    # Ngày thường ít nhất 150% đơn giá tiền lương theo giờ
    out = calculate(
        CalculateInput(
            expression="don_gia_gio * 1.5 * so_gio",
            variables={"don_gia_gio": 50000, "so_gio": 4},
            doc_id="139264",
            citation="Khoản 1 Điều 98 Bộ luật Lao động 45/2019/QH14",
        )
    )
    assert out.error is None and out.result == 300000.0
    assert out.doc_id == "139264" and "Điều 98" in out.citation
    assert out.steps[0].startswith("Thay số") and out.steps[1].endswith("= 300000")


def test_tro_cap_thoi_viec_dieu_46() -> None:
    # Mỗi năm làm việc được nửa tháng tiền lương
    out = calculate(
        CalculateInput(
            expression="0.5 * luong_binh_quan * so_nam",
            variables={"luong_binh_quan": 12_000_000, "so_nam": 3.5},
        )
    )
    assert out.result == 21_000_000.0


def test_phep_nam_theo_tham_nien_dieu_114() -> None:
    # Cứ đủ 5 năm làm việc thêm 1 ngày; 12 ngày cơ bản
    out = calculate(CalculateInput(expression="12 + floor(so_nam / 5)", variables={"so_nam": 11}))
    assert out.result == 14.0


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os').system('ls')",
        "(1).__class__",
        "x[0]",
        "lambda: 1",
        "open('f')",
        "'a' * 3",
        "max(1, 2, key=None)",
        "2 ** 1000",
        "a if 1 else 2",
    ],
)
def test_chan_moi_thu_ngoai_danh_sach_trang(expression: str) -> None:
    out = calculate(CalculateInput(expression=expression, variables={"x": 1, "a": 1}))
    assert out.result is None and out.error


def test_bien_chua_khai_bao_va_chia_cho_khong_tra_loi_ro() -> None:
    assert "chưa khai báo" in calculate(CalculateInput(expression="luong * 2")).error
    assert calculate(CalculateInput(expression="1 / 0")).error == "chia cho 0"
    assert "cú pháp" in calculate(CalculateInput(expression="1 +")).error


def test_ham_cho_phep_va_so_am() -> None:
    out = calculate(CalculateInput(expression="max(-3, round(2.6)) + abs(-1) + ceil(1.1)"))
    assert out.result == 6.0 and out.steps == ["max(-3, round(2.6)) + abs(-1) + ceil(1.1) = 6"]
