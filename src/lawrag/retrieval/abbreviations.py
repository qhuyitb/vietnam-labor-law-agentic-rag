"""Khai triển từ viết tắt trong lĩnh vực lao động khi chuẩn hóa truy vấn.

Người dùng gõ tắt rất nhiều: "đóng BHXH bao nhiêu năm thì được hưởng lương hưu", trong khi văn
bản luôn viết đầy đủ "bảo hiểm xã hội". Tìm theo ngữ nghĩa có thể vượt qua, nhưng BM25 thì chắc
chắn trượt. Vì vậy truy vấn được **nối thêm** dạng đầy đủ thay vì thay thế: giữ cả hai để khớp
được cả văn bản viết tắt lẫn văn bản viết đầy đủ.

Bảng này là dữ liệu tĩnh, có chủ đích. Không sinh tự động, không đoán: một từ viết tắt bị khai
triển sai sẽ kéo truy vấn sang lĩnh vực khác.
"""

from __future__ import annotations

import re

# Viết tắt -> dạng đầy đủ. Chỉ những từ thực sự phổ biến trong câu hỏi về lao động.
ABBREVIATIONS: dict[str, str] = {
    "BHXH": "bảo hiểm xã hội",
    "BHYT": "bảo hiểm y tế",
    "BHTN": "bảo hiểm thất nghiệp",
    "BHTNLĐ": "bảo hiểm tai nạn lao động",
    "TNLĐ": "tai nạn lao động",
    "BNN": "bệnh nghề nghiệp",
    "NLĐ": "người lao động",
    "NSDLĐ": "người sử dụng lao động",
    "HĐLĐ": "hợp đồng lao động",
    "HĐTV": "hợp đồng thử việc",
    "TƯLĐTT": "thỏa ước lao động tập thể",
    "NQLĐ": "nội quy lao động",
    "ATVSLĐ": "an toàn vệ sinh lao động",
    "ATLĐ": "an toàn lao động",
    "VSLĐ": "vệ sinh lao động",
    "LTT": "lương tối thiểu",
    "LTTV": "lương tối thiểu vùng",
    "TCTV": "trợ cấp thôi việc",
    "TCMVL": "trợ cấp mất việc làm",
    "BLLĐ": "Bộ luật Lao động",
    "BLDS": "Bộ luật Dân sự",
    "NĐ": "nghị định",
    "TT": "thông tư",
    "QĐ": "quyết định",
    "NQ": "nghị quyết",
    "TTLT": "thông tư liên tịch",
    "VBHN": "văn bản hợp nhất",
    "QPPL": "quy phạm pháp luật",
    "BLĐTBXH": "Bộ Lao động - Thương binh và Xã hội",
    "UBND": "Ủy ban nhân dân",
    "CĐCS": "công đoàn cơ sở",
    "KPCĐ": "kinh phí công đoàn",
    "NLĐNN": "người lao động nước ngoài",
}

# Chỉ khớp từ viết tắt đứng riêng, không khớp khi nằm giữa chữ khác.
_PATTERN = re.compile(
    r"(?<![0-9A-Za-zÀ-ỹ])("
    + "|".join(sorted(ABBREVIATIONS, key=len, reverse=True))
    + r")(?![0-9A-Za-zÀ-ỹ])"
)


def find_abbreviations(text: str) -> list[str]:
    """Các từ viết tắt xuất hiện trong văn bản, giữ thứ tự, không lặp."""
    out: list[str] = []
    for match in _PATTERN.finditer(text or ""):
        token = match.group(1)
        if token not in out:
            out.append(token)
    return out


def expand_query(text: str) -> str:
    """Nối thêm dạng đầy đủ vào cuối truy vấn, giữ nguyên phần người dùng gõ.

    Ví dụ: "đóng BHXH bao lâu" -> "đóng BHXH bao lâu (bảo hiểm xã hội)".
    """
    found = find_abbreviations(text)
    if not found:
        return text
    expansions = [ABBREVIATIONS[token] for token in found]
    return f"{text} ({', '.join(expansions)})"
