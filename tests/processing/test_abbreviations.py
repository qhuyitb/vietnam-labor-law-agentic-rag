"""Test khai triển từ viết tắt lao động khi chuẩn hóa truy vấn."""

from __future__ import annotations

from lawrag.processing.abbreviations import ABBREVIATIONS, expand_query, find_abbreviations


def test_common_labor_abbreviations_are_covered():
    for token in ("BHXH", "NLĐ", "NSDLĐ", "HĐLĐ", "ATVSLĐ", "TCTV", "BLLĐ"):
        assert token in ABBREVIATIONS


def test_expand_query_appends_full_forms_and_keeps_the_original():
    out = expand_query("đóng BHXH bao lâu thì được hưởng lương hưu")
    assert out.startswith("đóng BHXH bao lâu")
    assert "bảo hiểm xã hội" in out


def test_multiple_abbreviations_expand_in_order_without_repeats():
    out = expand_query("NLĐ ký HĐLĐ với NSDLĐ, NLĐ có phải đóng BHXH không")
    assert out.endswith(
        "(người lao động, hợp đồng lao động, người sử dụng lao động, bảo hiểm xã hội)"
    )


def test_query_without_abbreviations_is_untouched():
    q = "người lao động được nghỉ bao nhiêu ngày một năm"
    assert expand_query(q) == q


def test_abbreviations_inside_longer_words_are_not_matched():
    assert find_abbreviations("ABHXHZ") == []
    assert find_abbreviations("theo BHXH.") == ["BHXH"]
    assert find_abbreviations("(NLĐ)") == ["NLĐ"]


def test_dong_nghia_doi_thuong_noi_them_thuat_ngu_luat():
    from lawrag.processing.abbreviations import SYNONYMS, find_synonyms

    out = expand_query("Bị đuổi việc có được đền bù không?")
    assert out.startswith("Bị đuổi việc")
    assert (
        "sa thải" in out and "đơn phương chấm dứt hợp đồng lao động" in out and "bồi thường" in out
    )
    # Thuật ngữ đã có trong câu thì không nối lại; cụm dài thắng cụm ngắn
    assert find_synonyms("tăng ca có được tính làm thêm giờ không") == []
    assert find_synonyms("tiền đền bù khi nghỉ")[0] == "bồi thường"
    assert "tiền đền bù" in SYNONYMS and len(SYNONYMS) >= 30


def test_viet_tat_va_dong_nghia_gop_mot_ngoac():
    out = expand_query("đóng BHXH rồi bị đuổi việc")
    assert out.count("(") == 1 and "bảo hiểm xã hội" in out and "sa thải" in out
