"""Test bước làm sạch HTML: chuẩn hóa NFC, bỏ bảng, giữ nguyên id và class."""

from __future__ import annotations

import unicodedata

from lawrag.processing.cleaner import (
    block_text,
    clean_html,
    dedupe_adjacent,
    normalize_text,
)


def test_normalize_text_puts_vietnamese_into_nfc():
    decomposed = unicodedata.normalize("NFD", "người lao động")
    assert decomposed != "người lao động"
    assert normalize_text(decomposed) == "người lao động"


def test_normalize_text_collapses_nbsp_and_spaces():
    assert normalize_text("Bộ  luật   Lao​ động ") == "Bộ luật Lao động"


def test_normalize_text_bo_ky_tu_dieu_khien():
    """Chunk 37876:5 có `\\x04`, `\\x1f` trong đoạn rác của nguồn; Qdrant bỏ chúng khỏi payload."""
    assert normalize_text("pt;\x04A-a\x1fv\x7f lao\x10 động") == "pt;A-av lao động"


def test_clean_html_drops_the_header_table_but_keeps_prov_attributes():
    html = (
        "<table><tr><td>QUỐC HỘI</td><td>CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM</td></tr></table>"
        '<p id="a-1" class="MsoNormal prov-article">Điều 1. Phạm vi</p>'
        "<p>   </p>"
    )
    soup = clean_html(html)
    assert soup.find("table") is None
    tag = soup.find("p")
    assert tag["id"] == "a-1" and "prov-article" in tag["class"]
    assert len(soup.find_all("p")) == 1  # đoạn rỗng đã bị bỏ


def test_clean_html_can_keep_tables_when_asked():
    assert clean_html("<table><tr><td>x</td></tr></table>", tables="keep").find("table")


def test_block_text_turns_br_into_space():
    soup = clean_html("<p>Điều 1.<br>Phạm vi</p>")
    assert block_text(soup.find("p")) == "Điều 1. Phạm vi"


def test_dedupe_adjacent_only_removes_immediate_repeats():
    assert dedupe_adjacent(["a", "a", "b", "a"]) == ["a", "b", "a"]


def test_data_table_becomes_one_row_per_paragraph_at_its_place():
    # NĐ 293/2025/NĐ-CP Điều 3: mức lương tối thiểu vùng nằm trọn trong bảng
    html = (
        '<p class="prov-clause">1. Mức lương tối thiểu theo vùng như sau:</p>'
        "<table><tr><td><p>Vùng</p></td><td><p>Mức lương tối thiểu tháng</p></td></tr>"
        "<tr><td>Vùng I</td><td>5.310.000</td></tr><tr><td></td><td></td></tr></table>"
        '<p class="prov-clause">2. Danh mục địa bàn.</p>'
    )
    texts = [p.get_text() for p in clean_html(html).find_all("p")]
    assert texts == [
        "1. Mức lương tối thiểu theo vùng như sau:",
        "| Vùng | Mức lương tối thiểu tháng |",
        "| Vùng I | 5.310.000 |",
        "2. Danh mục địa bàn.",
    ]


def test_signature_table_is_dropped():
    html = "<p>Điều 3. Thi hành.</p><table><tr><td>Nơi nhận: - Như Điều 3;</td><td>BỘ TRƯỞNG</td></tr></table>"
    assert [p.get_text() for p in clean_html(html).find_all("p")] == ["Điều 3. Thi hành."]


def test_fill_in_dots_collapse_to_one_ellipsis():
    assert normalize_text("Nhận xét: ... ... ... ... ......  …… kết luận") == "Nhận xét: … kết luận"
    assert normalize_text("v.v... và các khoản khác") == "v.v... và các khoản khác"


def test_multi_column_table_with_multi_paragraph_cells_stays_one_row_per_line():
    # QĐ 955/1998/QĐ-BLĐTBXH: ô "Tên trang bị" có nhiều dòng nhưng vẫn là một hàng của bảng số liệu
    html = (
        "<p>Điều 3. Danh mục trang bị.</p><table><tr><td>1</td><td><p>Quan trắc viên</p></td>"
        "<td><p>- Quần áo vải;</p><p>- Ủng cao su;</p><p>- Xà phòng.</p></td></tr></table>"
    )
    texts = [p.get_text() for p in clean_html(html).find_all("p")]
    assert texts == [
        "Điều 3. Danh mục trang bị.",
        "| 1 | Quan trắc viên | - Quần áo vải; - Ủng cao su; - Xà phòng. |",
    ]


def test_signature_table_without_noi_nhan_is_dropped():
    # QĐ 955/1998/QĐ-BLĐTBXH: khối ký tên chỉ có chức danh và "(Đã ký)"
    html = "<p>Điều 3. Hiệu lực.</p><table><tr><td></td><td>KT. BỘ TRƯỞNG THỨ TRƯỞNG (Đã ký) Lê Duy Đồng</td></tr></table>"
    assert [p.get_text() for p in clean_html(html).find_all("p")] == ["Điều 3. Hiệu lực."]


def _p(html: str) -> str:
    return block_text(clean_html(html).find("p"))


def test_the_inline_tags_split_one_word_are_joined_like_the_browser_shows():
    """NĐ 88/2015/NĐ-CP: nguồn tách một chữ ra nhiều <strong>, bản cũ thành "Đ i ều 24a"."""
    html = (
        "<p><strong>“Đ</strong><strong>i</strong><strong>ều 24a. Vi phạm quy định về phân biệt "
        "đố</strong><strong>i </strong><strong>xử vì </strong><strong>lý </strong>"
        "<strong>do thành lập công đoàn</strong></p>"
    )
    assert (
        _p(html) == "“Điều 24a. Vi phạm quy định về phân biệt đối xử vì lý do thành lập công đoàn"
    )


def test_split_numbers_and_spans_are_joined():
    html = "<p>Nghị định số 66/20<span>1</span>3/NĐ-CP, bảo h<span>iể</span>m y t<b>ế</b></p>"
    assert _p(html) == "Nghị định số 66/2013/NĐ-CP, bảo hiểm y tế"


def test_spaces_present_in_the_source_are_kept():
    html = "<p><b>Điều 5.</b> <i>Phạm vi</i>\n<span>điều chỉnh</span></p>"
    assert _p(html) == "Điều 5. Phạm vi điều chỉnh"


def test_punctuation_then_letter_across_tags_keeps_a_space():
    """'Điều 9.' và 'Tổ chức' ở hai thẻ liền nhau: giữ dấu cách như bản cũ, không thành '9.Tổ'."""
    assert _p("<p><b>Điều 9.</b><b>Tổ chức</b></p>") == "Điều 9. Tổ chức"
    assert _p("<p><span>a)</span><span>Các ngân hàng</span></p>") == "a) Các ngân hàng"
    # Trong cùng một node chữ thì giữ đúng như nguồn
    assert _p("<p>Điều 9.Tổ chức</p>") == "Điều 9.Tổ chức"
    # Số thập phân, số có dấu chấm ngăn nghìn tách thẻ vẫn nối liền
    assert _p("<p><span>1.</span><span>500.000 đồng</span></p>") == "1.500.000 đồng"


def test_block_and_cell_boundaries_still_separate_text():
    soup = clean_html(
        "<table><tr><td><p>Mức lương</p><p>vùng I</p></td><td>4.960.000</td>"
        "<td>đồng</td></tr></table>"
    )
    assert block_text(soup.find("p")) == "| Mức lương vùng I | 4.960.000 | đồng |"
    assert _p("<p>dòng một<br/>dòng hai</p>") == "dòng một dòng hai"
