"""Tách thời điểm áp dụng (`as_of`) từ câu hỏi bằng quy tắc tất định.

Dùng ở node `intake` (regex là nguồn chính, LLM chỉ điền khi regex không thấy). Thứ tự ưu tiên:
ngày đầy đủ > tháng/năm > năm. "năm yyyy" chỉ tính khi đứng đầu câu hoặc sau "vào/trong/tới/đến/từ", để không nhầm tên văn bản ("Bộ luật Lao động năm
2019", "Luật Bảo hiểm xã hội năm 2014"). Ngày không hợp lệ (31/02) bị bỏ qua.

Ngày không phải thời điểm áp dụng thì bỏ qua và xét tiếp ngày sau: ngày đứng ngay sau số hiệu văn
bản hoặc sau "ban hành", "ký" (ngày ban hành), sau "sinh" (ngày sinh), sau "vào làm" (ngày bắt đầu
làm việc), và ngày "từ ..." mà phía sau có "đến nay"/"tới nay" (một khoảng thời gian, không phải một
thời điểm).
"""

from __future__ import annotations

import re
from datetime import date
from typing import Literal

Precision = Literal["day", "month", "year"]

_SEP = r"\s*[/.\-]\s*"
_FULL_DATE = re.compile(rf"(?i)\bngày\s+(\d{{1,2}}){_SEP}(\d{{1,2}}){_SEP}(\d{{4}})(?!\d)")
_WORDY_DATE = re.compile(r"(?i)\bngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})(?!\d)")
_MONTH = re.compile(r"(?i)\btháng\s+(\d{1,2})\s*(?:/|năm)\s*(\d{4})(?!\d)")
_YEAR = re.compile(r"(?i)(?:^\s*|\b(?:vào|trong|tới|đến|từ)\s+)năm\s+(\d{4})(?!\d)")

# Khoảng chữ ngay trước ngày được xét để nhận ra ngày không phải thời điểm áp dụng
_LOOKBEHIND = 25
_EXCLUDED_CUE = re.compile(
    r"(?i)(?:\d+/\d{4}/[A-ZĐ\-]+|\bban\s+hành|\bký|(?<!phát\s)\bsinh(?:\s+vào)?|\bvào\s+làm)\s*$"
)
# Phần chữ chỉ ngày/tháng/"năm" đứng ngay trước một năm, bỏ đi trước khi xét dấu hiệu loại trừ
_DATE_PREFIX = re.compile(
    rf"(?i)(?:\bngày\s+\d{{1,2}}{_SEP}\d{{1,2}}{_SEP}"
    r"|\bngày\s+\d{1,2}\s+tháng\s+\d{1,2}\s+năm\s*"
    r"|\btháng\s+\d{1,2}\s*(?:/|năm)\s*|\bnăm\s*)$"
)
_FROM_CUE = re.compile(r"(?i)\btừ\s*$")
_UNTIL_NOW = re.compile(r"(?i)\b(?:đến|tới)\s+nay\b")


def _make(year: str, month: str = "1", day: str = "1") -> date | None:
    try:
        return date(int(year), int(month), int(day))
    except ValueError:
        return None


def has_excluded_cue(before: str) -> bool:
    """Khoảng chữ ngay trước một ngày cho thấy đó là ngày ban hành, ngày sinh hoặc ngày vào làm."""
    return bool(_EXCLUDED_CUE.search(before[-_LOOKBEHIND:]))


def year_has_excluded_cue(text: str, start: int) -> bool:
    """Năm đứng ở vị trí `start` của `text` là năm ký, năm sinh, năm ban hành hay năm vào làm.

    Bỏ phần "ngày d/m/", "tháng m/", "năm" ngay trước năm rồi xét cùng dấu hiệu như với ngày.
    """
    return has_excluded_cue(_DATE_PREFIX.sub("", text[:start]))


def _excluded(question: str, m: re.Match[str]) -> bool:
    """Ngày này là ngày ban hành, ngày sinh, ngày vào làm hoặc mốc đầu của một khoảng thời gian."""
    before = question[max(0, m.start() - _LOOKBEHIND) : m.start()]
    if has_excluded_cue(before):
        return True
    is_from = bool(_FROM_CUE.search(before)) or m.group(0).lower().lstrip().startswith("từ")
    return is_from and bool(_UNTIL_NOW.search(question, m.end()))


def extract_as_of_detail(question: str) -> tuple[date, Precision] | None:
    """Ngày áp dụng mà câu hỏi nêu kèm độ chính xác (ngày, tháng hay chỉ năm), hoặc None."""
    for pattern in (_FULL_DATE, _WORDY_DATE):
        for m in pattern.finditer(question):
            found = _make(m.group(3), m.group(2), m.group(1))
            if found and not _excluded(question, m):
                return found, "day"
    for m in _MONTH.finditer(question):
        found = _make(m.group(2), m.group(1))
        if found and not _excluded(question, m):
            return found, "month"
    for m in _YEAR.finditer(question):
        found = _make(m.group(1))
        if found and not _excluded(question, m):
            return found, "year"
    return None


def extract_as_of(question: str) -> date | None:
    """Ngày áp dụng mà câu hỏi nêu, hoặc None nếu không nêu."""
    detail = extract_as_of_detail(question)
    return detail[0] if detail else None


def precision_warning(as_of: date, precision: Precision) -> str | None:
    """Cảnh báo đưa vào prompt khi câu hỏi chỉ nêu năm hoặc tháng; ngày đầy đủ thì None."""
    if precision == "year":
        return (
            f"Câu hỏi chỉ nêu năm {as_of.year}; hệ thống áp dụng quy định có hiệu lực ngày "
            f"01/01/{as_of.year}. Nếu quy định thay đổi trong năm, cần nêu ngày cụ thể."
        )
    if precision == "month":
        return (
            f"Câu hỏi chỉ nêu tháng {as_of.month}/{as_of.year}; hệ thống áp dụng quy định có hiệu "
            f"lực ngày 01/{as_of.month:02d}/{as_of.year}."
        )
    return None
