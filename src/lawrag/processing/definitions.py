"""Trích bảng thuật ngữ từ điều "Giải thích từ ngữ" của từng văn bản.

Đây là nguồn dữ liệu của tool `lookup_definition`. Nhóm câu hỏi "X là gì" rất phổ biến và có
nguồn xác định trong luật, không nên để tìm kiếm ngữ nghĩa đoán.

Thể thức quen thuộc của điều giải thích từ ngữ:

    1. Người lao động là người làm việc cho người sử dụng lao động theo thỏa thuận...
    2. "Cưỡng bức lao động" là việc dùng vũ lực, đe dọa dùng vũ lực...

Nên quy tắc tách là: bỏ số thứ tự khoản ở đầu, lấy phần trước chữ " là " đầu tiên làm thuật ngữ,
phần còn lại làm định nghĩa. Thuật ngữ trong ngoặc kép hoặc ngoặc đơn thì bỏ dấu ngoặc.

Hai trường hợp cố ý bỏ qua thay vì đoán: khoản không có chữ " là " (thường là câu dẫn), và thuật
ngữ dài quá 120 ký tự (gần như chắc chắn là tách sai).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from lawrag.processing.parser import ParsedArticle, ParsedDocument

JsonDict = dict[str, Any]

DEFINITION_ARTICLE_MARKERS = ("giai thich tu ngu", "giai thich thuat ngu")
MAX_TERM_CHARS = 120

_LEAD_NUMBER_RE = re.compile(r"^\s*\d+[a-zA-Z]?\s*[.)]\s*")
_QUOTES = "\"'“”‘’«»"


@dataclass(frozen=True)
class Definition:
    term: str
    term_normalized: str
    definition: str
    doc_id: str
    article_number: str | None
    clause_number: str | None

    def as_row(self) -> JsonDict:
        return {
            "term": self.term,
            "term_normalized": self.term_normalized,
            "definition": self.definition,
            "doc_id": self.doc_id,
            "article_number": self.article_number,
            "clause_number": self.clause_number,
        }


def strip_accents(text: str) -> str:
    """Bỏ dấu tiếng Việt để so khớp tiêu đề và để chuẩn hóa khóa tra cứu."""
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def normalize_term(term: str) -> str:
    return " ".join(strip_accents(term).lower().split())


def is_definition_article(article: ParsedArticle) -> bool:
    title = normalize_term(article.title or "")
    return any(marker in title for marker in DEFINITION_ARTICLE_MARKERS)


def split_definition(text: str) -> tuple[str, str] | None:
    """Tách một khoản thành (thuật ngữ, định nghĩa). Trả None nếu không đúng thể thức."""
    body = _LEAD_NUMBER_RE.sub("", (text or "").strip())
    parts = re.split(r"\s+là\s+", body, maxsplit=1)
    if len(parts) != 2:
        return None
    term = parts[0].strip().strip(_QUOTES).strip()
    definition = parts[1].strip()
    if not term or not definition or len(term) > MAX_TERM_CHARS:
        return None
    return term, definition


def extract_definitions(parsed: ParsedDocument) -> list[Definition]:
    """Lấy mọi thuật ngữ trong các điều giải thích từ ngữ của một văn bản."""
    out: list[Definition] = []
    seen: set[str] = set()
    for article in parsed.articles:
        if not is_definition_article(article):
            continue
        for clause in article.clauses:
            split = split_definition(clause.text)
            if not split:
                continue
            term, definition = split
            key = normalize_term(term)
            if key in seen:
                continue
            seen.add(key)
            out.append(
                Definition(
                    term=term,
                    term_normalized=key,
                    definition=definition,
                    doc_id=parsed.doc_id,
                    article_number=article.number,
                    clause_number=clause.number,
                )
            )
    return out
