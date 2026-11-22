"""Bảng trường hợp cho câu tính toán (`agent/calc_table.py`): nhận diện câu cần tính, các phép kiểm
tất định và bộ giải.

Ví dụ chính là Điều 29 khoản 3 BLLĐ (chuyển làm công việc khác), chủ đề không có trong bộ kiểm thử;
các đoạn khác là văn bản tổng hợp viết riêng cho test.
"""

from __future__ import annotations

from tests.agent.fakes import settings
from tests.retrieval.fakes import make_chunk

from lawrag.agent.calc_table import check_table, needs_calc
from lawrag.agent.state import CalcCase, CalcFact, CalcTable, Calculation, new_state
from lawrag.tools.base import Passage

K3 = (
    "Người lao động chuyển sang làm công việc khác so với hợp đồng lao động được trả lương theo "
    "công việc mới. Nếu tiền lương của công việc mới thấp hơn tiền lương của công việc cũ thì được "
    "giữ nguyên tiền lương của công việc cũ trong thời hạn 30 ngày làm việc. Tiền lương theo công "
    "việc mới ít nhất phải bằng 85% tiền lương của công việc cũ nhưng không thấp hơn mức lương tối "
    "thiểu."
)
P29_K3 = Passage.from_chunk(make_chunk("139264", "29", K3, clause="3"))  # 139264:29:3
P29 = Passage.from_chunk(make_chunk("139264", "29", K3))  # 139264:29
QUESTION = (
    "Người lao động bị tạm thời chuyển sang làm công việc khác so với hợp đồng lao động đã được 40 "
    "ngày làm việc. Tiền lương của công việc cũ là 10 triệu đồng/tháng, của công việc mới là 7 "
    "triệu đồng/tháng, mức lương tối thiểu vùng (giả định) là 5 triệu đồng/tháng. Hiện nay người "
    "lao động được trả lương ít nhất bao nhiêu một tháng?"
)
CASE_QUOTES = [
    "được trả lương theo công việc mới",
    "Nếu tiền lương của công việc mới thấp hơn tiền lương của công việc cũ thì được giữ nguyên "
    "tiền lương của công việc cũ trong thời hạn 30 ngày làm việc",
    "Tiền lương theo công việc mới ít nhất phải bằng 85% tiền lương của công việc cũ nhưng không "
    "thấp hơn mức lương tối thiểu",
]


def table() -> CalcTable:
    return CalcTable(
        needs_calculation=True,
        asked="tiền lương tối thiểu một tháng",
        unit="đồng/tháng",
        facts=[
            CalcFact(name="so_ngay", value=40, quote="40 ngày làm việc"),
            CalcFact(name="luong_cu", value=10_000_000, quote="10 triệu đồng/tháng"),
            CalcFact(name="luong_moi", value=7_000_000, quote="7 triệu đồng/tháng"),
            CalcFact(name="luong_toi_thieu", value=5_000_000, quote="5 triệu đồng/tháng"),
        ],
        cases=[
            CalcCase(
                passage_id="139264:29",
                quotes=[CASE_QUOTES[0]],
                when="luong_moi >= luong_cu",
                formula="luong_moi",
            ),
            CalcCase(
                passage_id="139264:29",
                quotes=[CASE_QUOTES[1]],
                when="luong_moi < luong_cu and so_ngay <= 30",
                formula="luong_cu",
            ),
            CalcCase(
                passage_id="139264:29",
                quotes=[CASE_QUOTES[2]],
                when="luong_moi < luong_cu and so_ngay > 30",
                formula="max(luong_moi, 85% * luong_cu, luong_toi_thieu)",
            ),
        ],
    )


def with_fact(i: int, **changes) -> CalcTable:
    t = table()
    facts = list(t.facts)
    facts[i] = facts[i].model_copy(update=changes)
    return t.model_copy(update={"facts": facts})


def with_case(i: int, **changes) -> CalcTable:
    t = table()
    cases = list(t.cases)
    cases[i] = cases[i].model_copy(update=changes)
    return t.model_copy(update={"cases": cases})


def problems(t: CalcTable, question: str = QUESTION, passages=(P29_K3,)) -> str:
    found, solution = check_table(t, question, list(passages))
    assert solution is None
    return "\n".join(found)


# --- Bảng hợp lệ ---


def test_bang_hop_le_chon_dung_mot_truong_hop_va_tinh() -> None:
    found, solution = check_table(table(), QUESTION, [P29_K3])
    assert found == [] and solution is not None and solution.chosen == 2
    calc = solution.calculation
    assert calc.result_text == "8500000"
    # Bảng ghi id cấp Điều, ngữ cảnh chỉ có Khoản 3: phép tính trỏ đúng đoạn trích được
    assert calc.passage_id == "139264:29:3" and calc.doc_id == "139264"
    assert calc.steps[0].startswith("Trường hợp 3")


def test_passage_id_cap_khoan_khi_ngu_canh_giu_ca_dieu() -> None:
    t = table()
    t = t.model_copy(
        update={"cases": [c.model_copy(update={"passage_id": "139264:29:3"}) for c in t.cases]}
    )
    found, solution = check_table(t, QUESTION, [P29])
    assert found == [] and solution is not None


# --- Nhận diện câu cần tính ---

ON = settings(calc_table_enabled=True)


def state_of(question: str, **fields):
    s = new_state(question)
    s.update(fields)
    return s


def test_needs_calc_theo_co_va_cau_hoi() -> None:
    q = "Lương 50.000 đồng/giờ, làm thêm 2 giờ ngày thường được trả bao nhiêu?"
    assert needs_calc(state_of(q), ON) is True
    assert needs_calc(state_of(q), settings()) is False
    assert (
        needs_calc(state_of(q), settings(calc_table_enabled=True, calculate_enabled=False)) is False
    )
    assert (
        needs_calc(state_of("Năm 2028 tuổi nghỉ hưu của lao động nam là bao nhiêu?"), ON) is False
    )
    assert needs_calc(state_of("Điều 98 Bộ luật Lao động quy định gì?"), ON) is False


