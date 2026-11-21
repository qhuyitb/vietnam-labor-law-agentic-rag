"""Tách câu trả lời (và đáp án mẫu) tiếng Việt thành đơn vị để judge chấm từng câu một.

Tách tất định bằng regex, không dùng thư viện NLP. Một đơn vị kết thúc ở `.`, `!`, `?` hoặc
xuống dòng (không phải `;`); không cắt giữa số (`1.500.000`, `0,5`), số hiệu văn bản (`13/2023/NĐ-CP`)
vì các ký tự đó không có khoảng trắng theo sau, và không cắt sau tham chiếu
`Điều N` / `khoản N` / `điểm x` khi từ kế tiếp bắt đầu bằng chữ số hoặc chữ thường.
"""

from __future__ import annotations

import re

# Dòng gạch đầu dòng hoặc đánh số: "- a", "• a", "1. a", "1) a", "a) a", "đ) a".
_BULLET = re.compile(r"^\s*(?:[-•*–]\s+|\d{1,2}[.)]\s+|[a-zđ]\)\s+)", re.IGNORECASE)
# Dấu kết thúc câu (không gồm `;`, vì danh sách liệt kê "a; b; c." là một đơn vị) và khoảng trắng theo sau (số và số hiệu không có khoảng trắng sau dấu chấm).
_END = re.compile(r"[.!?]+(?=\s)")
# Phần cuối đoạn trước là tham chiếu điều khoản: "Điều 98", "khoản 1", "điểm a", "Điều 5a".
_REF_TAIL = re.compile(r"(?:Điều|khoản|điểm)\s+(?:\d+[a-zđ]?|[a-zđ])[.!?]*$", re.IGNORECASE)


def _is_continuation(before: str, after: str) -> bool:
    """Dấu chấm đứng sau tham chiếu điều khoản và câu tiếp theo bắt đầu bằng số hoặc chữ thường."""
    if not _REF_TAIL.search(before):
        return False
    nxt = after.lstrip()[:1]
    return nxt.isdigit() or nxt.islower()


def _split_line(line: str) -> list[str]:
    """Tách một dòng thường (không phải bullet) thành các câu."""
    parts: list[str] = []
    start = 0
    for m in _END.finditer(line):
        if _is_continuation(line[start : m.end()], line[m.end() :]):
            continue
        parts.append(line[start : m.end()].strip())
        start = m.end()
    parts.append(line[start:].strip())
    return [p for p in parts if p]


def split_sentences(text: str, *, min_chars: int = 12) -> list[str]:
    """Tách văn bản thành các đơn vị câu.

    Dòng bullet/đánh số là đơn vị riêng và không bị gộp vào đơn vị trước. Mảnh thường ngắn hơn
    `min_chars` được gộp vào đơn vị liền trước; nếu chưa có đơn vị trước thì giữ nguyên.
    """
    units: list[str] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if _BULLET.match(line):
            units.append(line.strip())
            continue
        for part in _split_line(line):
            if units and (len(part) < min_chars or part[0].islower()):
                units[-1] = f"{units[-1]} {part}"
            else:
                units.append(part)
    return units
