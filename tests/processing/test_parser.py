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
