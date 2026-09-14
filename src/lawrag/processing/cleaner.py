"""Làm sạch và chuẩn hóa HTML toàn văn trước khi phân tích cấu trúc.

Bốn việc, theo đúng thứ tự trong đề cương mục 3.1:

1. Chuẩn hóa Unicode về NFC. Văn bản trên nguồn trộn cả hai cách bỏ dấu tiếng Việt (dấu rời và
   dấu liền), nếu không chuẩn hóa thì cùng một từ sẽ thành hai chuỗi byte khác nhau, làm hỏng cả
   tìm kiếm từ khóa lẫn so khớp trích dẫn.
2. Bỏ phần không phải nội dung quy phạm: khối <table> (phần tiêu đề cơ quan ban hành, biểu mẫu,
   phụ lục dạng bảng), thẻ <style>, <script>, và chú thích HTML.
3. Chuẩn hóa khoảng trắng: &nbsp; thành dấu cách thường, gộp dấu cách liên tiếp, bỏ đoạn rỗng.
4. Bỏ đoạn trùng lặp liền kề, hay gặp ở văn bản nhập liệu hai lần.

Điều quan trọng: hàm ở đây **không** đụng tới thuộc tính id và class của thẻ. Parser dựa vào
`class="prov-*"` và id UUID để đọc cấu trúc, xóa chúng đi là mất luôn bộ xương của văn bản.
"""

from __future__ import annotations

import re
import unicodedata

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

# Thẻ mang nội dung quy phạm; mọi thẻ khác chỉ là trình bày
BLOCK_TAGS = ("p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6")
DROP_TAGS = ("table", "style", "script", "img", "figure")

_WS_RE = re.compile(r"[ \t ​]+")
_NEWLINES_RE = re.compile(r"\n{3,}")


def normalize_text(text: str) -> str:
    """Chuẩn hóa NFC và khoảng trắng cho một đoạn văn bản thuần."""
    text = unicodedata.normalize("NFC", text)
    text = text.replace(" ", " ").replace("​", "")
    text = _WS_RE.sub(" ", text)
    return text.strip()


def clean_html(html: str, *, drop_tables: bool = True) -> BeautifulSoup:
    """Trả về cây HTML đã làm sạch, giữ nguyên id và class của các thẻ khối."""
    soup = BeautifulSoup(unicodedata.normalize("NFC", html or ""), "lxml")

    for comment in soup.find_all(string=lambda s: isinstance(s, Comment)):
        comment.extract()

    drop = DROP_TAGS if drop_tables else tuple(t for t in DROP_TAGS if t != "table")
    for tag_name in drop:
        for tag in soup.find_all(tag_name):
            tag.decompose()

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