def test_needs_calc_khi_agent_da_goi_calculate() -> None:
    calc = Calculation(
        expression="a", variables={}, passage_id="139264:98", doc_id="139264", result_text="1"
    )
    assert needs_calc(state_of("Điều 98 quy định gì?", calculations=[calc]), ON) is True


# --- Phép kiểm 1–3: dữ kiện ---


def test_ten_du_kien_khong_hop_le_va_bi_trung() -> None:
    assert "tên dữ kiện không hợp lệ: Lương" in problems(with_fact(0, name="Lương"))
    assert "tên dữ kiện bị trùng: luong_cu" in problems(with_fact(2, name="luong_cu"))


def test_quote_du_kien_khong_co_trong_cau_hoi() -> None:
    assert "dữ kiện so_ngay: quote không có trong câu hỏi" in problems(
        with_fact(0, quote="45 ngày làm việc", value=45)
    )


def test_gia_tri_khong_khop_so_trong_quote() -> None:
    assert "dữ kiện so_ngay: giá trị 1 không khớp số trong quote" in problems(with_fact(0, value=1))


def test_du_kien_khac_0_thieu_quote() -> None:
    assert "dữ kiện luong_cu khác 0 nhưng thiếu quote" in problems(with_fact(1, quote=""))


def test_du_kien_dieu_kien_dang_co_khong_va_phan_tram_va_nam_thang_hop_le() -> None:
    question = (
        QUESTION + " Người lao động đã đóng bảo hiểm xã hội dưới 15 năm, có 5 năm 6 tháng làm việc,"
        " mức hưởng bằng 75 phần trăm."
    )
    extra = [
        CalcFact(name="duoi_15_nam", value=1, quote="dưới 15 năm"),
        CalcFact(name="thoi_gian", value=5.5, quote="5 năm 6 tháng"),
        CalcFact(name="ty_le", value=0.75, quote="75 phần trăm"),
    ]
    t = table()
    t = t.model_copy(update={"facts": [*t.facts, *extra]})
    # Ba dữ kiện thêm là số liệu thừa của bảng này: chỉ xét phép kiểm 2 (giá trị khớp quote)
    found, _ = check_table(t, question, [P29_K3])
    assert [p for p in found if "khớp số trong quote" in p or "thiếu quote" in p] == []


def test_co_co_khong_ma_quote_co_so_khong_duoc_dung_trong_cong_thuc() -> None:
    """ "không kể phụ cấp" cho phép giá trị 0/1, nhưng đưa 1 vào công thức thay cho 10 triệu là bỏ con
    số của câu hỏi mà vẫn qua phép kiểm 2 và 3."""
    question = QUESTION.replace(
        "công việc cũ là 10 triệu đồng/tháng",
        "công việc cũ là 10 triệu đồng/tháng không kể phụ cấp",
    )
    t = with_fact(1, value=1, quote="10 triệu đồng/tháng không kể phụ cấp")
    assert "dữ kiện luong_cu: giá trị 1 là cờ có/không" in problems(t, question)


def test_co_co_khong_ma_quote_co_so_van_dung_duoc_trong_dieu_kien() -> None:
    question = QUESTION + " Người lao động dưới 18 tuổi."
    t = table()
    t = t.model_copy(
        update={"facts": [*t.facts, CalcFact(name="duoi_18", value=1, quote="dưới 18 tuổi")]}
    )
    cases = list(t.cases)
    cases[2] = cases[2].model_copy(update={"when": cases[2].when + " and duoi_18 == 1"})
    found, solution = check_table(t.model_copy(update={"cases": cases}), question, [P29_K3])
    assert found == [] and solution is not None


def test_so_thang_dung_rieng_khong_doi_sang_nam() -> None:
    """ "6 tháng" chỉ nhận 6, không nhận 0,5 năm. Nới ra thì lượt test 17/11 (q5-18) có bảng dùng 0,5
    chỉ ở điều kiện, bỏ bước tính theo tỷ lệ mà vẫn đạt và ra số sai; giữ chặt để bảng đó bị giữ lại."""
    t = table()
    t = t.model_copy(
        update={"facts": [*t.facts, CalcFact(name="thoi_gian", value=0.5, quote="6 tháng")]}
    )
    found, _ = check_table(t, QUESTION + " Đã làm 6 tháng.", [P29_K3])
    assert "dữ kiện thoi_gian: giá trị 0,5 không khớp số trong quote '6 tháng'" in found


def test_so_trong_cau_hoi_khong_co_du_kien_nao_chua() -> None:
    question = QUESTION.replace("40 ngày làm việc", "40 ngày làm việc trong 2 đợt")
    assert "câu hỏi có số 2 nhưng không dữ kiện nào chứa số này trong quote" in problems(
        table(), question
    )


# --- Phép kiểm 4–6: trường hợp ---


def test_passage_id_khong_co_trong_ngu_canh() -> None:
    assert "trường hợp 1: passage_id 139264:30 không có trong ngữ cảnh" in problems(
        with_case(0, passage_id="139264:30")
    )


def test_quote_truong_hop_khong_khop_nguyen_van() -> None:
    bad = with_case(2, quotes=["Tiền lương được trả gấp đôi khi chuyển sang công việc khác"])
    assert "trường hợp 3: quote" in problems(bad)
    assert "không khớp nguyên văn đoạn nào trong ngữ cảnh" in problems(bad)


def test_truong_hop_khong_co_quote() -> None:
    """Không quote thì không gì nối công thức với câu luật (phép kiểm 8 chỉ xét tỷ lệ)."""
    bad = with_case(2, quotes=[], formula="luong_moi * 3")
    assert "trường hợp 3: thiếu quote nguyên văn câu luật" in problems(bad)


