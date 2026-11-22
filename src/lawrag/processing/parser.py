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

Lỗi của nguồn mà parser chịu được (docs/notes/parser-issues.md):
- tiêu đề Điều gắn nhầm class `prov-clause`/`prov-content` (Luật BHXH 41/2024 Điều 6), gõ nhầm
  "Điêu 38.", hoặc mất chữ đầu "ề 27." (NĐ 85/2026, chỉ nhận khi số liền sau Điều trước);
- tiêu đề đặt trong thẻ `h1`–`h6` thay vì `p`/`div` (NĐ 33/2016);
- Điều trích dẫn trong văn bản sửa đổi: sau câu "...như sau:" thì "Điều N." là nội dung được trích,
  không phải Điều mới, trừ khi nó mang số liền sau Điều đang đọc (NĐ 88/2015 trích Điều 24b, 24c).

Văn bản cũ không có "Điều" (thông tư, thông tư liên tịch trước khoảng 2005): chia theo mục La Mã
"I., II." (`unit="section"`, số mục ghi vào `number`), mục "1., 2." bên trong là đơn vị con. Không
có cả mục La Mã thì cả phần thân là một đơn vị (`unit="body"`) và các mục "1.", "1-", "1/" là đơn
vị con. Phần trước mục đầu tiên (căn cứ, lời dẫn) bị bỏ như phần mở đầu của văn bản có Điều. Văn
bản viết liền không đánh số thì lấy cả văn bản làm một đơn vị.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from bs4 import Tag

from lawrag.processing.cleaner import block_text, clean_html, dedupe_adjacent
from lawrag.processing.formula_patches import apply_formula_patches
from lawrag.schemas import UnitKind

JsonDict = dict[str, Any]

