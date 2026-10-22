"""Chuẩn hóa và nhận diện số hiệu văn bản dùng chung giữa các package."""

from __future__ import annotations

import re
import unicodedata

# 45/2019/QH14, 145/2020/NĐ-CP, 34/2012/QĐ-TTg, 34/2005/TTLT/BLĐTBXH-BTC-BKHĐT.
# Ký hiệu có thể chứa chữ, số, &, dấu gạch hoặc dấu gạch chéo; nhận cả Đ và Ð.
_SYMBOL = r"[A-ZĐÐ][A-Za-zĐđÐ0-9&]*"
DOC_NUM_RE = re.compile(rf"(?<![\w/])(\d{{1,4}}/\d{{4}}/{_SYMBOL}(?:[-/–]{_SYMBOL})*)(?![\w-])")
DOC_NUM_ANYCASE_RE = re.compile(DOC_NUM_RE.pattern, re.IGNORECASE)
DOC_NUM_PREFIX_RE = re.compile(r"(?<![\w/])(\d{1,4}/\d{4})(?![\w/])")


def normalize_doc_num(value: str) -> str:
    """Chuẩn hóa số hiệu để so khớp, không thay đổi số hiệu hiển thị."""
    text = unicodedata.normalize("NFC", value or "").upper()
    text = text.replace("Đ", "D").replace("Ð", "D").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", "", text)


VBPL_DOCUMENT_URL = "https://vbpl.vn/van-ban/chi-tiet/x--{doc_id}"
