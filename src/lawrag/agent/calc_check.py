"""Soát lời gọi `calculate` của Agent, tất định, không gọi LLM.

Tool `calculate` chỉ tính đúng biểu thức nó nhận; nó không biết biểu thức có đúng công thức của luật
không. Buổi đo 25/10 có hai kiểu sai mà tool không chặn được:

- bỏ sót dữ kiện của câu hỏi: q5-10 "60.000 đồng một giờ, làm thêm 2 giờ" nhưng biểu thức là
  `luong_gio * 300%`, thiếu số giờ;
- tự đổi tỷ lệ sai: q5-30 luật ghi 0,5% nhưng biểu thức dùng `0.05` (5%).

Không tính là dữ kiện bỏ sót: ngày tháng, khoảng thời gian tính bình quân ("6 tháng liền kề"), và
"N năm M tháng" khi biểu thức đã dùng N + M/12 hay N*12 + M (buổi đo 01/11, q5-06, q5-14: từ L6 lời
nhắc thành dòng CHÚ Ý cho `generate`, nhắc nhầm làm câu trả lời đúng mang cảnh báo thừa).

Module này sinh lời nhắc gắn vào Observation của lượt `calculate` để mô hình tự gọi lại. Đây chỉ là
lời nhắc, không chặn phép tính: số trong câu hỏi có thể không phải dữ kiện của phép tính.

Tỷ lệ được soát với nguyên văn mọi đoạn đã truy xuất, không chỉ đoạn mang `passage_id`: công thức
hay gộp tỷ lệ của nhiều Khoản (Điều 98 BLLĐ: 150% ở khoản 1, 30% ở khoản 2, 20% ở khoản 3), và
Điều 56/57 NĐ 145/2020 mất dòng công thức nên prompt bảo mô hình trích đoạn giải thích của Nghị định
mà lấy tỷ lệ từ Điều 98 BLLĐ. Đổi lại, tỷ lệ sai mà tình cờ có ở một đoạn khác thì không bị nhắc.
"""

from __future__ import annotations

import math
import re
from decimal import Decimal

from lawrag.numbers import numbers_in
from lawrag.tools.calculate import CalculateInput

# Số trong biểu thức: không đứng sau chữ (tên biến như `so_gio2`), có thể có `%` theo sau
_LITERAL_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(\s*%)?")
# Tỷ lệ phần trăm trong nguyên văn điều luật: "150%", "0,5 %"
_PERCENT_RE = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*%")
_DATE_RE = re.compile(r"\b\d{1,2}/\d{1,2}/\d{4}\b")
# Khoảng thời gian dùng để tính bình quân ("6 tháng liền kề"): mô tả căn cứ tính, không phải dữ kiện
_WINDOW_RE = re.compile(r"\b\d+\s*tháng\s+(?:liền kề|liền trước|gần nhất|cuối cùng)", re.IGNORECASE)
# "N năm M tháng": mô hình hay gộp thành một biến N + M/12 (hoặc N*12 + M tháng)
_YEAR_MONTH_RE = re.compile(r"\b(\d+)\s*năm\s*(\d+)\s*tháng\b", re.IGNORECASE)
# Cách luật viết tỷ lệ 0,5 mà không dùng dấu %
_HALF_WORDS = ("một nửa", "1/2")


def _close(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-9)


def format_vn(value: float) -> str:
    """Số in cho mô hình đọc, kiểu Việt Nam: 60.000; 0,5."""
    if value == int(value):
        return f"{int(value):,}".replace(",", ".")
    # Decimal(str()) giữ đúng chữ số như Python in ra, "f" không bao giờ ra dạng khoa học (1e-05)
    text = format(Decimal(str(value)), "f").rstrip("0").rstrip(".")
    whole, _, frac = text.partition(".")
    sign = "-" if whole.startswith("-") else ""
    whole = f"{int(whole.lstrip('-')):,}".replace(",", ".")
    return f"{sign}{whole},{frac}" if frac else f"{sign}{whole}"


