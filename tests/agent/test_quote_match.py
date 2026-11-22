"""So khớp quote (`agent/quote_match.py`): cửa sổ trượt tính cận trên dần cho đúng kết quả của cách
đếm lại `quick_ratio` từng cửa sổ (bộ từ nhỏ để nhiều cửa sổ qua cận trên, chạm cả `_close_match`)."""

from __future__ import annotations

import random
from difflib import SequenceMatcher

from lawrag.agent.quote_match import FUZZY_RATIO, _close_match, _fuzzy_in, quote_in_text

WORDS = (
    "người lao động được hưởng tiền lương làm thêm giờ theo quy định ít nhất bằng 150% đơn giá "
    "ngày thường nghỉ hằng tuần 200% lễ tết 300%"
).split()


def _fuzzy_in_reference(part: str, text: str) -> bool:
    """Bản cũ: đếm lại `quick_ratio` cho từng cửa sổ."""
    window = len(part)
    if window >= len(text):
        return _close_match(part, text)
    bound = SequenceMatcher(None, autojunk=False)
    bound.set_seq2(part)
    for start in range(len(text) - window + 1):
        chunk = text[start : start + window]
        bound.set_seq1(chunk)
        if bound.quick_ratio() >= FUZZY_RATIO and _close_match(part, chunk):
            return True
    return False


def _sentence(rng: random.Random, n: int) -> str:
    return " ".join(rng.choice(WORDS) for _ in range(n))


def test_cua_so_truot_cho_cung_ket_qua_ban_dem_lai() -> None:
    rng = random.Random(0)
    for _ in range(60):
        text = _sentence(rng, rng.randint(20, 80))
        start = rng.randrange(len(text) // 2)
        part = list(text[start : start + rng.randint(40, 120)])
        for _ in range(rng.randint(0, 6)):  # chép lệch vài ký tự
            part[rng.randrange(len(part))] = rng.choice("aăâeêoôơuưy ")
        part = "".join(part)
        assert _fuzzy_in(part, text) == _fuzzy_in_reference(part, text)


def test_chep_lech_chu_thi_khop_lech_so_thi_khong() -> None:
    text = "vào ngày nghỉ hằng tuần, người lao động được trả ít nhất bằng 200% đơn giá tiền lương"
    assert quote_in_text("vào ngày nghỉ hằng tuần, người lao động đươc trả ít nhất bằng 200%", text)
    assert not quote_in_text(
        "vào ngày nghỉ hằng tuần, người lao động được trả ít nhất bằng 300%", text
    )
