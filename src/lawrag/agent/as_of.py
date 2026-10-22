"""Tách thời điểm áp dụng (`as_of`) từ câu hỏi bằng quy tắc tất định.

Dùng ngay ở graph agentic v0 (node tạm `detect_as_of`); khi có node `intake` (LLM) thì hàm này dùng
để kiểm chéo ngày LLM đọc ra. Thứ tự ưu tiên: ngày đầy đủ > tháng/năm > năm. "năm yyyy" chỉ tính
khi đứng đầu câu hoặc sau "vào/trong/tới/đến/từ", để không nhầm tên văn bản ("Bộ luật Lao động năm
2019", "Luật Bảo hiểm xã hội năm 2014"). Ngày không hợp lệ (31/02) bị bỏ qua.
"""

from __future__ import annotations

import re
from datetime import date

_SEP = r"\s*[/.\-]\s*"
_FULL_DATE = re.compile(rf"(?i)\bngày\s+(\d{{1,2}}){_SEP}(\d{{1,2}}){_SEP}(\d{{4}})(?!\d)")
_WORDY_DATE = re.compile(r"(?i)\bngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})(?!\d)")
_MONTH = re.compile(r"(?i)\btháng\s+(\d{1,2})\s*(?:/|năm)\s*(\d{4})(?!\d)")
_YEAR = re.compile(r"(?i)(?:^\s*|\b(?:vào|trong|tới|đến|từ)\s+)năm\s+(\d{4})(?!\d)")


def _make(year: str, month: str = "1", day: str = "1") -> date | None:
    try:
        return date(int(year), int(month), int(day))
    except ValueError:
        return None


def extract_as_of(question: str) -> date | None:
    """Ngày áp dụng mà câu hỏi nêu, hoặc None nếu không nêu."""
    for pattern in (_FULL_DATE, _WORDY_DATE):
        for m in pattern.finditer(question):
            found = _make(m.group(3), m.group(2), m.group(1))
            if found:
                return found
    for m in _MONTH.finditer(question):
        found = _make(m.group(2), m.group(1))
        if found:
            return found
    for m in _YEAR.finditer(question):
        found = _make(m.group(1))
        if found:
            return found
    return None