def test_ma_van_ban_tron_khong_phai_doan() -> None:
    assert "trường hợp 1: passage_id 139264 không có trong ngữ cảnh" in problems(
        with_case(0, passage_id="139264")
    )


P98_K1 = Passage.from_chunk(
    make_chunk(
        "139264",
        "98",
        "Vào ngày thường, ít nhất bằng 150%; vào ngày nghỉ hằng tuần, ít nhất bằng 200%.",
        clause="1",
    )
)
P56_K1 = Passage.from_chunk(
    make_chunk(
        "152668",
        "56",
        "Tiền lương làm thêm giờ = Tiền lương giờ thực trả của ngày làm việc bình thường x Mức ít "
        "nhất 150% hoặc 200% hoặc 300% x Số giờ làm thêm.",
        clause="1",
    )
)
Q98 = "Lương 60.000 đồng/giờ, làm thêm 3 giờ vào ngày thường thì được trả ít nhất bao nhiêu?"


def overtime(*quotes: str, passage_id: str = "152668:56:1") -> CalcTable:
    return CalcTable(
        needs_calculation=True,
        facts=[
            CalcFact(name="luong_gio", value=60_000, quote="60.000 đồng/giờ"),
            CalcFact(name="so_gio", value=3, quote="3 giờ"),
        ],
        cases=[
            CalcCase(
                passage_id=passage_id,
                quotes=list(quotes),
                formula="luong_gio * 150% * so_gio",
            )
        ],
    )


def test_quote_lay_tu_nhieu_doan_cua_ngu_canh() -> None:
    """Công thức của nghị định gộp với tỷ lệ của khoản luật gốc (như `calc_check`): mỗi quote khớp một
    đoạn bất kỳ của ngữ cảnh, ít nhất một quote nằm trong đoạn `passage_id`."""
    t = overtime(
        "Tiền lương làm thêm giờ = Tiền lương giờ thực trả", "Vào ngày thường, ít nhất bằng 150%"
    )
    found, solution = check_table(t, Q98, [P56_K1, P98_K1])
    assert found == [] and solution is not None
    assert solution.calculation.result_text == "270000"
    assert solution.calculation.passage_id == "152668:56:1"


def test_khong_quote_nao_nam_trong_doan_passage_id() -> None:
    t = overtime("Vào ngày thường, ít nhất bằng 150%")
    assert "không quote nào nằm trong đoạn 152668:56:1" in problems(t, Q98, [P56_K1, P98_K1])


def test_id_cap_dieu_khi_ngu_canh_chi_co_khoan_thi_tro_khoan_chua_quote() -> None:
    t = overtime("Vào ngày thường, ít nhất bằng 150%", passage_id="139264:98")
    other = Passage.from_chunk(make_chunk("139264", "98", "Làm thêm giờ vào ban đêm.", clause="2"))
    found, solution = check_table(t, Q98, [other, P98_K1])
    assert found == [] and solution is not None
    assert solution.calculation.passage_id == "139264:98:1"


def test_du_kien_khong_quote_khong_duoc_dung_trong_cong_thuc() -> None:
    """Câu hỏi không nêu mức lương mà mô hình đặt bằng 0: không được ra con số 0 "đã kiểm"."""
    t = overtime("Vào ngày thường, ít nhất bằng 150%", passage_id="139264:98:1")
    facts = [CalcFact(name="luong_gio", value=0, quote=""), t.facts[1]]
    question = "Làm thêm 3 giờ vào ngày thường thì được trả ít nhất bao nhiêu?"
    found = problems(t.model_copy(update={"facts": facts}), question, [P98_K1])
    assert "dữ kiện luong_gio dùng trong công thức nhưng không có quote trong câu hỏi" in found


def test_du_kien_khong_quote_van_dung_duoc_trong_dieu_kien() -> None:
    t = with_fact(0, value=40)  # giữ bảng hợp lệ
    t = t.model_copy(update={"facts": [*t.facts, CalcFact(name="ngay_le", value=0, quote="")]})
    cases = list(t.cases)
    cases[2] = cases[2].model_copy(update={"when": cases[2].when + " and ngay_le == 0"})
    found, solution = check_table(t.model_copy(update={"cases": cases}), QUESTION, [P29_K3])
    assert found == [] and solution is not None


def test_du_kien_co_so_phai_duoc_dung() -> None:
    """Spec: mọi số liệu của câu hỏi phải được dùng. Lượt dev 17/11: bảng bỏ quên số giờ trong công
    thức (`luong_gio * 300%`) mà vẫn "đạt", ra một nửa con số đúng."""
    t = overtime("Vào ngày thường, ít nhất bằng 150%", passage_id="139264:98:1")
    t = t.model_copy(
        update={"cases": [t.cases[0].model_copy(update={"formula": "luong_gio * 150%"})]}
    )
    assert "dữ kiện so_gio có số trong câu hỏi nhưng trường hợp 1 không dùng" in problems(
        t, Q98, [P98_K1]
    )


def test_dieu_kien_true_false_kieu_json() -> None:
    """Mô hình hay viết `true` cho trường hợp luôn áp dụng (lượt dev 17/11)."""
    t = overtime("Vào ngày thường, ít nhất bằng 150%", passage_id="139264:98:1")
    t = t.model_copy(update={"cases": [t.cases[0].model_copy(update={"when": "true"})]})
    found, solution = check_table(t, Q98, [P98_K1])
    assert found == [] and solution is not None


P_TNLD = Passage.from_chunk(
    make_chunk(
        "1",
        "3",
        "Ít nhất bằng 1,5 tháng tiền lương nếu bị suy giảm khả năng lao động từ 5% đến 10%; nếu bị "
        "suy giảm khả năng lao động từ 11% đến 80% thì cứ tăng 1% sẽ được cộng thêm 0,3 tháng tiền "
        "lương.",
    )
)


