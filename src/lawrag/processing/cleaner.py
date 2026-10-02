"""Làm sạch và chuẩn hóa HTML toàn văn trước khi phân tích cấu trúc.

Bốn việc, theo đúng thứ tự trong đề cương mục 3.1:

1. Chuẩn hóa Unicode về NFC. Văn bản trên nguồn trộn cả hai cách bỏ dấu tiếng Việt (dấu rời và
   dấu liền), nếu không chuẩn hóa thì cùng một từ sẽ thành hai chuỗi byte khác nhau, làm hỏng cả
   tìm kiếm từ khóa lẫn so khớp trích dẫn.
2. Bỏ phần không phải nội dung quy phạm: thẻ <style>, <script>, ảnh và chú thích HTML. Bảng thì
   **giữ nội dung**: bảng số liệu là nội dung quy phạm thật (mức lương tối thiểu vùng của
   NĐ 293/2025 Điều 3 nằm trọn trong bảng), nên mỗi hàng thành một đoạn `| ô | ô | ô |`. Chỉ bỏ hai
   loại bảng trình bày: bảng đầu văn bản (tên cơ quan, quốc hiệu, số hiệu) và bảng ký tên ("Nơi
   nhận"). Bản cũ bỏ mọi bảng, làm mất khoảng 1.350 bảng số liệu ở 304 văn bản trong kho.
   Chuỗi chấm để điền tay của biểu mẫu (`... ... ...`, `……`) thu về một dấu `…`: chúng không mang
   chữ nào mà làm chunk dài ra hàng nghìn ký tự.
3. Chuẩn hóa khoảng trắng: &nbsp; thành dấu cách thường, gộp dấu cách liên tiếp, bỏ đoạn rỗng.
4. Bỏ đoạn trùng lặp liền kề, hay gặp ở văn bản nhập liệu hai lần.

Điều quan trọng: hàm ở đây **không** đụng tới thuộc tính id và class của thẻ. Parser dựa vào
`class="prov-*"` và id UUID để đọc cấu trúc, xóa chúng đi là mất luôn bộ xương của văn bản.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

# Thẻ mang nội dung quy phạm; mọi thẻ khác chỉ là trình bày
BLOCK_TAGS = ("p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6")
DROP_TAGS = ("style", "script", "img", "figure")
TableMode = Literal["rows", "keep"]
LAYOUT_CELL_BLOCKS = 3
CELL_SEP = " | "

# Bảng trình bày, không phải nội dung: đầu văn bản (quốc hiệu) và khối ký tên ("Nơi nhận", hoặc chỉ
# "KT. BỘ TRƯỞNG ... (Đã ký)" như QĐ 955/1998/QĐ-BLĐTBXH)
_LAYOUT_TABLE_RE = re.compile(
    r"CỘNG HÒA XÃ HỘI CHỦ NGHĨA|CỘNG HOÀ XÃ HỘI CHỦ NGHĨA|Nơi nhận\s*:|\(Đã ký\)"
    r"|^\s*(KT|TM|TL|TUQ)\.\s*[A-ZĐ]",
    re.IGNORECASE,
)
# Từ 4 ký tự chấm trở lên (có thể xen dấu cách): chỗ trống để điền tay trong biểu mẫu
_FILL_DOTS_RE = re.compile(r"(?:[.…]\s*){4,}")

_WS_RE = re.compile(r"[ \t ​]+")
_NEWLINES_RE = re.compile(r"\n{3,}")


def normalize_text(text: str) -> str:
    """Chuẩn hóa NFC và khoảng trắng cho một đoạn văn bản thuần."""
    text = unicodedata.normalize("NFC", text)
    text = text.replace(" ", " ").replace("​", "")
    text = _FILL_DOTS_RE.sub("… ", text)
    text = _WS_RE.sub(" ", text)
    return text.strip()


def table_rows(table: Tag) -> list[str]:
    """Mỗi hàng của bảng thành một dòng `| ô | ô | ô |`; bỏ hàng rỗng.

    Dòng bắt đầu bằng `|` nên regex tìm "Điều N." hay "1." ở đầu dòng của parser không bao giờ coi
    một ô bảng là Điều hay Khoản mới.
    """
    rows = []
    for tr in table.find_all("tr"):
        if tr.find_parent("table") is not table:
            continue  # hàng của bảng lồng: đã nằm trong chữ của ô chứa nó
        cells = [
            normalize_text(td.get_text(" ", strip=True))
            for td in tr.find_all(["td", "th"], recursive=False)
        ]
        cells = [c for c in cells if c]
        if cells:
            rows.append(f"| {CELL_SEP.join(cells)} |")
    return rows


def _is_page_layout(table: Tag) -> bool:
    """Bảng dùng để dàn trang chứ không phải bảng số liệu: chỉ một cột có chữ, ô chứa nhiều đoạn.

    Văn bản cũ đặt cả toàn văn vào một ô (26-LĐTT, 33-LĐ/TT); gộp hàng thành một dòng thì mất hết
    ranh giới đoạn và parser không tách được Điều, nên loại này chỉ gỡ khung bảng. Bảng nhiều cột thì
    luôn là bảng số liệu, kể cả khi ô có nhiều dòng (danh mục trang bị bảo hộ của QĐ 955/1998:
    cột số thứ tự, tên nghề, trang bị), để giữ liên kết giữa các ô của cùng một hàng.
    """
    for tr in table.find_all("tr"):
        if tr.find_parent("table") is not table:
            continue
        filled = [
            td for td in tr.find_all(["td", "th"], recursive=False) if td.get_text(strip=True)
        ]
        if len(filled) > 1:
            return False
    return any(
        len(cell.find_all(BLOCK_TAGS)) >= LAYOUT_CELL_BLOCKS
        for cell in table.find_all(["td", "th"])
    )


def _flatten_tables(soup: BeautifulSoup) -> None:
    """Đổi bảng thành đoạn văn để parser đọc được, đúng vị trí của bảng trong văn bản.

    - bảng trình bày (quốc hiệu, ký tên): bỏ;
    - bảng dàn trang: gỡ khung, giữ các đoạn bên trong theo thứ tự;
    - bảng số liệu: mỗi hàng thành một đoạn <p> `| ô | ô | ô |`. Đoạn mới không có class nên parser
      nối nó vào Điều hoặc Khoản đang đọc.
    """
    for table in soup.find_all("table"):
        if table.find_parent("table") or table.parent is None:
            continue
        if _LAYOUT_TABLE_RE.search(table.get_text(" ", strip=True)):
            table.decompose()
            continue
        if _is_page_layout(table):
            for cell in table.find_all(["td", "th"]):
                for child in list(cell.children):
                    table.insert_before(child.extract())
            table.decompose()
            continue
        for row in table_rows(table):
            p = soup.new_tag("p")
            p.string = row
            table.insert_before(p)
        table.decompose()


def clean_html(html: str, *, tables: TableMode = "rows") -> BeautifulSoup:
    """Trả về cây HTML đã làm sạch, giữ nguyên id và class của các thẻ khối.

    `tables="rows"` (mặc định) đổi bảng nội dung thành dòng chữ; `"keep"` giữ nguyên thẻ bảng,
    dùng cho văn bản cũ dàn trang cả toàn văn trong bảng (các đoạn nằm trong ô).
    """
    soup = BeautifulSoup(unicodedata.normalize("NFC", html or ""), "lxml")

    for comment in soup.find_all(string=lambda s: isinstance(s, Comment)):
        comment.extract()

    for tag_name in DROP_TAGS:
        for tag in soup.find_all(tag_name):
            tag.decompose()
    if tables == "rows":
        _flatten_tables(soup)

    # Chuẩn hóa khoảng trắng trong từng node chữ, không gộp các node lại với nhau
    for node in list(soup.find_all(string=True)):
        if isinstance(node, NavigableString):
            cleaned = node.replace(" ", " ").replace("​", "")
            if cleaned != node:
                node.replace_with(cleaned)

    # Bỏ thẻ khối rỗng (chỉ có khoảng trắng và không có thẻ con mang nội dung)
    for tag in soup.find_all(BLOCK_TAGS):
        if not tag.get_text(strip=True) and not tag.find(["img", "br"]):
            tag.decompose()

    return soup


def block_text(tag: Tag) -> str:
    """Lấy chữ của một thẻ khối, đã chuẩn hóa; các thẻ <br> thành dấu cách."""
    for br in tag.find_all("br"):
        br.replace_with(" ")
    return normalize_text(tag.get_text(" ", strip=True))


def dedupe_adjacent(texts: list[str]) -> list[str]:
    """Bỏ đoạn trùng ngay sau đoạn giống hệt nó (lỗi nhập liệu hai lần)."""
    out: list[str] = []
    for t in texts:
        if not out or out[-1] != t:
            out.append(t)
    return out


def collapse_blank_lines(text: str) -> str:
    return _NEWLINES_RE.sub("\n\n", text).strip()
