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
    q = "người lao động nghỉ phép năm bao nhiêu ngày"
    assert expand_query(q) == q


def test_abbreviations_inside_longer_words_are_not_matched():
    assert find_abbreviations("ABHXHZ") == []
    assert find_abbreviations("theo BHXH.") == ["BHXH"]
    assert find_abbreviations("(NLĐ)") == ["NLĐ"]