def test_he_so_thap_phan_viet_trong_quote_khong_phai_ty_le() -> None:
    """ "cộng thêm 0,3 tháng tiền lương" là hệ số có trong quote, không phải tỷ lệ 30% (lượt dev 17/11:
    bảng đúng bị giữ lại vì "tỷ lệ 40% không có trong quote")."""
    t = CalcTable(
        needs_calculation=True,
        facts=[
            CalcFact(name="ty_le", value=20, quote="suy giảm 20%"),
            CalcFact(name="luong", value=9_000_000, quote="9 triệu đồng"),
        ],
        cases=[
            CalcCase(
                passage_id="1:3",
                quotes=[
                    "nếu bị suy giảm khả năng lao động từ 11% đến 80% thì cứ tăng 1% sẽ được cộng "
                    "thêm 0,3 tháng tiền lương"
                ],
                when="ty_le >= 11 and ty_le <= 80",
                formula="(1.5 + (ty_le - 10) * 0.3) * luong",
            )
        ],
    )
    question = (
        "Tôi bị suy giảm 20% khả năng lao động, lương 9 triệu đồng. Được bồi thường bao nhiêu?"
    )
    found, solution = check_table(t, question, [P_TNLD])
    assert found == [] and solution is not None
    assert solution.calculation.result_text == "40500000"


def test_bien_chua_co_trong_du_kien() -> None:
    bad = with_case(2, formula="max(luong_moi, 85% * luong_cu, luong_vung)")
    assert "trường hợp 3: biến luong_vung chưa có trong dữ kiện" in problems(bad)


def test_dieu_kien_va_cong_thuc_sai_cu_phap() -> None:
    assert "trường hợp 1: điều kiện lỗi" in problems(with_case(0, when="luong_moi >="))
    assert "trường hợp 1: công thức lỗi" in problems(with_case(0, formula="luong_moi +"))


# --- Phép kiểm 7: đúng một trường hợp khớp ---


def test_khong_truong_hop_nao_khop() -> None:
    bad = with_case(2, when="luong_moi < luong_cu and so_ngay > 50")
    assert "không trường hợp nào khớp dữ kiện" in problems(bad)


def test_nhieu_truong_hop_cung_khop() -> None:
    # Trường hợp 2 ra 10 triệu, trường hợp 3 ra 8,5 triệu: chọn bên nào cũng được là mơ hồ
    bad = with_case(1, when="luong_moi < luong_cu")
    assert "nhiều trường hợp cùng khớp (2, 3)" in problems(bad)


def test_nhieu_truong_hop_cung_khop_cung_ket_qua_lay_truong_hop_dau() -> None:
    # Văn bản hướng dẫn nhắc lại đúng mức của luật: hai dòng cùng khớp nhưng cùng một con số
    t = table()
    repeat = t.cases[2].model_copy(
        update={"formula": "max(85% * luong_cu, luong_moi, luong_toi_thieu)"}
    )
    t = t.model_copy(update={"cases": [*t.cases, repeat]})
    found, solution = check_table(t, QUESTION, [P29_K3])
    assert found == [] and solution is not None and solution.chosen == 2
    assert solution.calculation.result_text == "8500000"


def test_cung_ket_qua_chon_truong_hop_dau_qua_phep_kiem() -> None:
    # Dòng đầu gắn nhầm quote (không có 85%), dòng nhắc lại có quote đúng: dòng sau là căn cứ
    t = table()
    wrong_quote = t.cases[2].model_copy(update={"quotes": [CASE_QUOTES[0]]})
    t = t.model_copy(update={"cases": [t.cases[0], t.cases[1], wrong_quote, t.cases[2]]})
    found, solution = check_table(t, QUESTION, [P29_K3])
    assert found == [] and solution is not None and solution.chosen == 3


def test_cung_ket_qua_khong_dong_nao_qua_phep_kiem() -> None:
    t = table()
    wrong_quote = t.cases[2].model_copy(update={"quotes": [CASE_QUOTES[0]]})
    t = t.model_copy(update={"cases": [t.cases[0], t.cases[1], wrong_quote, wrong_quote]})
    assert "trường hợp 3: tỷ lệ 85% không có trong quote" in problems(t)


def test_nhieu_truong_hop_cung_khop_co_cong_thuc_loi_van_mo_ho() -> None:
    t = table()
    broken = t.cases[2].model_copy(update={"formula": "luong_cu / (so_ngay - 40)"})
    t = t.model_copy(update={"cases": [*t.cases, broken]})
    assert "nhiều trường hợp cùng khớp (3, 4)" in problems(t)


# --- Phép kiểm 8–10: trường hợp được chọn ---


def test_ty_le_khong_co_trong_quote_cua_truong_hop() -> None:
    bad = with_case(2, formula="max(luong_moi, 90% * luong_cu, luong_toi_thieu)")
    assert "trường hợp 3: tỷ lệ 90% không có trong quote của trường hợp" in problems(bad)


def test_it_nhat_trong_quote_phai_co_trong_cong_thuc() -> None:
    bad = with_case(2, formula="max(luong_moi, luong_toi_thieu)")
    assert "mà công thức không có số 85" in problems(bad)


P66 = Passage.from_chunk(
    make_chunk(
        "175027",
        "66",
        "Lao động nam: 45% tương ứng 20 năm đóng, sau đó cứ thêm mỗi năm đóng thì tính thêm 2%, "
        "mức tối đa bằng 75%.",
    )
)
Q66 = "Lao động nam có 38 năm đóng, lương 12 triệu đồng. Lương hưu là bao nhiêu?"


