"""So khớp quote với nguyên văn, dùng chung cho `nodes/verify_citations` và `calc_table`.

Module lá (chỉ dùng thư viện chuẩn) để hai module trên nhập ở đầu file: trước đây `calc_table` phải
nhập muộn từ `verify_citations` vì vòng generate → calc_table → verify_citations → generate.

Quote nằm trong nguyên văn khi khớp sau chuẩn hóa NFC, chữ thường, gộp khoảng trắng, thống nhất dấu
nháy và gạch ngang; `...` hay `…` trong quote là chỗ lược, các phần phải xuất hiện đúng thứ tự. Phần
dài từ `MIN_FUZZY_CHARS` ký tự được phép lệch nhỏ (khớp ≥ `FUZZY_RATIO` với một cửa sổ cùng độ dài,
trượt từng ký tự) vì mô hình 14B hay chép sai vài chữ, nhưng **không chỗ lệch nào được chạm chữ số**:
lệch một con số ("150%" thành "200%") là sai nghĩa, không phải chép lệch.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from difflib import SequenceMatcher

MIN_FUZZY_CHARS = 40
FUZZY_RATIO = 0.9

_WS_RE = re.compile(r"\s+")
_ELLIPSIS_RE = re.compile(r"\s*(?:\.{3,}|…)\s*")
_PUNCT = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-", "\u00a0": " "})


def normalize_text(text: str) -> str:
    """Dạng so sánh: NFC, chữ thường, dấu nháy và gạch thống nhất, khoảng trắng gộp."""
    text = unicodedata.normalize("NFC", text).translate(_PUNCT).casefold()
    return _WS_RE.sub(" ", text).strip()


def _close_match(part: str, chunk: str) -> bool:
    """`part` gần giống `chunk` (tỉ lệ ≥ `FUZZY_RATIO`) và mọi chỗ lệch đều không chạm chữ số.

    Chép lệch chữ ("đươc", "nữa") thì cho qua; lệch một chữ số ("Khoản 2" thành "Khoản 3", "150%"
    thành "250%") là sai nghĩa nên loại, kể cả khi con số mới tình cờ có ở chỗ khác của đoạn.
    """
    matcher = SequenceMatcher(None, part, chunk, autojunk=False)
    if matcher.ratio() < FUZZY_RATIO:
        return False
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag != "equal" and any(ch.isdigit() for ch in part[i1:i2] + chunk[j1:j2]):
            return False
    return True


def _fuzzy_in(part: str, text: str) -> bool:
    """`part` gần khớp một đoạn liên tục của `text`, theo cửa sổ trượt cùng độ dài.

    Cửa sổ trượt từng ký tự, nên kết quả chỉ phụ thuộc nội dung chứ không phụ thuộc vị trí câu trong
    đoạn: bản cũ trượt bước `len(part) // 8`, cùng một quote (q5-10, bỏ cụm "ngày nghỉ có hưởng
    lương" giữa câu Điều 98) qua trên fixture 533 ký tự mà trượt trên đoạn thật 995 ký tự. Cửa sổ nào
    có cận trên `quick_ratio` dưới `FUZZY_RATIO` thì bỏ qua, không chạy `SequenceMatcher` đầy đủ.

    Cận trên tính dần khi trượt (số ký tự chung theo bội, cộng ký tự vào và trừ ký tự ra), cho đúng
    giá trị `SequenceMatcher.quick_ratio` của từng cửa sổ nhưng không đếm lại cả cửa sổ: một quote bịa
    ~400 ký tự trên 8 đoạn thật (~15k ký tự) từ 0,33 s xuống 0,006 s, kết quả không đổi.
    """
    window = len(part)
    if window >= len(text):
        return _close_match(part, text)
    need = Counter(part)
    have: Counter[str] = Counter()
    common = 0  # số ký tự chung theo bội giữa `part` và cửa sổ hiện tại
    for end, ch in enumerate(text):
        if have[ch] < need[ch]:
            common += 1
        have[ch] += 1
        start = end - window + 1
        if start > 0:
            out = text[start - 1]
            have[out] -= 1
            if have[out] < need[out]:
                common -= 1
        # Cùng công thức với `quick_ratio`: 2·M / (len(a) + len(b))
        if start >= 0 and 2.0 * common / (2 * window) >= FUZZY_RATIO:
            if _close_match(part, text[start : end + 1]):
                return True
    return False


def quote_in_text(quote: str, text: str) -> bool:
    """Quote có nằm trong nguyên văn không; phần lược bằng `...` phải xuất hiện đúng thứ tự."""
    norm_text = normalize_text(text)
    parts = [p for p in _ELLIPSIS_RE.split(normalize_text(quote)) if p.strip(" .,;:")]
    if not parts:
        return False
    pos = 0
    for part in parts:
        part = part.strip(" .,;:")
        found = norm_text.find(part, pos)
        if found >= 0:
            pos = found + len(part)
            continue
        if len(part) < MIN_FUZZY_CHARS or not _fuzzy_in(part, norm_text[pos:]):
            return False
    return True
