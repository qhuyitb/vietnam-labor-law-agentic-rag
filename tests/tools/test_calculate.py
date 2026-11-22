"""Tool calculate: ba tình huống lao động trong TODO, danh sách trắng AST, phần trăm, độ chính xác."""

from __future__ import annotations

import pytest

from lawrag.tools.calculate import CalculateInput, calculate, normalize_expression


def calc(expression: str, passage_id: str = "139264:98:1", **variables: float):
    return calculate(
        None, CalculateInput(expression=expression, variables=variables, passage_id=passage_id)
    )


# --- Ba tình huống: làm thêm giờ, trợ cấp thôi việc, phép năm theo thâm niên ---


def test_overtime_on_a_normal_day_follows_article_98():
    """Khoản 1 Điều 98 BLLĐ: ngày thường ít nhất 150% đơn giá tiền lương giờ."""
    r = calc("don_gia * 150% * so_gio", don_gia=50000, so_gio=2)
    assert r.error is None
    assert r.result == 150000 and r.result_text == "150000"
    assert (r.passage_id, r.doc_id) == ("139264:98:1", "139264")
    assert r.steps == ["Thay số: don_gia = 50000, so_gio = 2", "50000 * 150 / 100 * 2 = 150000"]


def test_overtime_on_a_holiday_is_300_percent():
    r = calc("don_gia * 300% * so_gio", don_gia=60000, so_gio=2)
    assert r.result == 360000


def test_severance_allowance_follows_article_46():
    """Khoản 1 Điều 46: mỗi năm làm việc trợ cấp một nửa tháng tiền lương."""
    r = calc("so_nam * 1/2 * tien_luong", "139264:46:1", so_nam=10, tien_luong=10_000_000)
    assert r.result == 50_000_000 and r.doc_id == "139264"


def test_odd_months_count_as_half_or_full_year():
    """Điểm c Khoản 3 Điều 8 NĐ 145/2020: tháng lẻ ít hơn hoặc bằng 06 tháng tính bằng 1/2 năm."""
    r = calc("(1 + 1/2) * 1/2 * luong", "152668:8:3", luong=10_000_000)
    assert r.result == 7_500_000


def test_annual_leave_adds_one_day_per_full_five_years_article_114():
    """Điều 114: cứ đủ 05 năm làm việc thì tăng thêm 01 ngày phép."""
    r = calc("12 + floor(so_nam / 5)", "139264:114", so_nam=12)
    assert r.result == 14
    assert calc("12 + floor(so_nam / 5)", "139264:114", so_nam=4.9).result == 12


# --- Phần trăm, ký hiệu viết tay, độ chính xác ---


def test_percent_after_a_number_variable_or_bracket():
    assert normalize_expression("150%") == "150/100"
    assert calc("ty_le% * a", ty_le=75, a=200).result == 150
    assert calc("(a + b)% * 100", a=10, b=5).result == 15


def test_handwritten_symbols_are_accepted():
    assert calc("4 × 3 ÷ 2 − 1").result == 5


def test_decimal_arithmetic_has_no_float_drift():
    assert calc("0.1 + 0.2").result_text == "0.3"
    assert calc("luong / 26 * 3", luong=5_200_000).result_text == "600000"


def test_round_is_half_up_and_accepts_negative_digits():
    assert calc("round(2.5)").result == 3  # Python round() cho 2
    assert calc("round(1234567, -3)").result == 1235000
    assert calc("round(a / 3, 2)", a=10).result_text == "3.33"


def test_min_and_max_for_floors_and_caps():
    """Mức trần, mức sàn trong luật thường viết bằng min/max."""
    assert calc("min(luong, 20 * luong_co_so)", luong=50_000_000, luong_co_so=2_340_000).result == (
        46_800_000
    )
    assert calc("max(a, b)", a=3, b=7).result == 7


# --- Mọi thứ ngoài danh sách trắng bị từ chối, trả lỗi chứ không ném ---


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os').system('ls')",
        "open('x')",
        "a.__class__",
        "[1, 2][0]",
        "lambda: 1",
        "'abc'",
        "1 if 2 else 3",
        "a < b",
        "True + 1",
        "(lambda x: x)(1)",
        "eval('1+1')",
        "sum([1, 2])",
        "round(x=1)",
    ],
)
def test_rejects_anything_outside_the_whitelist(expression):
    r = calc(expression, a=1, b=2)
    assert r.result is None and r.error


def test_modulo_is_not_supported():
    r = calc("7 % 3")
    assert r.result is None and "phần trăm" in r.error


def test_errors_are_explained_for_the_agent_to_retry():
    assert "chưa có giá trị" in calc("don_gia * 2").error
    assert "chia cho 0" in calc("1 / a", a=0).error
    assert "cú pháp" in calc("2 *").error
    assert "dấu chấm" in calc("1,5 * 2").error
    assert "passage_id" in calc("1 + 1", passage_id="").error


def test_limits_stop_runaway_inputs():
    assert "số mũ" in calc("10 ** 100").error
    assert "số mũ" in calc("2 ** 0.5").error
    assert "giới hạn" in calc("a * a", a=1e9).error
    assert "dài quá" in calc("1+" * 200 + "1").error
    assert "phức tạp" in calc("+".join(["a"] * 60), a=1).error


def test_variable_names_must_be_plain_identifiers():
    r = calculate(
        None,
        CalculateInput(expression="1", variables={"đơn giá": 1}, passage_id="139264:98"),
    )
    assert r.error and "tên biến" in r.error


# --- Điều kiện và biểu thức cho bảng trường hợp (agent/calc_table.py) ---

from lawrag.tools.calculate import UnsafeExpressionError, evaluate_condition  # noqa: E402


def test_dieu_kien_so_sanh_va_logic():
    assert evaluate_condition("so_nam >= 20 and la_nam == 1", {"so_nam": 25, "la_nam": 1}) is True
    assert evaluate_condition("15 <= so_nam < 20", {"so_nam": 18}) is True
    assert evaluate_condition("15 <= so_nam < 20", {"so_nam": 20}) is False
    assert evaluate_condition("not (ngay_le == 1)", {"ngay_le": 0}) is True
    assert evaluate_condition("ngay_le == 1 or ngay_tuan == 1", {"ngay_le": 0, "ngay_tuan": 1})


def test_dieu_kien_rong_la_luon_dung():
    assert evaluate_condition("", {}) is True
    assert evaluate_condition("   ", {}) is True


def test_dieu_kien_co_phan_tram():
    variables = {"luong_moi": 7e6, "luong_cu": 1e7}
    assert evaluate_condition("luong_moi < 85% * luong_cu", variables) is True


@pytest.mark.parametrize(
    "expression", ["__import__('os')", "a.b > 1", "so_nam", "bien_la > 1", "so_nam > 'x'"]
)
def test_dieu_kien_ngoai_danh_sach_trang_bi_tu_choi(expression):
    with pytest.raises(UnsafeExpressionError):
        evaluate_condition(expression, {"so_nam": 1, "a": 1})


def test_dieu_kien_co_phan_tram_truoc_so_sanh_va_and_or_not():
    """`%` đứng trước and/or/not hay phép so sánh vẫn là phần trăm (ngưỡng suy giảm 5–30%...)."""
    assert evaluate_condition("ty_le >= 5% and ty_le <= 30%", {"ty_le": 0.2}) is True
    assert evaluate_condition("50% <= ty_le", {"ty_le": 0.4}) is False
    assert evaluate_condition("ty_le > 30% or ty_le < 5%", {"ty_le": 0.31}) is True
    assert evaluate_condition("not ty_le >= 81%", {"ty_le": 0.5}) is True