def pension(formula: str) -> CalcTable:
    return CalcTable(
        needs_calculation=True,
        facts=[
            CalcFact(name="so_nam", value=38, quote="38 năm đóng"),
            CalcFact(name="luong", value=12_000_000, quote="12 triệu đồng"),
        ],
        cases=[
            CalcCase(
                passage_id="175027:66",
                quotes=[
                    "Lao động nam: 45% tương ứng 20 năm đóng, sau đó cứ thêm mỗi năm đóng thì "
                    "tính thêm 2%, mức tối đa bằng 75%"
                ],
                formula=formula,
            )
        ],
    )


def test_toi_da_trong_quote_phai_ap_vao_cong_thuc() -> None:
    bad = pension("luong * (45% + 2% * (so_nam - 20))")
    assert "mà công thức không có số 75" in problems(bad, Q66, [P66])
    found, solution = check_table(pension("luong * min(45% + 2% * (so_nam - 20), 75%)"), Q66, [P66])
    assert found == [] and solution is not None
    assert solution.calculation.result_text == "9000000"


P114 = Passage.from_chunk(
    make_chunk(
        "139264",
        "114",
        "Cứ đủ 05 năm làm việc cho một người sử dụng lao động thì số ngày nghỉ hằng năm được tăng "
        "thêm tương ứng 01 ngày.",
    )
)
Q114 = "Làm việc 12 năm, được 12 ngày phép năm. Tổng số ngày nghỉ hằng năm là bao nhiêu?"


def leave(formula: str) -> CalcTable:
    return CalcTable(
        needs_calculation=True,
        facts=[
            CalcFact(name="so_nam", value=12, quote="12 năm"),
            CalcFact(name="ngay_co_ban", value=12, quote="12 ngày phép năm"),
        ],
        cases=[
            CalcCase(
                passage_id="139264:114",
                quotes=[
                    "Cứ đủ 05 năm làm việc cho một người sử dụng lao động thì số ngày nghỉ hằng năm "
                    "được tăng thêm tương ứng 01 ngày"
                ],
                formula=formula,
            )
        ],
    )


P_CAP = Passage.from_chunk(
    make_chunk(
        "1",
        "7",
        "Mức hỗ trợ bằng 50% tiền lương nhưng không quá 5.000.000 đồng; tổng mức hưởng tối đa bằng "
        "75% mức bình quân.",
    )
)
Q_CAP = "Lương 14 triệu đồng, mức bình quân 8 triệu đồng. Được hỗ trợ bao nhiêu?"


def capped(formula: str, quote: str, with_average: bool = True) -> CalcTable:
    facts = [CalcFact(name="luong", value=14_000_000, quote="14 triệu đồng")]
    if with_average:
        facts.append(CalcFact(name="binh_quan", value=8_000_000, quote="8 triệu đồng"))
    return CalcTable(
        needs_calculation=True,
        facts=facts,
        cases=[CalcCase(passage_id="1:7", quotes=[quote], formula=formula)],
    )


def test_gioi_han_doc_so_kieu_viet_nam() -> None:
    """ "không quá 5.000.000 đồng" là 5 triệu, không phải 5; "tối đa bằng 75%" nhận cả 0.75."""
    quote = "Mức hỗ trợ bằng 50% tiền lương nhưng không quá 5.000.000 đồng"
    question = "Lương 14 triệu đồng. Được hỗ trợ bao nhiêu?"
    found, solution = check_table(
        capped("min(50% * luong, 5000000)", quote, with_average=False), question, [P_CAP]
    )
    assert found == [] and solution is not None and solution.calculation.result_text == "5000000"
    assert "mà công thức không có số 5.000.000" in problems(
        capped("50% * luong", quote, with_average=False), question, [P_CAP]
    )
    found, solution = check_table(
        capped("min(luong, 0.75 * binh_quan)", "tổng mức hưởng tối đa bằng 75% mức bình quân"),
        Q_CAP,
        [P_CAP],
    )
    assert found == [] and solution is not None


P_MIN = Passage.from_chunk(
    make_chunk(
        "1",
        "9",
        "Người sử dụng lao động phải trả thêm một khoản tiền ít nhất bằng 03 tháng tiền lương; "
        "khoản hỗ trợ không quá 03 tháng tiền lương.",
    )
)


def min_table(formula: str, quote: str) -> CalcTable:
    return CalcTable(
        needs_calculation=True,
        facts=[
            CalcFact(name="so_thang", value=3, quote="ít nhất 3 tháng tiền lương"),
            CalcFact(name="luong", value=9_000_000, quote="9 triệu đồng"),
        ],
        cases=[CalcCase(passage_id="1:9", quotes=[quote], formula=formula)],
    )


def test_muc_toi_thieu_la_du_kien_trong_cong_thuc() -> None:
    """ "ít nhất bằng 03 tháng tiền lương" mà câu hỏi cũng nêu 3 tháng: số 3 đã vào công thức qua dữ
    kiện là đã áp mức tối thiểu (lượt dev 17/11 giữ nhầm bảng đúng). Cụm "không quá" thì vẫn phải
    viết số đó trong công thức (min)."""
    question = "Công ty phải trả thêm ít nhất 3 tháng tiền lương, lương 9 triệu đồng. Là bao nhiêu?"
    floor_quote = "phải trả thêm một khoản tiền ít nhất bằng 03 tháng tiền lương"
    found, solution = check_table(min_table("so_thang * luong", floor_quote), question, [P_MIN])
    assert found == [] and solution is not None
    assert solution.calculation.result_text == "27000000"
    cap_quote = "khoản hỗ trợ không quá 03 tháng tiền lương"
    assert "mà công thức không có số 3" in problems(
        min_table("so_thang * luong", cap_quote), question, [P_MIN]
    )


