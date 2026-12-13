"""Đọc số viết kiểu tiếng Việt trong câu hỏi và câu trả lời, dùng chung giữa các package.

`eval/citation_eval` dùng để chấm con số của câu trả lời; `agent/calc_check` dùng để soát phép tính
của tool `calculate` có bỏ sót dữ kiện số của câu hỏi không. Đặt ở tầng gốc (như `docnum.py`) để
`agent/` không phải import vào `eval/`.
"""

from __future__ import annotations

import re
import unicodedata

from lawrag.docnum import DOC_NUM_ANYCASE_RE

# Số, phần thập phân, và đơn vị bằng chữ đứng ngay sau ("28 triệu", "1,5 triệu", "500 nghìn").
_NUMBER_RE = re.compile(
    r"(?<![\w.,])([1-9]\d{0,2}(?:[.,]\d{3})+|\d+)(?:[.,](\d+))?(?:\s*(nghìn|ngàn|triệu|tỷ|tỉ)(?!\w))?",
    re.IGNORECASE,
)
_NUMBER_WORDS = {"nghìn": 1e3, "ngàn": 1e3, "triệu": 1e6, "tỷ": 1e9, "tỉ": 1e9}
# Số chỉ vị trí hoặc định danh (Điều 113, khoản 7, năm 2019, số 45) không phải đáp án số. Sau
# "năm" chỉ bỏ năm dương lịch 4 chữ số: "nghỉ hằng năm 14 ngày", "mỗi năm 12 ngày" là số liệu
# (buổi đo 07/11, q5-07 trả lời đúng 14 ngày mà bị chấm sai).
_REFERENCE_NUMBER_RE = re.compile(
    r"\b(?:(?:điều|khoản|điểm|mục|chương|phần|phụ\s+lục|số)\s+\d+[a-zđ]?|năm\s+\d{4})\b",
    re.IGNORECASE,
)


def strip_reference_numbers(text: str) -> str:
    """Bỏ số hiệu văn bản và số đứng sau Điều/Khoản/Điểm/năm... trước khi tìm số liệu."""
    return _REFERENCE_NUMBER_RE.sub(" ", DOC_NUM_ANYCASE_RE.sub(" ", text or ""))


def numbers_in(text: str) -> list[float]:
    """Trích số, hiểu dấu phân cách nghìn, dấu phẩy thập phân và đơn vị bằng chữ.

    "28 triệu" là 28.000.000, "1,5 triệu" là 1.500.000, "500 nghìn" là 500.000, "2 tỷ" là
    2.000.000.000. Chỉ nhận một đơn vị đứng ngay sau số; "1 triệu 500 nghìn" thành hai số rời
    (1.000.000 và 500.000), chưa gộp.
    """
    values: list[float] = []
    for whole, fraction, word in _NUMBER_RE.findall(strip_reference_numbers(text)):
        value = _value(whole, fraction, word)
        if value is not None:
            values.append(value)
    return values


def _value(whole: str, fraction: str, word: str) -> float | None:
    digits = re.sub(r"[.,]", "", whole)
    try:
        value = float(digits + ("." + fraction if fraction else ""))
    except ValueError:
        return None
    return value * _NUMBER_WORDS.get(word.casefold(), 1)


def numbers_with_unit(text: str, unit: str) -> list[float]:
    """Như `numbers_in` nhưng chỉ lấy số có đơn vị `unit` đứng ngay sau ("12.000.000 đồng",
    "28 triệu đồng", "14 ngày").

    Đơn vị ghép như "đồng/tháng" so theo từ đầu ("đồng"). Số trung gian của phép tính
    ("2 x 6.000.000 = ...") hay số khác đơn vị ("12 tháng" khi đáp án là ngày) bị bỏ.
    """
    head = re.split(r"[/\s]+", unicodedata.normalize("NFC", unit).strip())[0]
    if not head:
        return numbers_in(text)
    after = re.compile(r"\s*" + re.escape(head) + r"(?!\w)", re.IGNORECASE)
    stripped = strip_reference_numbers(unicodedata.normalize("NFC", text or ""))
    values: list[float] = []
    for match in _NUMBER_RE.finditer(stripped):
        if not after.match(stripped, match.end()):
            continue
        value = _value(*match.groups(default=""))
        if value is not None:
            values.append(value)
    return values
