"""Khai triển từ viết tắt trong lĩnh vực lao động khi chuẩn hóa truy vấn.

Người dùng gõ tắt rất nhiều: "đóng BHXH bao nhiêu năm thì được hưởng lương hưu", trong khi văn
bản luôn viết đầy đủ "bảo hiểm xã hội". Tìm theo ngữ nghĩa có thể vượt qua, nhưng BM25 thì chắc
chắn trượt. Vì vậy truy vấn được **nối thêm** dạng đầy đủ thay vì thay thế: giữ cả hai để khớp
được cả văn bản viết tắt lẫn văn bản viết đầy đủ.

Bảng này là dữ liệu tĩnh, có chủ đích. Không sinh tự động, không đoán: một từ viết tắt bị khai
triển sai sẽ kéo truy vấn sang lĩnh vực khác.

Cùng cơ chế, `SYNONYMS` nối thêm **thuật ngữ luật** cho cách nói đời thường ("đuổi việc" ->
"sa thải", "đơn phương chấm dứt hợp đồng lao động"): người dùng hỏi bằng từ thường ngày, văn bản
dùng thuật ngữ, và nhánh từ khóa chỉ khớp được khi truy vấn có đúng chữ đó. Làm ở đây thì tất
định và không tốn lượt LLM; node `expand_or_rewrite` chỉ phải viết lại bằng LLM khi bảng này không
đủ. Ý này lấy từ đối chiếu ở `docs/notes/related-work-repo-mikeethanh.md`.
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

# Cách nói đời thường -> thuật ngữ trong Bộ luật Lao động và văn bản hướng dẫn. Khóa viết thường,
# khớp không phân biệt hoa thường, cụm dài ưu tiên trước cụm ngắn. Chỉ những cặp chắc chắn cùng
# nghĩa trong ngữ cảnh lao động; "đền bù" trong luật đất đai là chuyện khác, nhưng kho này chỉ có
# văn bản lao động nên không sợ kéo sang lĩnh vực khác.
SYNONYMS: dict[str, tuple[str, ...]] = {
    "đuổi việc": ("sa thải", "đơn phương chấm dứt hợp đồng lao động"),
    "bị đuổi": ("sa thải", "đơn phương chấm dứt hợp đồng lao động"),
    "cho nghỉ việc": ("đơn phương chấm dứt hợp đồng lao động", "chấm dứt hợp đồng lao động"),
    "nghỉ việc": ("chấm dứt hợp đồng lao động", "thôi việc"),
    "xin nghỉ": ("đơn phương chấm dứt hợp đồng lao động", "báo trước"),
    "tiền đền bù": ("bồi thường", "trợ cấp thôi việc", "trợ cấp mất việc làm"),
    "đền bù": ("bồi thường",),
    "tiền nghỉ việc": ("trợ cấp thôi việc", "trợ cấp mất việc làm"),
    "tăng ca": ("làm thêm giờ",),
    "làm ngoài giờ": ("làm thêm giờ",),
    "làm đêm": ("làm việc vào ban đêm",),
    "nghỉ đẻ": ("nghỉ thai sản", "chế độ thai sản"),
    "nghỉ sinh": ("nghỉ thai sản", "chế độ thai sản"),
    "có bầu": ("mang thai", "lao động nữ mang thai"),
    "nghỉ phép": ("nghỉ hằng năm",),
    "phép năm": ("nghỉ hằng năm",),
    "nghỉ lễ": ("nghỉ lễ, tết",),
    "lương tháng 13": ("tiền thưởng",),
    "thưởng tết": ("tiền thưởng",),
    "lương cơ bản": ("mức lương theo công việc hoặc chức danh", "lương tối thiểu"),
    "lương thử việc": ("tiền lương thử việc",),
    "thử việc": ("thử việc", "hợp đồng thử việc"),
    "hợp đồng miệng": ("hợp đồng lao động bằng lời nói",),
    "hợp đồng thời vụ": ("hợp đồng lao động xác định thời hạn",),
    "ký hợp đồng dài hạn": ("hợp đồng lao động không xác định thời hạn",),
    "bị phạt": ("xử lý kỷ luật lao động", "trách nhiệm vật chất"),
    "kỷ luật": ("xử lý kỷ luật lao động",),
    "trừ lương": ("khấu trừ tiền lương",),
    "nợ lương": ("trả lương không đúng hạn", "chậm trả lương"),
    "chậm lương": ("trả lương không đúng hạn",),
    "tai nạn ở công ty": ("tai nạn lao động",),
    "bệnh do nghề": ("bệnh nghề nghiệp",),
    "về hưu": ("nghỉ hưu", "tuổi nghỉ hưu", "lương hưu"),
    "rút bảo hiểm": ("bảo hiểm xã hội một lần", "rút bảo hiểm xã hội một lần"),
    "trợ cấp thất nghiệp": ("trợ cấp thất nghiệp", "bảo hiểm thất nghiệp"),
    "sổ bảo hiểm": ("sổ bảo hiểm xã hội",),
    "người nước ngoài làm việc": ("người lao động nước ngoài", "giấy phép lao động"),
    "lao động trẻ em": ("lao động chưa thành niên",),
    "trẻ vị thành niên": ("lao động chưa thành niên",),
    "giúp việc": ("lao động là người giúp việc gia đình",),
    "công đoàn": ("tổ chức đại diện người lao động tại cơ sở", "công đoàn cơ sở"),
    "đình công": ("đình công", "tranh chấp lao động tập thể"),
    "kiện công ty": ("giải quyết tranh chấp lao động cá nhân", "khởi kiện"),
}

_SYNONYM_PATTERN = re.compile(
    r"(?<![0-9A-Za-zÀ-ỹ])("
    + "|".join(re.escape(k) for k in sorted(SYNONYMS, key=len, reverse=True))
    + r")(?![0-9A-Za-zÀ-ỹ])",
    re.IGNORECASE,
)


def find_synonyms(text: str) -> list[str]:
    """Thuật ngữ luật cần nối thêm cho các cách nói đời thường trong câu, bỏ trùng và bỏ từ đã có."""
    lowered = (text or "").lower()
    out: list[str] = []
    for match in _SYNONYM_PATTERN.finditer(lowered):
        for term in SYNONYMS[match.group(1).lower()]:
            if term not in out and term.lower() not in lowered:
                out.append(term)
    return out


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
    """Nối thêm dạng đầy đủ của từ viết tắt và thuật ngữ luật vào cuối, giữ nguyên phần người gõ.

    Ví dụ: "đóng BHXH bao lâu" -> "đóng BHXH bao lâu (bảo hiểm xã hội)";
    "bị đuổi việc có được đền bù không" -> "... (sa thải, đơn phương chấm dứt hợp đồng lao động, bồi thường)".
    """
    expansions = [ABBREVIATIONS[token] for token in find_abbreviations(text)]
    for term in find_synonyms(text):
        if term not in expansions:
            expansions.append(term)
    if not expansions:
        return text
    return f"{text} ({', '.join(expansions)})"