def test_gioi_han_ap_bang_dieu_kien_cua_truong_hop() -> None:
    """Mức trần áp bằng điều kiện tách trường hợp (`... <= 5000000`) cũng là đã dùng, như min(...)
    (lượt test 17/11, q2-39)."""
    quote = "Mức hỗ trợ bằng 50% tiền lương nhưng không quá 5.000.000 đồng"
    t = CalcTable(
        needs_calculation=True,
        facts=[CalcFact(name="luong", value=8_000_000, quote="8 triệu đồng")],
        cases=[
            CalcCase(
                passage_id="1:7",
                quotes=[quote],
                when="50% * luong <= 5000000",
                formula="50% * luong",
            ),
            CalcCase(
                passage_id="1:7", quotes=[quote], when="50% * luong > 5000000", formula="5000000"
            ),
        ],
    )
    found, solution = check_table(t, "Lương 8 triệu đồng. Được hỗ trợ bao nhiêu?", [P_CAP])
    assert found == [] and solution is not None and solution.calculation.result_text == "4000000"


def test_cu_du_n_nam_phai_lam_tron_xuong() -> None:
    assert "nên công thức phải dùng floor(...) với số 5" in problems(
        leave("ngay_co_ban + so_nam / 5"), Q114, [P114]
    )
    found, solution = check_table(leave("ngay_co_ban + floor(so_nam / 5)"), Q114, [P114])
    assert found == [] and solution is not None
    assert solution.calculation.result_text == "14"


def test_ket_qua_am() -> None:
    t = table().model_copy(
        update={
            "cases": [
                CalcCase(
                    passage_id="139264:29",
                    quotes=[CASE_QUOTES[0]],
                    when="",
                    formula="luong_moi - luong_cu",
                )
            ]
        }
    )
    assert "kết quả âm hoặc không hữu hạn" in problems(t)


# --- Phép kiểm 11–15: điều kiện, đại lượng hỏi và nguồn của bảng phải có căn cứ ---


def test_hang_so_trong_dieu_kien_phai_co_trong_luat() -> None:
    """Ngưỡng 40 chỉ có trong câu hỏi, không có trong quote hay đoạn luật nào: ngưỡng tự đặt."""
    t = table()
    cases = list(t.cases)
    cases[1] = cases[1].model_copy(update={"when": "luong_moi < luong_cu and so_ngay <= 40"})
    cases[2] = cases[2].model_copy(update={"when": "luong_moi < luong_cu and so_ngay > 40"})
    assert "trường hợp 2: điều kiện dùng số 40 không có trong quote luật nào của bảng" in problems(
        t.model_copy(update={"cases": cases})
    )


def test_hang_so_0_1_nguong_cua_truong_hop_anh_em_va_cua_doan_hop_le() -> None:
    """0/1 là cờ có/không; ngưỡng 30 nằm trong quote của trường hợp 2 mà trường hợp 3 ("ngược lại")
    dùng được; ngưỡng 85 có trong đoạn của trường hợp dù không có trong quote của nó."""
    t = table()
    t = t.model_copy(update={"facts": [*t.facts, CalcFact(name="la_nam", value=0, quote="")]})
    cases = list(t.cases)
    cases[0] = cases[0].model_copy(update={"when": "luong_moi >= luong_cu and 85 > 0"})
    cases[2] = cases[2].model_copy(update={"when": cases[2].when + " and la_nam != 1"})
    found, solution = check_table(t.model_copy(update={"cases": cases}), QUESTION, [P29_K3])
    assert found == [] and solution is not None


def test_dieu_kien_cau_hoi_neu_ro_phai_duoc_dung() -> None:
    """Câu hỏi nêu "không làm thêm giờ" mà không trường hợp nào dùng: bảng không phân biệt theo điều
    kiện câu hỏi nêu (lượt test 18/11). Dùng trong điều kiện hay trong công thức đều được."""
    question = QUESTION + " Người lao động không làm thêm giờ."
    flag = CalcFact(name="lam_them", value=0, quote="không làm thêm giờ")
    t = table()
    t = t.model_copy(update={"facts": [*t.facts, flag]})
    assert (
        "dữ kiện lam_them là điều kiện câu hỏi nêu rõ ('không làm thêm giờ') nhưng không trường hợp "
        "nào dùng" in problems(t, question)
    )
    for field, expression in (
        ("when", "luong_moi < luong_cu and so_ngay > 30 and lam_them == 0"),
        ("formula", "max(luong_moi, 85% * luong_cu, luong_toi_thieu) * (1 - lam_them)"),
    ):
        cases = list(t.cases)
        cases[2] = cases[2].model_copy(update={field: expression})
        found, solution = check_table(t.model_copy(update={"cases": cases}), question, [P29_K3])
        assert found == [] and solution is not None


def test_co_khong_quote_khong_bi_doi_dung() -> None:
    t = table()
    t = t.model_copy(update={"facts": [*t.facts, CalcFact(name="ngay_le", value=0, quote="")]})
    found, solution = check_table(t, QUESTION, [P29_K3])
    assert found == [] and solution is not None


P_EXTRA = Passage.from_chunk(
    make_chunk(
        "1",
        "11",
        "Người lao động làm công việc độc hại được trả lương ít nhất bằng 130% tiền lương của công "
        "việc bình thường, tức được trả thêm ít nhất bằng 30% tiền lương.",
    )
)
TOTAL_QUOTE = "được trả lương ít nhất bằng 130% tiền lương của công việc bình thường"
EXTRA_QUOTE = "được trả thêm ít nhất bằng 30% tiền lương"
Q_EXTRA = (
    "Lương 60.000 đồng/giờ, làm 4 giờ công việc độc hại. Phần tiền lương trả thêm là bao nhiêu?"
)


def extra_table(formula: str, quote: str) -> CalcTable:
    return CalcTable(
        needs_calculation=True,
        facts=[
            CalcFact(name="luong_gio", value=60_000, quote="60.000 đồng/giờ"),
            CalcFact(name="so_gio", value=4, quote="4 giờ"),
        ],
        cases=[CalcCase(passage_id="1:11", quotes=[quote], formula=formula)],
    )


