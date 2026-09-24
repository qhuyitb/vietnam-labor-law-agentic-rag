"""Test định nghĩa lĩnh vực dùng chung cho discover và scope."""

from lawrag.domain import is_labor_title, is_law_title, is_local_text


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


def test_labor_topics_without_the_word_lao_dong():
    assert is_labor_title("Nghị định số 135/2020/NĐ-CP Quy định về tuổi nghỉ hưu")
    assert is_labor_title("Quyết định về thực hiện chế độ tuần làm việc 40 giờ")
    assert is_labor_title("Danh mục nghề, công việc nặng nhọc, độc hại, nguy hiểm")


def test_law_title():
    assert is_law_title("Bộ luật Lao động")
    assert is_law_title("Luật sửa đổi, bổ sung một số điều của Luật Việc làm")
    assert is_law_title(None, "41/2024/QH15")
    assert not is_law_title("Nghị định hướng dẫn Luật Việc làm")
    assert not is_law_title(None)


def test_incidental_phrases_are_not_labor_titles():
    assert not is_labor_title(
        "Nghị định số 36/2013/NĐ-CP Về vị trí việc làm và cơ cấu ngạch công chức"
    )
    assert not is_labor_title(
        "Thông tư số 13/LĐTBXH-TT Hướng dẫn thực hiện nghĩa vụ lao động công ích"
    )
    assert not is_labor_title("Quyết định về việc tặng Huân chương Lao động hạng Ba")
    assert not is_labor_title(
        "Thông tư của Bộ Lao động, Thương binh và Xã hội về việc bãi bỏ điểm 4"
    )
    assert not is_labor_title("Quyết định của Bộ Lao động Thương binh và Xã hội thành lập Trường")
    # cụm tình cờ chỉ bị bỏ đi, từ khóa khác trong tiêu đề vẫn khớp
    assert is_labor_title("Vị trí việc làm và tiền lương trong doanh nghiệp")


def test_decomposed_unicode_titles_still_match():
    import unicodedata

    title = unicodedata.normalize("NFD", "Thông tư quy trình giải quyết chế độ bảo hiểm xã hội")
    assert is_labor_title(title)
    assert is_local_text(unicodedata.normalize("NFD", "Quyết định của Uỷ ban nhân dân tỉnh"))