# "Điều 35. Quyền đơn phương..." / "Điều 35a Quyền..." / "Điều 35:" / gõ nhầm "Điêu 38."
ARTICLE_RE = re.compile(r"^Đi[ềê]u\s+(\d+[a-zA-Z]?)\s*[.:\-–]?\s*(.*)$", re.DOTALL)
# Tiêu đề Điều gắn nhầm class: phải có dấu chấm sau số ("Điều 6. Chính sách..."), để khoản kiểu
# "Điều 3 được sửa đổi như sau:" không bị nhận nhầm
MISCLASSED_ARTICLE_RE = re.compile(r"^Đi[ềê]u\s+(\d+[a-zA-Z]?)\.\s+(\S.*)$", re.DOTALL)
# Tiêu đề Điều bị nguồn cắt mất chữ đầu: "ề 27. Tài liệu giới thiệu..." (NĐ 85/2026). Phần bị cắt
# phải là 1–3 chữ cái: cho phép dấu ngoặc kép hay không có gì thì khoản được trích trong văn bản sửa
# đổi (`"2. Khi người sử dụng lao động...`, NĐ 148/2018) bị nhận nhầm thành Điều 2.
BROKEN_ARTICLE_RE = re.compile(r"^[^\W\d_]{1,3}\s*(\d+[a-zA-Z]?)\.\s+(\S.*)$", re.DOTALL)
# Tiêu đề Điều gắn nhầm class chỉ được nhận khi ngắn như một tiêu đề
MAX_ARTICLE_HEADING_CHARS = 300
# Câu dẫn của văn bản sửa đổi: các đoạn sau nó là nội dung được trích nguyên văn, tới dấu đóng
# ngoặc kép. Phải có động từ sửa đổi: "Mức trợ cấp được tính như sau:" là câu thường.
QUOTE_INTRO_RE = re.compile(
    r"(sửa đổi|bổ sung|thay thế|thay đổi).*(như sau|sau đây)\s*:\s*[“\"]?\s*$", re.IGNORECASE
)
QUOTE_CLOSE_RE = re.compile(r"[”\"]\s*[.;]?\s*$")
# Mục La Mã của văn bản cũ không có Điều: "I. ĐỐI TƯỢNG ÁP DỤNG", "II- CHẾ ĐỘ", "III/ TỔ CHỨC"
ROMAN_SECTION_RE = re.compile(r"^([IVXL]+)\s*[.\-–/:]\s*(.*)$", re.DOTALL)
# Mục đánh số của văn bản cũ không có Điều: "1. ", "1- ", "1/ ", "1) "
BODY_ITEM_RE = re.compile(r"^(\d+[a-zA-Z]?)\s*[.)/\-–]\s*(\S.*)$", re.DOTALL)
MAX_SECTION_HEADING_CHARS = 250
# Văn bản viết liền không đánh số chỉ thành một đơn vị khi có nội dung đáng kể
MIN_BODY_CHARS = 300
# Đường regex không mở Khoản mới khi số vượt số lớn nhất đã gặp quá 3 (+2, +3 vẫn gặp ở Khoản thật
# mà nguồn bỏ sót). Số tiền đầu dòng ("305. 621 đồng x 192%", TT 06/LB-TT) nhảy xa hơn nhiều.
MAX_CLAUSE_STEP = 3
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
# "Phụ lục I. Các biểu mẫu về..." (TT 21/2021): có số và dấu ngăn thì tên viết thường vẫn là tiêu
# đề; câu thường như "Phụ lục I ban hành kèm theo..." không có dấu ngăn sau số
NUMBERED_APPENDIX_RE = re.compile(
    r"^(PHỤ LỤC|Phụ lục)\s+(?:số\s*)?([IVXLCDM]+|\d+[a-zA-Z]?)\s*[.:\-–]\s*\S"
)
MAX_TAIL_HEADING_CHARS = 200
# Khối chữ ký: "Nơi nhận:", "KT. BỘ TRƯỞNG", "TM. CHÍNH PHỦ", "TL. ...", "TUQ. ...", "Q. ..."
SIGNATURE_RE = re.compile(r"^(Nơi nhận\s*:|(KT|TM|TL|TUQ|Q)\.\s*[A-ZĐ])")
# Văn bản ban hành kèm theo: dòng tên viết hoa, vài đoạn sau là "(Ban hành kèm theo ...)"
ATTACHED_TITLE_RE = re.compile(
    r"^(QUY CHẾ|QUY ĐỊNH|ĐIỀU LỆ|QUY TRÌNH|QUY CHUẨN|HƯỚNG DẪN|CHƯƠNG TRÌNH|KẾ HOẠCH|ĐỀ ÁN|DANH MỤC)\b"
)
ATTACHED_NOTE_RE = re.compile(r"^\(?\s*(Ban hành\s+)?kèm theo\b", re.IGNORECASE)
# Chú thích "(Ban hành kèm theo ...)" dính cuối dòng tên: "VỀ QUẢN LÝ CHI TRẢ ... (Ban hành kèm theo
# Quyết định số 488/QĐ-BHXH ...)" (HTML cũ xuống dòng bằng <br>)
ATTACHED_NOTE_INLINE_RE = re.compile(r"\(\s*(Ban hành\s+)?kèm theo\b", re.IGNORECASE)
ATTACHED_LOOKAHEAD = 4
ATTACHED_LABEL = "Văn bản kèm theo"
STRUCTURAL_CLASSES = frozenset(
    {"prov-part", "prov-chapter", "prov-section", "prov-article", "prov-clause", "prov-item"}
)
BLOCK_TAGS = ["p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6"]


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
    unit: UnitKind = "article"

    @property
    def label(self) -> str:
        """Tên đơn vị để trích dẫn: "Điều 5", "Mục II", hoặc rỗng khi cả phần thân là một đơn vị."""
        if self.unit == "body":
            return ""
        word = "Mục" if self.unit == "section" else "Điều"
        return f"{word} {self.number}" if self.number else word

    @property
    def context_string_parts(self) -> list[str]:
        """Các mảnh ngữ cảnh, chưa gắn tên văn bản (chunker sẽ gắn)."""
        parts = [p for p in (self.part_title, self.chapter_title, self.section_title) if p]
        head = self.label
        if head:
            parts.append(f"{head}. {self.title}" if self.title else head)
        elif self.title:
            parts.append(self.title)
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
    # Công thức vbpl để dạng ảnh (cleaner bỏ) hoặc không có: chèn bản chép tay có nguồn
    html = apply_formula_patches(doc_id, html or "")
    soup = clean_html(html)

    # Chỉ lấy khối lá; tiêu đề h1–h6 cũng là khối (NĐ 33/2016 để "Điều 8." trong <h2>)
    blocks = [t for t in soup.find_all(BLOCK_TAGS) if not t.find(BLOCK_TAGS)]
    if not any(block_text(t) for t in blocks):
        # Văn bản cũ dàn trang cả toàn văn trong một bảng (26-LĐTT, 33-LĐ/TT, khoảng 11 nghìn
        # ký tự): bỏ bảng là mất hết, nên đọc lại có giữ bảng
        soup = clean_html(html or "", tables="keep")
        blocks = [t for t in soup.find_all(BLOCK_TAGS) if not t.find(BLOCK_TAGS)]
    if any("prov-article" in (t.get("class") or []) for t in blocks):
        parsed = _parse_by_class(doc_id, blocks)
    else:
        parsed = _parse_by_regex(doc_id, blocks)
        if not parsed.articles:
            parsed = _parse_by_regex(doc_id, blocks, unit="section")
        if not parsed.articles:
            parsed = _parse_by_regex(doc_id, blocks, unit="body")
        if not parsed.articles and sum(len(block_text(t)) for t in blocks) >= MIN_BODY_CHARS:
            parsed = _parse_by_regex(doc_id, blocks, unit="body", open_at_start=True)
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
        if not NUMBERED_APPENDIX_RE.match(text):
            return None
    return f"Phụ lục {m.group(2)}" if m.group(2) else "Phụ lục"


