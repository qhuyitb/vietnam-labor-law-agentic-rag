"""Test trích bảng thuật ngữ từ điều "Giải thích từ ngữ"."""

from __future__ import annotations

from lawrag.processing.definitions import (
    extract_definitions,
    is_definition_article,
    normalize_term,
    split_definition,
)
from lawrag.processing.parser import ParsedArticle, ParsedClause, ParsedDocument


def article(title, clauses, number="3"):
    art = ParsedArticle(number=number, title=title, text="", order_index=0)
    for i, text in enumerate(clauses):
        art.clauses.append(ParsedClause(number=str(i + 1), text=text, order_index=i))
    return art


def test_definition_article_is_found_regardless_of_accents_and_case():
    assert is_definition_article(article("Giải thích từ ngữ", []))
    assert is_definition_article(article("GIẢI THÍCH TỪ NGỮ", []))
    assert not is_definition_article(article("Phạm vi điều chỉnh", []))


def test_split_definition_handles_numbering_and_quotes():
    assert split_definition("1. Người lao động là người làm việc cho NSDLĐ.") == (
        "Người lao động",
        "người làm việc cho NSDLĐ.",
    )
    assert split_definition('2. "Cưỡng bức lao động" là việc dùng vũ lực.') == (
        "Cưỡng bức lao động",
        "việc dùng vũ lực.",
    )


def test_split_definition_refuses_lines_that_are_not_definitions():
    assert split_definition("Trong Bộ luật này, các từ ngữ dưới đây được hiểu như sau:") is None
    assert split_definition("1. " + "x" * 200 + " là y") is None


def test_extract_definitions_only_reads_the_definition_article():
    parsed = ParsedDocument(
        doc_id="139264",
        articles=[
            article(
                "Phạm vi điều chỉnh", ["1. Bộ luật này là văn bản quy định tiêu chuẩn."], number="1"
            ),
            article(
                "Giải thích từ ngữ",
                [
                    "1. Người lao động là người làm việc cho người sử dụng lao động.",
                    "2. Người sử dụng lao động là doanh nghiệp, cơ quan, tổ chức.",
                    "3. Câu này không đúng thể thức",
                ],
            ),
        ],
    )
    definitions = extract_definitions(parsed)
    assert [d.term for d in definitions] == ["Người lao động", "Người sử dụng lao động"]
    assert definitions[0].term_normalized == "nguoi lao dong"
    assert definitions[0].article_number == "3" and definitions[0].clause_number == "1"
    assert definitions[0].doc_id == "139264"


def test_duplicate_terms_within_a_document_are_kept_once():
    parsed = ParsedDocument(
        doc_id="1",
        articles=[
            article(
                "Giải thích từ ngữ",
                ["1. Tiền lương là khoản tiền.", "2. Tiền lương là khoản khác."],
            )
        ],
    )
    assert len(extract_definitions(parsed)) == 1


def test_normalize_term_strips_accents_and_case():
    assert normalize_term("Người Sử Dụng Lao Động") == "nguoi su dung lao dong"
