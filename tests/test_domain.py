"""Test định nghĩa lĩnh vực dùng chung cho discover và scope."""

from lawrag.domain import is_labor_title, is_local_text


def test_labor_titles():
    assert is_labor_title("Nghị định quy định mức lương tối thiểu đối với người lao động")
    assert is_labor_title("Thông tư về chứng chỉ kỹ năng nghề quốc gia")
    assert not is_labor_title("Luật Hàng hải Việt Nam")
    assert not is_labor_title(None)


def test_ministry_name_alone_is_not_a_labor_title():
    title = (
        "Thông tư của Bộ Lao động - Thương binh và Xã hội hướng dẫn chế độ đối với người có công"
    )
    assert not is_labor_title(title)
    assert is_labor_title("Thông tư của Bộ Lao động - Thương binh và Xã hội về tai nạn lao động")


def test_local_text():
    assert is_local_text("HĐND Tỉnh Hà Tĩnh")
    assert is_local_text("", "05/2024/NQ-HĐND")
    assert is_local_text("Nghị quyết số 09/2022/NQ-HĐND về lệ phí giấy phép lao động")
    assert is_local_text(
        "Quyết định số 308/QĐ-UB Về việc thành lập Hội đồng trọng tài lao động tỉnh"
    )
    assert is_local_text("Chỉ thị số 05/1998/CT-UB Về ký thỏa ước lao động tập thể")
    assert not is_local_text("Uỷ ban Thường vụ Quốc hội", "Viện kiểm sát nhân dân tối cao")
    assert not is_local_text("Nghị quyết số 89/2025/UBTVQH15 về mức chi bảo hiểm xã hội")