def is_attached_start(texts: list[str], i: int) -> bool:
    """Đoạn i là tên văn bản ban hành kèm theo ("QUY CHẾ", rồi "(Kèm theo ...)" ngay sau)."""
    text = texts[i]
    if len(text) > MAX_TAIL_HEADING_CHARS or text != text.upper():
        return False
    if not ATTACHED_TITLE_RE.match(text):
        return False
    following = texts[i + 1 : i + 1 + ATTACHED_LOOKAHEAD]
    return any(ATTACHED_NOTE_RE.match(t) or ATTACHED_NOTE_INLINE_RE.search(t) for t in following)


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
        if self.in_signature and ARTICLE_RE.match(text):
            self.dropped_articles += 1
        return self.in_signature

    def finish(self) -> None:
        for appendix in self.parsed.appendices:
            appendix.text = appendix.text.strip()
            appendix.title = _appendix_title(appendix)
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
    orphans = 0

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

        heading = None
        if "prov-article" in cls:
            heading = _split_article_heading(text)
        else:
            heading = _misclassed_article(cls, text, parsed.articles)
        if heading is not None:
            number, title = heading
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

        if cls & {"prov-clause", "prov-item"} and article is None and parsed.articles:
            # Khoản/điểm không thuộc Điều nào: nguồn thiếu tiêu đề Điều (NĐ 85/2026 Điều 32).
            # Giữ vào một Điều không số, không đoán số; check_article_numbers sẽ báo ra.
            orphans += 1
            article = ParsedArticle(
                number=None,
                title="",
                text="",
                order_index=len(parsed.articles),
                part_title=part,
                chapter_title=chapter,
                section_title=section,
            )
            parsed.articles.append(article)
            pending_heading = None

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
    if orphans:
        parsed.warnings.append(
            f"{orphans} Điều không có tiêu đề trong nguồn, khoản được giữ trong Điều không số"
        )
    _finalize(parsed)
    return parsed


def _numeric(number: str | None) -> int | None:
    digits = re.sub(r"\D", "", number or "")
    return int(digits) if digits else None


def _is_next(number: str, articles: list[ParsedArticle]) -> bool:
    """Số `number` liền sau Điều có số gần nhất (Điều đầu tiên thì phải là 1)."""
    previous = next((_numeric(a.number) for a in reversed(articles) if a.number), 0)
    return _numeric(number) == previous + 1 and number.isdigit()


def _misclassed_article(
    cls: set[str], text: str, articles: list[ParsedArticle]
) -> tuple[str, str] | None:
    """Tiêu đề Điều mà nguồn gắn nhầm class; chỉ nhận khi số liền sau Điều trước."""
    if len(text) > MAX_ARTICLE_HEADING_CHARS:
        return None
    if cls & {"prov-clause", "prov-content"}:
        m = MISCLASSED_ARTICLE_RE.match(text)
        if m and _is_next(m.group(1), articles):
            return m.group(1), m.group(2).strip()
    if "prov-content" in cls:
        m = BROKEN_ARTICLE_RE.match(text)
        if m and _is_next(m.group(1), articles):
            return m.group(1), m.group(2).strip()
    return None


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


def _unit_heading(text: str, unit: UnitKind) -> tuple[str | None, str] | None:
    """Đoạn mở một đơn vị mới trong đường regex: (số, tiêu đề), hoặc None."""
    if unit == "article":
        m = ARTICLE_RE.match(text)
        return (m.group(1), m.group(2).strip()) if m else None
    if unit == "section":
        m = ROMAN_SECTION_RE.match(text)
        if m and len(text) <= MAX_SECTION_HEADING_CHARS:
            return m.group(1), m.group(2).strip()
        return None
    return None


