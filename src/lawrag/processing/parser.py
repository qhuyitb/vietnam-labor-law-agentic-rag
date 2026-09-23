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

Phần đuôi văn bản (deviation #15). Sau Điều cuối, HTML còn khối chữ ký ("Nơi nhận:", "KT. BỘ
TRƯỞNG"), phụ lục ("Phụ lục I", mẫu biểu, danh mục) và đôi khi cả một văn bản ban hành kèm theo
("QUY CHẾ ... (Kèm theo Quyết định số ...)"). Các đoạn này không gắn class, nên nếu không nhận
biết thì chúng dính hết vào Điều cuối, có Điều phình tới 60 nghìn ký tự. Parser tách chúng ra:
- khối chữ ký bị bỏ, vì không phải nội dung quy phạm;
- mỗi phụ lục thành một `ParsedAppendix`, chunker sẽ dựng chunk riêng có cờ;
- văn bản kèm theo cũng thành một `ParsedAppendix` nhãn "Văn bản kèm theo". Nếu bên trong có
  "Điều N." thì ghi cảnh báo: các Điều đó chưa được tách thành chunk riêng.
Mẫu biểu trong phụ lục hay chứa "Điều 1." của một quyết định mẫu, nên khi đã ở trong phần đuôi
thì đường regex không nhận "Điều N." nữa. Khối gắn class `prov-*` thì vẫn tin theo nguồn: gặp là
quay về phần thân văn bản.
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

# "Phụ lục", "PHỤ LỤC I", "Phụ lục số 02", "Phụ lục II DANH MỤC ..."; phần sau nhãn phải trống,
# viết hoa hoặc mở ngoặc, để câu thường như "Phụ lục này áp dụng..." không bị nhận nhầm.
APPENDIX_RE = re.compile(
    r"^(PHỤ LỤC|Phụ lục)(?:\s+(?:số\s*)?([IVXLCDM]+|\d+[a-zA-Z]?)\b)?\s*[:.\-–]?\s*(.*)$", re.DOTALL
)
MAX_TAIL_HEADING_CHARS = 200
# Khối chữ ký: "Nơi nhận:", "KT. BỘ TRƯỞNG", "TM. CHÍNH PHỦ", "TL. ...", "TUQ. ...", "Q. ..."
SIGNATURE_RE = re.compile(r"^(Nơi nhận\s*:|(KT|TM|TL|TUQ|Q)\.\s*[A-ZĐ])")
# Văn bản ban hành kèm theo: dòng tên viết hoa, vài đoạn sau là "(Ban hành kèm theo ...)"
ATTACHED_TITLE_RE = re.compile(
    r"^(QUY CHẾ|QUY ĐỊNH|ĐIỀU LỆ|QUY TRÌNH|QUY CHUẨN|HƯỚNG DẪN|CHƯƠNG TRÌNH|KẾ HOẠCH|ĐỀ ÁN)\b"
)
ATTACHED_NOTE_RE = re.compile(r"^\(?\s*(Ban hành\s+)?kèm theo\b", re.IGNORECASE)
ATTACHED_LOOKAHEAD = 4
ATTACHED_LABEL = "Văn bản kèm theo"
STRUCTURAL_CLASSES = frozenset(
    {"prov-part", "prov-chapter", "prov-section", "prov-article", "prov-clause", "prov-item"}
)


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
class ParsedAppendix:
    """Một phụ lục, hoặc một văn bản ban hành kèm theo, nằm sau Điều cuối."""

    label: str
    title: str
    text: str
    order_index: int


@dataclass
class ParsedDocument:
    doc_id: str
    articles: list[ParsedArticle] = field(default_factory=list)
    appendices: list[ParsedAppendix] = field(default_factory=list)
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
# Phần đuôi: chữ ký, phụ lục, văn bản kèm theo
# ---------------------------------------------------------------------------


def appendix_label(text: str) -> str | None:
    """Trả về nhãn "Phụ lục I" / "Phụ lục" nếu đoạn là tiêu đề phụ lục, ngược lại None."""
    if len(text) > MAX_TAIL_HEADING_CHARS:
        return None
    m = APPENDIX_RE.match(text)
    if not m:
        return None
    rest = m.group(3).strip()
    if rest and not (rest.startswith("(") or rest == rest.upper()):
        return None
    return f"Phụ lục {m.group(2)}" if m.group(2) else "Phụ lục"


def is_attached_start(texts: list[str], i: int) -> bool:
    """Đoạn i là tên văn bản ban hành kèm theo ("QUY CHẾ", rồi "(Kèm theo ...)" ngay sau)."""
    text = texts[i]
    if len(text) > MAX_TAIL_HEADING_CHARS or text != text.upper():
        return False
    if not ATTACHED_TITLE_RE.match(text):
        return False
    return any(ATTACHED_NOTE_RE.match(t) for t in texts[i + 1 : i + 1 + ATTACHED_LOOKAHEAD])


@dataclass
class _Tail:
    """Trạng thái phần đuôi khi duyệt các đoạn: đang ở phụ lục nào, hay đang trong khối chữ ký."""

    parsed: ParsedDocument
    current: ParsedAppendix | None = None
    in_signature: bool = False
    # Đoạn dạng "Điều N." bị bỏ vì nằm sau chữ ký mà không thuộc phụ lục nào: báo ra để soi tay
    dropped_articles: int = 0

    def reset(self) -> None:
        self.current = None
        self.in_signature = False

    def feed(self, texts: list[str], i: int) -> bool:
        """Xử lý đoạn i nếu nó thuộc phần đuôi. Trả về True khi đã xử lý, nơi gọi bỏ qua đoạn đó."""
        text = texts[i]
        label = appendix_label(text)
        if label is None and self.current is None and is_attached_start(texts, i):
            label = ATTACHED_LABEL
        if label is not None:
            self.current = ParsedAppendix(
                label=label, title="", text=text, order_index=len(self.parsed.appendices)
            )
            self.parsed.appendices.append(self.current)
            self.in_signature = False
            return True
        if self.current is None and SIGNATURE_RE.match(text):
            self.in_signature = True
            return True
        if self.current is not None:
            self.current.text += "\n" + text
            return True
        if self.in_signature and ARTICLE_RE.match(text) and text.startswith("Điều"):
            self.dropped_articles += 1
        return self.in_signature

    def finish(self) -> None:
        for appendix in self.parsed.appendices:
            appendix.text = appendix.text.strip()
            appendix.title = _appendix_title(appendix)
            if appendix.label == ATTACHED_LABEL:
                inner = sum(
                    1
                    for line in appendix.text.split("\n")
                    if line.startswith("Điều") and ARTICLE_RE.match(line)
                )
                if inner:
                    self.parsed.warnings.append(
                        f"văn bản kèm theo '{appendix.title[:60]}' có {inner} Điều, "
                        "đang gộp thành một phụ lục, chưa tách Điều"
                    )
        if self.dropped_articles:
            self.parsed.warnings.append(
                f"bỏ {self.dropped_articles} đoạn dạng 'Điều N.' nằm sau khối chữ ký"
            )


def _appendix_title(appendix: ParsedAppendix) -> str:
    """Tên phụ lục: phần viết hoa sau nhãn, hoặc dòng viết hoa ngay sau dòng nhãn."""
    lines = appendix.text.split("\n")
    if appendix.label == ATTACHED_LABEL:
        title_lines: list[str] = []
        for line in lines:
            if ATTACHED_NOTE_RE.match(line):
                break
            title_lines.append(line)
        return " ".join(title_lines[:4])
    m = APPENDIX_RE.match(lines[0])
    rest = m.group(3).strip() if m else ""
    if rest and not rest.startswith("("):
        return rest
    for line in lines[1:3]:
        head = line.split("(", 1)[0].strip()
        if head and head == head.upper() and len(head) <= MAX_TAIL_HEADING_CHARS:
            return head
    return ""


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

    texts = [block_text(tag) for tag in blocks]
    tail = _Tail(parsed)

    for i, tag in enumerate(blocks):
        cls = _classes(tag)
        text = texts[i]
        if not text:
            continue

        # Khối gắn class là bộ xương do nguồn dựng: gặp là quay về phần thân văn bản
        if cls & STRUCTURAL_CLASSES:
            tail.reset()
        elif parsed.articles and tail.feed(texts, i):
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

    tail.finish()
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
    tail = _Tail(parsed)

    for i, text in enumerate(texts):
        if not text:
            continue
        if parsed.articles and tail.feed(texts, i):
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

    tail.finish()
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
