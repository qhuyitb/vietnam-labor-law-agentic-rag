"""Tách cấu trúc Phần / Chương / Mục / Điều / Khoản / Điểm từ HTML toàn văn.

Hai đường đi, chọn tự động theo dữ liệu (xem docs/notes/vbpl-survey.md mục 3):

Đường chính — đọc class có sẵn. Văn bản mới trên gateway đã được gắn sẵn cấu trúc, mỗi đoạn là
một thẻ <p> có id UUID và class `prov-part`, `prov-chapter`, `prov-section`, `prov-article`,
`prov-clause`, `prov-item`. Đây là bộ xương do chính nguồn dựng, chính xác hơn mọi regex.

Đường dự phòng — regex "Điều N." trên văn bản cũ. Văn bản cũ là HTML thường, bọc bằng <div>,
không có id và class. Mọi Điều lấy bằng đường này đều được đánh dấu `from_fallback_parser=True`
để khâu kiểm tra biết mà soi kỹ, và số lượng văn bản đi đường dự phòng được đếm và báo ra.

Một nguyên tắc rút từ kinh nghiệm của dự án khác trên cùng nguồn: **không suy số Điều từ tiêu đề
node một cách mù quáng**. Có văn bản cũ mà tiêu đề chỉ ghi trống "Điều" không kèm số; khi đó
parser giữ nguyên thứ tự xuất hiện làm khóa và ghi nhận số bị thiếu, thay vì đoán.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from bs4 import Tag

from lawrag.processing.cleaner import block_text, clean_html, dedupe_adjacent

JsonDict = dict[str, Any]

# "Điều 35. Quyền đơn phương..." / "Điều 35a Quyền..." / "Điều 35:"
ARTICLE_RE = re.compile(r"^Điều\s+(\d+[a-zA-Z]?)\s*[.:\-–]?\s*(.*)$", re.DOTALL)
# "1. Nội dung khoản" / "1) Nội dung"
CLAUSE_RE = re.compile(r"^(\d+[a-zA-Z]?)\s*[.)]\s*(.*)$", re.DOTALL)
# Tiêu đề Phần/Chương/Mục phải có ký hiệu thứ tự đi kèm ("Chương I", "Mục 1", "Phần thứ nhất").
# Thiếu điều kiện này thì một câu bắt đầu bằng "Phần tiếp theo..." sẽ bị nhận nhầm là tiêu đề.
HEADING_RE = re.compile(r"^(Phần|Chương|Mục)\s+(thứ\s+\S+|[IVXLCDM]+|\d+)\b")


@dataclass
class ParsedClause:
    number: str | None
    text: str
    order_index: int
    prov_id: str | None = None


@dataclass
class ParsedArticle:
    number: str | None
    title: str
    text: str
    order_index: int
    prov_id: str | None = None
    part_title: str | None = None
    chapter_title: str | None = None
    section_title: str | None = None
    clauses: list[ParsedClause] = field(default_factory=list)
    from_fallback_parser: bool = False

    @property
    def context_string_parts(self) -> list[str]:
        """Các mảnh ngữ cảnh, chưa gắn tên văn bản (chunker sẽ gắn)."""
        parts = [p for p in (self.part_title, self.chapter_title, self.section_title) if p]
        head = f"Điều {self.number}" if self.number else "Điều"
        parts.append(f"{head}. {self.title}" if self.title else head)
        return parts


@dataclass
class ParsedDocument:
    doc_id: str
    articles: list[ParsedArticle] = field(default_factory=list)
    used_fallback: bool = False
    # Cảnh báo cho khâu kiểm tra: số Điều không liên tục, Điều không có số, văn bản không có Điều
    warnings: list[str] = field(default_factory=list)


def parse_document(doc: JsonDict) -> ParsedDocument:
    """Phân tích một payload /doc/{id} thành danh sách Điều và Khoản."""
    doc_id = str(doc.get("id") or "")
    content = doc.get("documentContent") or {}
    html = content.get("content") if isinstance(content, dict) else ""
    soup = clean_html(html or "")

    blocks = [t for t in soup.find_all(["p", "div", "li"]) if not t.find(["p", "div", "li"])]
    parsed = (
        _parse_by_class(doc_id, blocks)
        if any("prov-article" in (t.get("class") or []) for t in blocks)
        else _parse_by_regex(doc_id, blocks)
    )
    parsed.warnings.extend(check_article_numbers(parsed))
    return parsed


# ---------------------------------------------------------------------------
# Đường chính: đọc class prov-*
# ---------------------------------------------------------------------------


def _classes(tag: Tag) -> set[str]:
    return set(tag.get("class") or [])


def _parse_by_class(doc_id: str, blocks: list[Tag]) -> ParsedDocument:
    parsed = ParsedDocument(doc_id=doc_id)
    part = chapter = section = None
    # Tiêu đề Chương thường nằm ở đoạn tiếp theo ("Chương I" rồi mới "QUY ĐỊNH CHUNG")
    pending_heading: str | None = None
    article: ParsedArticle | None = None
    clause: ParsedClause | None = None

    for tag in blocks:
        cls = _classes(tag)
        text = block_text(tag)
        if not text:
            continue

        if "prov-part" in cls or "prov-chapter" in cls or "prov-section" in cls:
            level = (
                "part"
                if "prov-part" in cls
                else ("chapter" if "prov-chapter" in cls else "section")
            )
            if level == "part":
                part, chapter, section = text, None, None
            elif level == "chapter":
                chapter, section = text, None
            else:
                section = text
            pending_heading = level
            article = clause = None
            continue

        if "prov-article" in cls:
            number, title = _split_article_heading(text)
            article = ParsedArticle(
                number=number,
                title=title,
                text=text,
                order_index=len(parsed.articles),
                prov_id=tag.get("id"),
                part_title=part,
                chapter_title=chapter,
                section_title=section,
            )
            parsed.articles.append(article)
            clause = None
            pending_heading = None
            continue

        if "prov-clause" in cls and article is not None:
            number, body = _split_clause(text)
            clause = ParsedClause(
                number=number, text=text, order_index=len(article.clauses), prov_id=tag.get("id")
            )
            article.clauses.append(clause)
            article.text += "\n" + text
            pending_heading = None
            continue

        if "prov-item" in cls and article is not None:
            if clause is not None:
                clause.text += "\n" + text
            article.text += "\n" + text
            continue

        # Đoạn không gắn class: phần tên của tiêu đề vừa gặp, hoặc phần tiếp của Điều/Khoản
        if pending_heading:
            if pending_heading == "part":
                part = f"{part} {text}".strip()
            elif pending_heading == "chapter":
                chapter = f"{chapter} {text}".strip()
            else:
                section = f"{section} {text}".strip()
            pending_heading = None
            continue
        if article is not None:
            if clause is not None:
                clause.text += "\n" + text
            article.text += "\n" + text

    _finalize(parsed)
    return parsed


def _split_article_heading(text: str) -> tuple[str | None, str]:
    m = ARTICLE_RE.match(text)
    if not m:
        return None, text
    number, title = m.group(1), m.group(2).strip()
    return number, title


def _split_clause(text: str) -> tuple[str | None, str]:
    m = CLAUSE_RE.match(text)
    return (m.group(1), m.group(2).strip()) if m else (None, text)


# ---------------------------------------------------------------------------
# Đường dự phòng: regex trên HTML cũ
# ---------------------------------------------------------------------------


def _parse_by_regex(doc_id: str, blocks: list[Tag]) -> ParsedDocument:
    parsed = ParsedDocument(doc_id=doc_id, used_fallback=True)
    texts = dedupe_adjacent([block_text(t) for t in blocks])
    part = chapter = section = None
    article: ParsedArticle | None = None
    clause: ParsedClause | None = None

    for text in texts:
        if not text:
            continue
        heading = HEADING_RE.match(text)
        if heading and not ARTICLE_RE.match(text):
            kind = heading.group(1).lower()
            if kind == "phần":
                part, chapter, section = text, None, None
            elif kind == "chương":
                chapter, section = text, None
            else:
                section = text
            article = clause = None
            continue

        if ARTICLE_RE.match(text) and text.startswith("Điều"):
            number, title = _split_article_heading(text)
            article = ParsedArticle(
                number=number,
                title=title,
                text=text,
                order_index=len(parsed.articles),
                part_title=part,
                chapter_title=chapter,
                section_title=section,
                from_fallback_parser=True,
            )
            parsed.articles.append(article)
            clause = None
            continue

        if article is None:
            continue

        m = CLAUSE_RE.match(text)
        if m:
            clause = ParsedClause(number=m.group(1), text=text, order_index=len(article.clauses))
            article.clauses.append(clause)
        elif clause is not None:
            clause.text += "\n" + text
        article.text += "\n" + text

    _finalize(parsed)
    return parsed


# ---------------------------------------------------------------------------
# Hậu kiểm
# ---------------------------------------------------------------------------


def _finalize(parsed: ParsedDocument) -> None:
    for article in parsed.articles:
        article.text = article.text.strip()
        for clause in article.clauses:
            clause.text = clause.text.strip()


def check_article_numbers(parsed: ParsedDocument) -> list[str]:
    """Kiểm tra tính liên tục của số Điều; trả về danh sách cảnh báo, không tự sửa dữ liệu."""
    warnings: list[str] = []
    if not parsed.articles:
        warnings.append("không tách được Điều nào")
        return warnings

    missing_number = [a.order_index for a in parsed.articles if not a.number]
    if missing_number:
        warnings.append(f"{len(missing_number)} Điều không có số (vị trí {missing_number[:5]})")

    numeric = [
        (a.order_index, int(re.sub(r"\D", "", a.number))) for a in parsed.articles if a.number
    ]
    previous = None
    for _, value in numeric:
        if previous is not None and value not in (previous, previous + 1):
            warnings.append(f"số Điều nhảy cóc: {previous} -> {value}")
        previous = max(previous or 0, value)
    return warnings