def _plausible_clause(m: re.Match[str], clauses: list[ParsedClause]) -> bool:
    """Đoạn khớp mẫu "N." có thật là đầu một Khoản mới không (chỉ dùng ở đường regex).

    Không phải khi:
    - chữ số dính liền sau dấu: số tiền "375.000 đồng", đề mục con "2.1.", ngày "15/4/2003";
    - nội dung mở đầu bằng chữ số mà số không đúng bằng Khoản trước cộng 1: "N. <số>" thường là
      phép tính ("305. 621 đồng x 192%" sau Khoản 1) hoặc đề mục con viết rời ("1. 1.");
    - số vượt số lớn nhất đã gặp quá `MAX_CLAUSE_STEP`. So với số lớn nhất chứ không với Khoản
      liền trước, vì danh sách 1, 2, 3 trong phần trích của văn bản sửa đổi xen giữa các mục
      "11.", "12." của chính nó (NĐ 61/2020/NĐ-CP).
    Đoạn bị từ chối được nối vào Khoản đang đọc, nên không mất chữ nào.
    """
    number, body = m.group(1), m.group(2)
    if body[:1].isdigit() and m.start(2) > 0 and not m.string[m.start(2) - 1].isspace():
        return False
    value = _numeric(number)
    if value is None:
        return False
    numbers = [n for n in (_numeric(c.number) for c in clauses) if n is not None]
    if body[:1].isdigit():
        return value == (numbers[-1] if numbers else 0) + 1
    return not numbers or value <= max(numbers) + MAX_CLAUSE_STEP


def _parse_by_regex(
    doc_id: str, blocks: list[Tag], unit: UnitKind = "article", open_at_start: bool = False
) -> ParsedDocument:
    parsed = ParsedDocument(doc_id=doc_id, used_fallback=True)
    texts = dedupe_adjacent([block_text(t) for t in blocks])
    item_re = BODY_ITEM_RE if unit == "body" else CLAUSE_RE
    part = chapter = section = None
    article: ParsedArticle | None = None
    clause: ParsedClause | None = None
    tail = _Tail(parsed)
    # Đang ở trong nội dung được trích của văn bản sửa đổi (sau câu "...như sau:")
    quoting = False

    for i, text in enumerate(texts):
        if not text:
            continue
        if parsed.articles and tail.feed(texts, i):
            continue
        heading = HEADING_RE.match(text)
        if heading and not ARTICLE_RE.match(text) and not quoting:
            kind = heading.group(1).lower()
            if kind == "phần":
                part, chapter, section = text, None, None
            elif kind == "chương":
                chapter, section = text, None
            else:
                section = text
            article = clause = None
            continue

        opened = _unit_heading(text, unit)
        if opened is not None and quoting and unit == "article":
            # Trong phần trích, chỉ Điều mang số liền sau mới là Điều mới của văn bản này
            number = opened[0]
            if not (number and _is_next(number, parsed.articles)):
                opened = None
        if opened is not None:
            quoting = False
        if opened is None and unit == "body" and article is None:
            # Văn bản không có Điều lẫn mục La Mã: phần thân bắt đầu từ mục "1." đầu tiên, hoặc
            # từ đầu văn bản nếu không có mục đánh số nào
            first = item_re.match(text)
            if open_at_start or (first and _plausible_clause(first, [])):
                opened = (None, "")
        if opened is not None:
            number, title = opened
            article = ParsedArticle(
                number=number,
                title=title,
                text=text if unit != "body" else "",
                order_index=len(parsed.articles),
                part_title=part,
                chapter_title=chapter,
                section_title=section,
                from_fallback_parser=True,
                unit=unit,
            )
            parsed.articles.append(article)
            clause = None
            if unit != "body":
                continue

        if article is None:
            continue

        m = item_re.match(text)
        if m and not quoting and _plausible_clause(m, article.clauses):
            clause = ParsedClause(number=m.group(1), text=text, order_index=len(article.clauses))
            article.clauses.append(clause)
        elif clause is not None:
            clause.text += "\n" + text
        article.text += "\n" + text

        if QUOTE_INTRO_RE.search(text):
            quoting = True
        elif quoting and QUOTE_CLOSE_RE.search(text):
            quoting = False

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

    articles = [a for a in parsed.articles if a.unit == "article"]
    if not articles:
        # Văn bản cũ chia theo mục La Mã hoặc chỉ có phần thân: không có số Điều để kiểm
        return warnings
    missing_number = [a.order_index for a in articles if not a.number]
    if missing_number:
        warnings.append(f"{len(missing_number)} Điều không có số (vị trí {missing_number[:5]})")

    numeric = [(a.order_index, _numeric(a.number)) for a in articles if _numeric(a.number)]
    previous = None
    for _, value in numeric:
        if previous is not None and value not in (previous, previous + 1):
            warnings.append(f"số Điều nhảy cóc: {previous} -> {value}")
        previous = max(previous or 0, value)
    return warnings