def expression_literals(expression: str) -> list[tuple[float, bool]]:
    """Các hằng số trong biểu thức, kèm cờ có viết `%` không."""
    return [(float(num), bool(pct)) for num, pct in _LITERAL_RE.findall(expression)]


def question_numbers(question: str) -> list[float]:
    """Số liệu trong câu hỏi: bỏ số hiệu, năm, ngày tháng và khoảng thời gian tính bình quân."""
    return numbers_in(_WINDOW_RE.sub(" ", _DATE_RE.sub(" ", question)))


def unused_question_numbers(question: str, params: CalculateInput) -> list[float]:
    """Số trong câu hỏi mà biểu thức và các biến không dùng tới (so cả dạng phần trăm)."""
    used: list[float] = list(params.variables.values())
    for value, percent in expression_literals(params.expression):
        if percent:
            # `50%` khớp số 0,5 của câu hỏi; `200%` không được che số 2 (số giờ) của câu hỏi (q5-02,
            # buổi đo 01/11: `luong_gio * 200%` bỏ sót "2 giờ" mà không có lời nhắc)
            used += [value, value / 100] if value < 100 else [value]
        else:
            used += [value, value * 100]
    text = _WINDOW_RE.sub(" ", _DATE_RE.sub(" ", question))

    def merged(match: re.Match[str]) -> str:
        years, months = int(match.group(1)), int(match.group(2))
        combined = (years + months / 12, years * 12 + months)
        return " " if any(_close(c, u) for c in combined for u in used) else match.group(0)

    asked = numbers_in(_YEAR_MONTH_RE.sub(merged, text))
    return [n for n in dict.fromkeys(asked) if not any(_close(n, u) for u in used)]


def rates_not_in_passage(params: CalculateInput, passage_text: str) -> list[tuple[float, float]]:
    """Tỷ lệ trong biểu thức (`150%`, hay số thập phân giữa 0 và 1) không có trong đoạn điều luật.

    Trả cặp (hằng số như mô hình viết, giá trị phần trăm). Đoạn ghi "một nửa" hay "1/2" thì 0,5 coi
    như có.
    """
    in_text = [float(n.replace(",", ".")) for n in _PERCENT_RE.findall(passage_text)]
    lowered = passage_text.casefold()
    missing: list[tuple[float, float]] = []
    for value, percent in expression_literals(params.expression):
        if percent:
            rate = value
        elif 0 < value < 1:
            rate = value * 100
        else:
            continue
        if any(_close(rate, r) for r in in_text):
            continue
        if _close(rate, 50) and any(w in lowered for w in _HALF_WORDS):
            continue
        missing.append((value, rate))
    return missing


def calculation_notes(
    question: str, params: CalculateInput, retrieved_text: str | None
) -> list[str]:
    """Lời nhắc cho mô hình sau một lượt `calculate` thành công; rỗng nếu không thấy gì đáng ngờ.

    `retrieved_text` là nguyên văn mọi đoạn đã truy xuất ghép lại, None nếu chưa có đoạn nào (khi đó
    bỏ qua phép soát tỷ lệ).
    """
    notes: list[str] = []
    unused = unused_question_numbers(question, params)
    if unused:
        notes.append(
            "LƯU Ý: câu hỏi có số "
            + ", ".join(format_vn(n) for n in unused)
            + " nhưng phép tính không dùng; nếu đó là dữ kiện của phép tính (số giờ, số năm, mức "
            "lương...) thì gọi lại calculate với biểu thức đủ biến."
        )
    if retrieved_text is not None:
        for value, rate in rates_not_in_passage(params, retrieved_text):
            notes.append(
                f"LƯU Ý: tỷ lệ {format_vn(value)} ({format_vn(rate)}%) không có trong các đoạn đã truy xuất; "
                "lấy tỷ lệ đúng như điều luật viết (0,5% viết là 0.5%), chưa có đoạn chứa tỷ lệ đó "
                "thì tìm nó trước khi tính."
            )
    return notes