def test_hoi_phan_tang_them_thi_cong_thuc_khong_duoc_la_tong() -> None:
    for formula, quote in (
        ("(luong_gio + luong_gio * 30%) * so_gio", EXTRA_QUOTE),
        ("luong_gio * 130% * so_gio", TOTAL_QUOTE),
    ):
        assert "câu hỏi hỏi phần tăng thêm nhưng công thức của trường hợp 1 tính tổng" in problems(
            extra_table(formula, quote), Q_EXTRA, [P_EXTRA]
        )
    for formula, quote in (
        ("luong_gio * 30% * so_gio", EXTRA_QUOTE),
        ("luong_gio * 130% * so_gio - luong_gio * so_gio", TOTAL_QUOTE),
        # Không có tỷ lệ % thì không đọc được phần nào là lương gốc: không bắt
        ("luong_gio * 0.3 * so_gio", EXTRA_QUOTE),
    ):
        found, solution = check_table(extra_table(formula, quote), Q_EXTRA, [P_EXTRA])
        assert found == [] and solution is not None
        assert solution.calculation.result_text == "72000"


def test_tang_them_o_phan_du_kien_khong_bi_bat() -> None:
    question = (
        "Lương 60.000 đồng/giờ, phần trả thêm áp dụng khi làm 4 giờ công việc độc hại. Tổng tiền "
        "lương là bao nhiêu?"
    )
    t = extra_table("(luong_gio + luong_gio * 30%) * so_gio", EXTRA_QUOTE)
    found, solution = check_table(t, question, [P_EXTRA])
    assert found == [] and solution is not None


P_FORMULA_DAY = Passage.from_chunk(
    make_chunk(
        "7",
        "20",
        "Tiền lương làm việc ca ngày = Tiền lương giờ x 100% x Số giờ làm việc ca ngày.",
        clause="1",
    )
)
# Công thức dạng bảng (cột ngăn bằng `|`), vế trái dài hơn và chứa vế trái của đoạn kia
P_FORMULA_LONG = Passage.from_chunk(
    make_chunk(
        "7",
        "21",
        "Trường hợp kéo dài ca thì tính như sau:\n"
        "| Tiền lương làm việc ca ngày kéo dài | = | Tiền lương giờ x 120% x Số giờ kéo dài |",
        clause="1",
    )
)
Q_SHIFT = "Lương 60.000 đồng/giờ, làm 4 giờ. Tiền lương là bao nhiêu?"
DAY_QUOTE = "Tiền lương làm việc ca ngày = Tiền lương giờ x 100% x Số giờ làm việc ca ngày"
LONG_QUOTE = "| Tiền lương làm việc ca ngày kéo dài | = | Tiền lương giờ x 120%"
DAY_CASE = CalcCase(
    passage_id="7:20:1", quotes=[DAY_QUOTE], when="keo_dai == 0", formula="luong_gio*100%*so_gio"
)
LONG_CASE = CalcCase(
    passage_id="7:21:1", quotes=[LONG_QUOTE], when="keo_dai == 1", formula="luong_gio*120%*so_gio"
)


def shift_table(*cases: CalcCase) -> CalcTable:
    return CalcTable(
        needs_calculation=True,
        facts=[
            CalcFact(name="luong_gio", value=60_000, quote="60.000 đồng/giờ"),
            CalcFact(name="so_gio", value=4, quote="4 giờ"),
            CalcFact(name="keo_dai", value=0, quote=""),
        ],
        cases=list(cases),
    )


def test_bang_mot_truong_hop_ma_ngu_canh_con_cong_thuc_khac_cung_van_ban() -> None:
    passages = [P_FORMULA_DAY, P_FORMULA_LONG]
    one = shift_table(DAY_CASE.model_copy(update={"when": ""}))
    assert (
        "ngữ cảnh còn công thức 'Tiền lương làm việc ca ngày kéo dài = …' ở đoạn 7:21:1"
        in problems(one, Q_SHIFT, passages)
    )
    # Vế trái của đoạn kia nằm trong quote như một chuỗi con vẫn chưa phải đã chép (so khớp đúng)
    long_only = shift_table(LONG_CASE.model_copy(update={"when": ""}))
    assert "ngữ cảnh còn công thức 'Tiền lương làm việc ca ngày = …' ở đoạn 7:20:1" in problems(
        long_only, Q_SHIFT, passages
    )
    found, solution = check_table(shift_table(DAY_CASE, LONG_CASE), Q_SHIFT, passages)
    assert found == [] and solution is not None and solution.calculation.result_text == "240000"


def test_cong_thuc_o_van_ban_khac_khong_bi_doi() -> None:
    other_doc = P_FORMULA_LONG.model_copy(update={"doc_id": "8", "passage_id": "8:21:1"})
    found, solution = check_table(
        shift_table(DAY_CASE.model_copy(update={"when": ""})), Q_SHIFT, [P_FORMULA_DAY, other_doc]
    )
    assert found == [] and solution is not None


def test_khong_tinh_tu_doan_co_canh_bao_hieu_luc() -> None:
    hinted = P29_K3.model_copy(update={"validity_hint": "hướng dẫn văn bản nay đã hết hiệu lực"})
    assert "trường hợp 3 lấy từ 139264:29:3 có ghi chú cần kiểm hiệu lực" in problems(
        table(), QUESTION, [hinted]
    )
    # Mâu thuẫn nguồn (`validity_conflict`) có cả ở văn bản đang hiệu lực: không xét
    conflict = P29_K3.model_copy(update={"validity_conflict": True})
    found, solution = check_table(table(), QUESTION, [conflict])
    assert found == [] and solution is not None


# --- run_calc_table: gọi LLM, làm lại kèm lỗi, ba trạng thái; prompt và ví dụ ---

import re  # noqa: E402
from pathlib import Path  # noqa: E402

