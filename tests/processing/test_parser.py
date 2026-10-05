"""Test parser trên hai kiểu HTML: văn bản mới có class prov-*, và văn bản cũ."""

from __future__ import annotations

from pathlib import Path

import pytest

from lawrag.processing.parser import (
    ParsedArticle,
    ParsedDocument,
    check_article_numbers,
    parse_document,
)

FIXTURES = Path(__file__).parent / "fixtures"


def doc_from(fixture: str, doc_id: str = "139264") -> dict:
    html = (FIXTURES / fixture).read_text(encoding="utf-8")
    return {"id": doc_id, "documentContent": {"content": html}}


@pytest.fixture
def modern() -> ParsedDocument:
    return parse_document(doc_from("modern_law.html"))


def test_modern_html_uses_the_class_path_not_the_fallback(modern):
    assert modern.used_fallback is False
    assert [a.number for a in modern.articles] == ["1", "2", "3"]
    assert all(a.from_fallback_parser is False for a in modern.articles)


def test_article_heading_is_split_into_number_and_title(modern):
    first = modern.articles[0]
    assert first.number == "1" and first.title == "Phạm vi điều chỉnh"
    assert first.prov_id == "a-1"


def test_clauses_and_points_attach_to_their_article(modern):
    first = modern.articles[0]
    assert [c.number for c in first.clauses] == ["1", "2"]
    # Điểm a) đi vào Khoản 2, không tạo Khoản mới
    assert "a) trường hợp thứ nhất" in first.clauses[1].text
    assert "Bộ luật Lao động quy định" in first.text  # &nbsp; đã thành dấu cách thường


def test_chapter_and_section_titles_carry_over_to_articles(modern):
    assert modern.articles[0].chapter_title == "Chương I NHỮNG QUY ĐỊNH CHUNG"
    assert modern.articles[0].section_title is None
    assert modern.articles[2].section_title == "Mục 1 GIAO KẾT HỢP ĐỒNG"
    assert modern.articles[2].context_string_parts[-1] == "Điều 3. Giải thích từ ngữ"


def test_legacy_html_falls_back_to_regex_and_is_flagged():
    parsed = parse_document(doc_from("legacy_doc.html", "9999"))
    assert parsed.used_fallback is True
    assert [a.number for a in parsed.articles] == ["1", "3"]
    assert all(a.from_fallback_parser for a in parsed.articles)
    first = parsed.articles[0]
    assert [c.number for c in first.clauses] == ["1", "2"]
    # Đoạn trùng lặp liền kề bị bỏ, đoạn tiếp nối được gộp vào khoản trước
    assert first.text.count("Thông tư này hướng dẫn thi hành.") == 1
    assert "Phần tiếp theo của khoản hai." in first.clauses[1].text


def test_number_check_reports_gaps_and_missing_numbers():
    parsed = parse_document(doc_from("legacy_doc.html", "9999"))
    assert any("nhảy cóc" in w for w in parsed.warnings)  # Điều 1 -> Điều 3

    empty = ParsedDocument(doc_id="x")
    assert check_article_numbers(empty) == ["không tách được Điều nào"]

    unnumbered = ParsedDocument(
        doc_id="x", articles=[ParsedArticle(number=None, title="", text="Điều", order_index=0)]
    )
    assert any("không có số" in w for w in check_article_numbers(unnumbered))


def test_document_without_content_yields_no_articles():
    parsed = parse_document({"id": "1", "documentContent": None})
    assert parsed.articles == [] and parsed.warnings == ["không tách được Điều nào"]


# ---------------------------------------------------------------------------
# Phần đuôi: chữ ký, phụ lục, văn bản kèm theo (deviation #15)
# ---------------------------------------------------------------------------


def html_doc(body: str, doc_id: str = "1") -> dict:
    return {"id": doc_id, "documentContent": {"content": f"<html><body>{body}</body></html>"}}


