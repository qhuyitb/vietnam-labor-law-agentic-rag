"""Test tách câu trả lời tiếng Việt thành đơn vị chấm cho judge."""

from lawrag.eval.sentences import split_sentences


def test_two_plain_sentences():
    text = "Người lao động được nghỉ hằng năm. Thời gian nghỉ là 12 ngày làm việc."
    assert split_sentences(text) == [
        "Người lao động được nghỉ hằng năm.",
        "Thời gian nghỉ là 12 ngày làm việc.",
    ]


def test_money_and_decimal_not_split():
    text = "Mức 4.960.000 đồng/tháng. Áp dụng từ 01/7/2024."
    assert split_sentences(text) == ["Mức 4.960.000 đồng/tháng.", "Áp dụng từ 01/7/2024."]
    assert split_sentences("Hệ số 0,5 được nhân với 1.500.000 đồng mỗi tháng") == [
        "Hệ số 0,5 được nhân với 1.500.000 đồng mỗi tháng"
    ]


def test_document_number_not_split():
    text = "Theo Nghị định 145/2020/NĐ-CP. Người lao động có quyền đơn phương chấm dứt hợp đồng."
    units = split_sentences(text)
    assert units == [
        "Theo Nghị định 145/2020/NĐ-CP.",
        "Người lao động có quyền đơn phương chấm dứt hợp đồng.",
    ]
    assert split_sentences("Nghị định 13/2023/NĐ-CP quy định về bảo vệ dữ liệu cá nhân") == [
        "Nghị định 13/2023/NĐ-CP quy định về bảo vệ dữ liệu cá nhân"
    ]


def test_article_reference_not_split():
    # Số hoặc chữ thường theo sau tham chiếu: vẫn một đơn vị
    assert split_sentences("Căn cứ khoản 1 Điều 98. 2 Bộ luật Lao động quy định rõ.") == [
        "Căn cứ khoản 1 Điều 98. 2 Bộ luật Lao động quy định rõ."
    ]
    assert split_sentences("Quy định tại điểm a khoản 1 Điều 35. của Bộ luật Lao động.") == [
        "Quy định tại điểm a khoản 1 Điều 35. của Bộ luật Lao động."
    ]
    # Chữ hoa theo sau: kết thúc câu
    assert split_sentences("Căn cứ khoản 1 Điều 98. Người lao động được trả lương.") == [
        "Căn cứ khoản 1 Điều 98.",
        "Người lao động được trả lương.",
    ]


def test_bullets_are_units():
    assert split_sentences("Gồm:\n- a\n- b") == ["Gồm:", "- a", "- b"]
    text = "Các trường hợp:\n1. Hết hạn hợp đồng\na) Do người lao động đề nghị\nđ) Trường hợp khác\n• Thêm một ý"
    assert split_sentences(text) == [
        "Các trường hợp:",
        "1. Hết hạn hợp đồng",
        "a) Do người lao động đề nghị",
        "đ) Trường hợp khác",
        "• Thêm một ý",
    ]


def test_short_fragment_merges_into_previous():
    assert split_sentences("Người lao động được nghỉ phép. Có. Thời gian là 12 ngày.") == [
        "Người lao động được nghỉ phép. Có.",
        "Thời gian là 12 ngày.",
    ]
    # Đơn vị đầu quá ngắn, chưa có đơn vị trước: giữ nguyên
    assert split_sentences("Có.") == ["Có."]


def test_semicolon_list_stays_one_unit():
    text = "Người thân gồm: vợ hoặc chồng; con đẻ, con nuôi chết; cha mẹ. Được nghỉ 3 ngày.\nKhông bị trừ lương"
    assert split_sentences(text) == [
        "Người thân gồm: vợ hoặc chồng; con đẻ, con nuôi chết; cha mẹ.",
        "Được nghỉ 3 ngày.",
        "Không bị trừ lương",
    ]


def test_lowercase_continuation_merges_into_previous():
    assert split_sentences("Có vi phạm.\nvi phạm thì tùy mức độ xử lý kỷ luật.") == [
        "Có vi phạm. vi phạm thì tùy mức độ xử lý kỷ luật."
    ]
    assert split_sentences("Gồm các khoản sau:\nlương cơ bản\nphụ cấp lương\n- thưởng") == [
        "Gồm các khoản sau: lương cơ bản phụ cấp lương",
        "- thưởng",
    ]


def test_empty_text_gives_no_units():
    assert split_sentences("") == []
    assert split_sentences("  \n \n") == []