from langchain_core.messages import AIMessage  # noqa: E402
from tests.agent.fakes import ScriptedChat, make_retriever  # noqa: E402

from lawrag.agent.calc_table import run_calc_table  # noqa: E402
from lawrag.agent.deps import AgentDeps  # noqa: E402
from lawrag.agent.llm import load_prompt  # noqa: E402

TESTSET = Path(__file__).resolve().parents[2] / "data" / "testset"


def table_reply(t: CalcTable) -> AIMessage:
    return AIMessage(content=t.model_dump_json())


def run_table(replies, **overrides):
    llm = ScriptedChat(replies=replies)
    deps = AgentDeps(
        settings=settings(calc_table_enabled=True, **overrides),
        retriever=make_retriever([]),
        llm=llm,
    )
    return run_calc_table(QUESTION, [P29_K3], "NGỮ CẢNH GIẢ", deps), llm


def test_vi_du_trong_prompt_qua_duoc_moi_phep_kiem() -> None:
    system, _ = load_prompt("calc_table")
    example = re.search(r"```json\n(.*?)\n```", system, re.DOTALL)
    question = re.search(r"CÂU HỎI VÍ DỤ: (.*)", system)
    assert example and question
    found, solution = check_table(
        CalcTable.model_validate_json(example.group(1)), question.group(1), [P29]
    )
    assert found == [] and solution is not None
    assert solution.calculation.result_text == "10540000"


def test_vi_du_khong_trung_chu_de_va_so_lieu_testset() -> None:
    """Ví dụ few-shot không được trùng chủ đề hay số liệu của bộ kiểm thử (số hay gặp như
    "10 triệu đồng", "40 ngày" đã có ở nhóm 2, 5)."""
    import json

    from lawrag.numbers import numbers_in

    system, _ = load_prompt("calc_table")
    example = re.search(r"```json\n(.*?)\n```", system, re.DOTALL)
    assert example
    values = {f.value for f in CalcTable.model_validate_json(example.group(1)).facts}
    for name in ("questions.jsonl", "questions_hitl.jsonl"):
        text = (TESTSET / name).read_text(encoding="utf-8")
        assert "công việc khác" not in text
        used = {
            n
            for line in text.splitlines()
            for v in json.loads(line).values()
            if isinstance(v, str)
            for n in numbers_in(v)
        }
        assert values.isdisjoint(used), sorted(values & used)


def test_run_dat_ngay_luot_dau() -> None:
    result, llm = run_table([table_reply(table())])
    assert result.status == "verified" and result.attempts == 1 and result.chosen == 2
    assert result.calculation is not None and result.calculation.result_text == "8500000"
    assert result.unit == "đồng/tháng"
    assert len(llm.seen) == 1 and "NGỮ CẢNH GIẢ" in llm.seen[0][-1].content


def test_run_lam_lai_kem_loi_thi_dat() -> None:
    bad = with_case(2, formula="max(luong_moi, luong_toi_thieu)")
    result, llm = run_table([table_reply(bad), table_reply(table())])
    assert result.status == "verified" and result.attempts == 2
    retry = llm.seen[1][-1].content
    assert "BẢNG LƯỢT TRƯỚC" in retry and "LỖI CẦN SỬA" in retry
    assert "mà công thức không có số 85" in retry


def test_run_lam_lai_van_loi_thi_withheld() -> None:
    bad = with_case(2, formula="max(luong_moi, luong_toi_thieu)")
    result, _ = run_table([table_reply(bad), table_reply(bad)])
    assert result.status == "withheld" and result.attempts == 2 and result.calculation is None
    assert any("85" in p for p in result.problems)


def test_run_khong_lam_lai_khi_retries_0() -> None:
    bad = with_case(2, formula="max(luong_moi, luong_toi_thieu)")
    result, llm = run_table([table_reply(bad)], calc_table_retries=0)
    assert result.status == "withheld" and len(llm.seen) == 1


def test_run_mo_hinh_bao_khong_can_tinh() -> None:
    result, _ = run_table([table_reply(CalcTable(needs_calculation=False))])
    assert result.status == "skipped" and result.attempts == 1


def test_run_lam_lai_bao_khong_can_tinh_thi_van_withheld() -> None:
    """Bảng lượt đầu không đạt, lượt làm lại báo "không cần tính": không được quay về phép tính chưa
    kiểm của agent_retrieve."""
    bad = with_case(2, formula="max(luong_moi, luong_toi_thieu)")
    result, _ = run_table([table_reply(bad), table_reply(CalcTable(needs_calculation=False))])
    assert result.status == "withheld" and result.attempts == 2
    assert any("85" in p for p in result.problems) and result.table == bad


def test_run_json_hong_thi_bo_qua() -> None:
    result, _ = run_table([AIMessage(content="không phải JSON")] * 6)
    assert result.status == "skipped"
    assert result.problems[0].startswith("structured output hỏng")


# --- Xếp đoạn cho bước bảng: đoạn công thức không bị ngân sách nhỏ cắt mất ---

from lawrag.agent.calc_table import calc_passages  # noqa: E402


def test_doan_cong_thuc_duoc_xep_truoc_cho_buoc_bang() -> None:
    plain = Passage.from_chunk(make_chunk("1", "5", "Người sử dụng lao động phải thông báo."))
    rate = Passage.from_chunk(
        make_chunk("139264", "98", "Ngày thường ít nhất bằng 150%", clause="1")
    )
    cited = Passage.from_chunk(
        make_chunk("152668", "55", "Đơn giá tiền lương giờ làm căn cứ trả lương.", clause="1")
    )
    agent_calc = Calculation(
        expression="a", variables={}, passage_id="152668:55", doc_id="152668", result_text="1"
    )
    ordered = calc_passages([plain, rate, cited], [agent_calc])
    assert [p.passage_id for p in ordered] == ["152668:55:1", "139264:98:1", "1:5"]