TAIL_MODERN = """
<p class="prov-article" id="a-1">Điều 1. Phạm vi điều chỉnh</p>
<p class="prov-content">Nghị định này quy định chi tiết.</p>
<p class="prov-article" id="a-2">Điều 2. Trách nhiệm thi hành</p>
<p class="prov-content">Các Bộ trưởng chịu trách nhiệm thi hành Nghị định này.</p>
<p>Nơi nhận:</p>
<p>- Ban Bí thư Trung ương Đảng;</p>
<p>TM. CHÍNH PHỦ</p>
<p>Phụ lục I</p>
<p>DANH MỤC CÔNG VIỆC ĐƯỢC CHO THUÊ LẠI (Kèm theo Nghị định số 145/2020/NĐ-CP)</p>
<p>1. Phiên dịch</p>
<p>PHỤ LỤC II</p>
<p>Mẫu số 01</p>
<p>QUYẾT ĐỊNH</p>
<p>Điều 1. Nội dung quyết định mẫu</p>
"""


def test_signature_block_and_appendices_leave_the_last_article():
    parsed = parse_document(html_doc(TAIL_MODERN))
    last = parsed.articles[-1]
    assert last.number == "2"
    assert "Nơi nhận" not in last.text and "TM. CHÍNH PHỦ" not in last.text
    assert "Phụ lục" not in last.text

    assert [a.label for a in parsed.appendices] == ["Phụ lục I", "Phụ lục II"]
    first = parsed.appendices[0]
    assert first.title == "DANH MỤC CÔNG VIỆC ĐƯỢC CHO THUÊ LẠI"
    assert "1. Phiên dịch" in first.text
    # "Điều 1." của quyết định mẫu nằm trong phụ lục, không thành Điều thật
    assert [a.number for a in parsed.articles] == ["1", "2"]
    assert "Điều 1. Nội dung quyết định mẫu" in parsed.appendices[1].text


def test_classed_block_after_the_tail_returns_to_the_body():
    body = TAIL_MODERN + '<p class="prov-article" id="a-3">Điều 3. Hiệu lực</p>'
    parsed = parse_document(html_doc(body))
    assert [a.number for a in parsed.articles] == ["1", "2", "3"]
    assert "Điều 3" not in parsed.appendices[-1].text


def test_ordinary_sentence_about_an_appendix_is_not_a_heading():
    body = """
<p class="prov-article">Điều 1. Mẫu giấy tờ</p>
<p>Phụ lục này áp dụng cho mọi doanh nghiệp.</p>
"""
    parsed = parse_document(html_doc(body))
    assert parsed.appendices == []
    assert "Phụ lục này áp dụng" in parsed.articles[0].text


def test_attached_regulation_is_split_off_from_the_last_article():
    body = """
<p class="prov-article">Điều 3. Chánh Văn phòng chịu trách nhiệm thi hành.</p>
<p>QUY CHẾ</p>
<p>Quản lý, hoạt động của hòa giải viên lao động</p>
<p>(Kèm theo Quyết định số 10/2024/QĐ-UBND)</p>
<p>Chương I</p>
<p>Điều 1. Phạm vi điều chỉnh</p>
<p>Điều 2. Đối tượng áp dụng</p>
"""
    parsed = parse_document(html_doc(body))
    assert [a.number for a in parsed.articles] == ["3"]
    (attached,) = parsed.appendices
    assert attached.label == "Văn bản kèm theo"
    assert attached.title == "QUY CHẾ Quản lý, hoạt động của hòa giải viên lao động"
    # Điều của văn bản kèm theo do chunker tách thành chunk riêng, parser không còn cảnh báo
    assert not any("văn bản kèm theo" in w for w in parsed.warnings)


def test_legacy_path_also_stops_at_the_tail():
    body = """
<div>Điều 1. Phạm vi</div>
<div>1. Khoản một.</div>
<div>Điều 2. Hiệu lực</div>
<div>Thông tư này có hiệu lực từ ngày ký.</div>
<div>Nơi nhận:</div>
<div>KT. BỘ TRƯỞNG</div>
<div>PHỤ LỤC</div>
<div>Điều 1. Điều khoản của mẫu</div>
"""
    parsed = parse_document(html_doc(body))
    assert parsed.used_fallback is True
    assert [a.number for a in parsed.articles] == ["1", "2"]
    assert "Nơi nhận" not in parsed.articles[-1].text
    assert [a.label for a in parsed.appendices] == ["Phụ lục"]
