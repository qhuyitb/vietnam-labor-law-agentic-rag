"""Soát lời gọi calculate: bỏ sót số của câu hỏi, tỷ lệ không có trong đoạn luật (buổi đo 25/10)."""

from __future__ import annotations

from lawrag.agent.calc_check import (
    calculation_notes,
    rates_not_in_passage,
    unused_question_numbers,
)
from lawrag.tools.calculate import CalculateInput

ART98 = (
    "1. Người lao động làm thêm giờ được trả lương được tính theo đơn giá tiền lương như sau:\n"
    "a) Vào ngày thường, ít nhất bằng 150%;\n"
    "b) Vào ngày nghỉ hằng tuần, ít nhất bằng 200%;\n"
    "c) Vào ngày nghỉ lễ, tết, ngày nghỉ có hưởng lương, ít nhất bằng 300%"
)
TNLD = "1. Mức đóng bình thường bằng 0,5% quỹ tiền lương làm căn cứ đóng bảo hiểm xã hội."


def calc(expression: str, variables: dict[str, float], pid: str = "139264:98") -> CalculateInput:
    return CalculateInput(expression=expression, variables=variables, passage_id=pid)


def test_q5_10_quen_so_gio_thi_nhac() -> None:
    question = (
        "Người lao động có mức lương 60.000 đồng một giờ làm thêm 2 giờ vào ngày lễ tết. "
        "Tiền lương làm thêm tối thiểu là bao nhiêu?"
    )
    params = calc("luong_gio * 300%", {"luong_gio": 60000})
    assert unused_question_numbers(question, params) == [2.0]
    [note] = calculation_notes(question, params, ART98)
    assert "câu hỏi có số 2" in note and "gọi lại calculate" in note


def test_du_bien_thi_khong_nhac() -> None:
    question = "Lương 60.000 đồng một giờ, làm thêm 2 giờ vào ngày lễ. Được trả bao nhiêu?"
    params = calc("luong_gio * 300% * so_gio", {"luong_gio": 60000, "so_gio": 2})
    assert calculation_notes(question, params, ART98) == []


def test_so_viet_bang_chu_va_hang_so_trong_bieu_thuc_deu_tinh_la_da_dung() -> None:
    question = "Phải trả thêm ít nhất 2 tháng tiền lương, lương 14 triệu đồng thì là bao nhiêu?"
    assert unused_question_numbers(question, calc("luong_thang * 2", {"luong_thang": 14e6})) == []


def test_ngay_thang_va_so_dieu_khong_tinh_la_du_kien() -> None:
    question = "Ngày 14/04/2020, theo Điều 98, lương 50.000 đồng/giờ làm thêm 3 giờ được bao nhiêu?"
    params = calc("don_gia * 150% * so_gio", {"don_gia": 50000, "so_gio": 3})
    assert unused_question_numbers(question, params) == []


def test_q5_30_ty_le_0_05_khong_co_trong_doan_ghi_0_5_phan_tram() -> None:
    question = "Lương làm căn cứ đóng là 12 triệu đồng, doanh nghiệp đóng bao nhiêu vào quỹ?"
    wrong = calc("luong * 0.05", {"luong": 12e6}, pid="143470:4:1")
    assert rates_not_in_passage(wrong, TNLD) == [(0.05, 5.0)]
    [note] = calculation_notes(question, wrong, TNLD)
    assert "tỷ lệ 0,05 (5%)" in note and "các đoạn đã truy xuất" in note
    # Viết đúng như luật (0.5% hay 0.005) thì không nhắc
    assert rates_not_in_passage(calc("luong * 0.5%", {"luong": 12e6}), TNLD) == []
    assert rates_not_in_passage(calc("luong * 0.005", {"luong": 12e6}), TNLD) == []


def test_ty_le_co_trong_doan_va_mot_nua_khong_bi_nhac() -> None:
    assert rates_not_in_passage(calc("don_gia * 150% * so_gio", {}), ART98) == []
    half = "mỗi năm làm việc được trợ cấp một nửa tháng tiền lương"
    assert rates_not_in_passage(calc("luong * 0.5 * so_nam", {}), half) == []


def test_chua_co_doan_thi_bo_qua_phep_soat_ty_le() -> None:
    question = "Lương 12 triệu đồng thì đóng bao nhiêu?"
    assert calculation_notes(question, calc("luong * 0.05", {"luong": 12e6}), None) == []


def test_so_le_in_kieu_viet_nam_khong_dung_dang_khoa_hoc() -> None:
    """Số không nguyên in kiểu 1.234.567,5 và 0,00001, không ra `1,23457e+06` hay `1e-05`."""
    params = calc("luong * 0.00001", {"luong": 1}, pid="x:1")
    notes = calculation_notes("Lương 1.234.567,5 đồng một tháng thì đóng bao nhiêu?", params, TNLD)
    text = "\n".join(notes)
    assert "e+" not in text and "e-" not in text
    assert "câu hỏi có số 1.234.567,5 " in text
    assert "tỷ lệ 0,00001 (0,001%)" in text


def test_ty_le_phan_tram_lon_hon_100_khong_che_so_nho_cua_cau_hoi():
    # Buổi đo 01/11, q5-02: `luong_gio * 200%` bỏ sót "2 giờ" mà không có lời nhắc vì 200% / 100 = 2
    from lawrag.agent.calc_check import unused_question_numbers
    from lawrag.tools.calculate import CalculateInput

    params = CalculateInput(
        expression="luong_gio * 200%", variables={"luong_gio": 50000}, passage_id="139264:98"
    )
    question = "Lương 50.000 đồng/giờ, làm thêm 2 giờ vào ngày nghỉ hằng tuần thì được bao nhiêu?"
    assert unused_question_numbers(question, params) == [2.0]
    # 50% vẫn khớp với số 0,5 trong câu hỏi
    half = CalculateInput(expression="x * 50%", variables={"x": 1000}, passage_id="139264:46")
    assert unused_question_numbers("Hệ số 0,5 với mức 1.000 đồng", half) == []


def test_so_mo_ta_khoang_tinh_binh_quan_va_nam_thang_gop_khong_bi_nhac():
    # Buổi đo 01/11 (test): q5-06 "bình quân của 6 tháng liền kề", q5-14 "5 năm 6 tháng" gộp thành 5,5
    from lawrag.agent.calc_check import unused_question_numbers
    from lawrag.tools.calculate import CalculateInput

    q6 = "Có 4 năm làm việc, tiền lương bình quân của 6 tháng liền kề là 12 triệu đồng/tháng."
    p6 = CalculateInput(
        expression="luong * 1/2 * so_nam",
        variables={"luong": 12000000, "so_nam": 4},
        passage_id="139264:46",
    )
    assert unused_question_numbers(q6, p6) == []
    q14 = "Có 5 năm 6 tháng làm việc và tiền lương bình quân 6 tháng liền kề là 12 triệu đồng."
    p14 = CalculateInput(
        expression="t * 0.5 * luong",
        variables={"t": 5.5, "luong": 12000000},
        passage_id="139264:46",
    )
    assert unused_question_numbers(q14, p14) == []
    # Biến không khớp "5 năm 6 tháng" thì cụm đó vẫn được soát: dùng nhầm 4 năm thì nhắc cả 5 và 6
    # (trước 07/11 số 6 bị bỏ vì "năm 6" bị đọc nhầm là năm dương lịch)
    p4 = CalculateInput(
        expression="t * 0.5 * luong", variables={"t": 4, "luong": 12000000}, passage_id="139264:46"
    )
    assert unused_question_numbers(q14, p4) == [5.0, 6.0]
