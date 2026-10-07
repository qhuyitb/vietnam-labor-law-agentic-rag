"""Đọc tham chiếu văn bản mà người dùng hoặc Agent đưa vào tool: số hiệu, số Điều, số Khoản.

Một `ref` có thể là id nội bộ ("139264", "139264:25", "139264:25:2") hoặc chữ người dùng gõ
("Điều 25 khoản 2 Bộ luật Lao động 45/2019/QH14", "Nghị định 145/2020"). Module này chỉ tách chữ,
không tra cơ sở dữ liệu; việc tra nằm ở từng tool.

Số hiệu được chuẩn hóa trước khi so, vì nguồn và người dùng viết lệch nhau: "Ð" (U+00D0) thay "Đ",
dấu cách thừa ("73/2008/TT- BTC"), gạch ngang dài "–", và người gõ không dấu ("145/2020/ND-CP") hoặc
chữ thường ("145/2020/nđ-cp"). Hai bên cùng đi qua `normalize_doc_num` nên khớp được mà không phải
sửa dữ liệu gốc.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from lawrag.retrieval.keyword import DOC_NUM_RE

# Số hiệu như `DOC_NUM_RE` nhưng nhận cả chữ thường: người dùng và LLM hay gõ "145/2020/nđ-cp"
DOC_NUM_ANYCASE_RE = re.compile(DOC_NUM_RE.pattern, re.IGNORECASE)
# Điều đánh số Ả Rập ("35", "35a") hoặc La Mã ở văn bản cũ chia mục ("II"); chữ "Điều" không phân
# biệt hoa thường ("ĐIỀU 25") và nhận cả gõ không dấu ("dieu 25 khoan 2"), còn số La Mã vẫn phải
# viết hoa để "điều chỉnh" không bị bắt nhầm
ARTICLE_RE = re.compile(r"(?i:[đd]i[ềe]u)\s+(\d{1,4}[a-z]?|[IVXLC]{1,6})\b")
CLAUSE_RE = re.compile(r"(?i:kho[ảa]n)\s+(\d{1,3}[a-z]?)\b")

# Viết tắt hay gặp trong câu hỏi lao động, bung ra đúng phần đầu tên văn bản trong kho ("Bộ Luật lao
# động số 45/2019/QH14") để đi tiếp đường tra theo tên. Khóa so theo dạng không dấu, chữ hoa, nên
# "BLLĐ", "blld" đều khớp. Chỉ thay cả từ.
ABBREVIATIONS = {
    "BLLD": "Bộ luật Lao động",
    "BLTTDS": "Bộ luật Tố tụng dân sự",
    "BHXH": "Bảo hiểm xã hội",
    "BHYT": "Bảo hiểm y tế",
    "BHTN": "Bảo hiểm thất nghiệp",
    "ATVSLD": "An toàn, vệ sinh lao động",
    "NLDVN": "Người lao động Việt Nam",
    "ND": "Nghị định",
    "TT": "Thông tư",
    "TTLT": "Thông tư liên tịch",
    "QD": "Quyết định",
}
_ABBREVIATION_RE = re.compile(r"(?<![\w/-])([A-Za-zĐđ]{2,8})(?![\w/-])")
# Số hiệu thiếu ký hiệu: "Nghị định 145/2020" — chỉ đủ để gợi ý, không đủ để khớp chắc. Cũng là
# tiền tố để lùi về khi số hiệu đủ không khớp văn bản nào ("145/2020/NĐ" gõ thiếu "-CP")
PARTIAL_DOC_NUM_RE = re.compile(r"(?<![\w/])(\d{1,4}/\d{4})(?![\w/])")
# id nội bộ: doc_id hoặc article_id/clause_id dạng "139264:25:2", "159189:pl1:3", "34095:5@12"
INTERNAL_ID_RE = re.compile(r"^\s*([0-9a-fA-F-]{3,40})((?::[\w@~]+)*)\s*$")


def normalize_doc_num(value: str) -> str:
    """Dạng so khớp của số hiệu: NFC, chữ hoa, Đ/Ð→D, gạch dài→gạch, bỏ mọi dấu cách.

    Chỉ dùng để so; số hiệu hiển thị vẫn lấy nguyên từ cơ sở dữ liệu.
    """
    text = unicodedata.normalize("NFC", value or "").upper()
    text = text.replace("Đ", "D").replace("Ð", "D").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", "", text)


def doc_num_prefix(doc_num: str) -> str:
    """Phần "số/năm" của số hiệu đủ: "145/2020/NĐ-CP" → "145/2020"."""
    return "/".join(doc_num.split("/")[:2])


def expand_abbreviations(text: str) -> str:
    """Bung viết tắt trong `ABBREVIATIONS` ("Điều 25 BLLĐ" → "Điều 25 Bộ luật Lao động")."""

    def expand(match: re.Match[str]) -> str:
        key = match.group(1).upper().replace("Đ", "D")
        return ABBREVIATIONS.get(key, match.group(1))

    return _ABBREVIATION_RE.sub(expand, unicodedata.normalize("NFC", text or ""))


@dataclass(frozen=True)
class ParsedRef:
    """Một tham chiếu đã tách. Có `internal_id` thì bỏ qua các trường còn lại."""

    internal_id: str | None = None
    doc_num: str | None = None
    partial_doc_num: str | None = None
    article: str | None = None
    clause: str | None = None


def parse_ref(ref: str) -> ParsedRef:
    """Tách một `ref`. Ưu tiên id nội bộ, sau đó số hiệu đầy đủ, cuối cùng số hiệu thiếu ký hiệu."""
    ref = unicodedata.normalize("NFC", ref or "").strip()
    if INTERNAL_ID_RE.match(ref) and "/" not in ref:
        return ParsedRef(internal_id=ref)
    doc_nums = DOC_NUM_ANYCASE_RE.findall(ref)
    article = ARTICLE_RE.search(ref)
    clause = CLAUSE_RE.search(ref)
    partial = PARTIAL_DOC_NUM_RE.search(ref) if not doc_nums else None
    return ParsedRef(
        doc_num=doc_nums[0] if doc_nums else None,
        partial_doc_num=partial.group(1) if partial else None,
        article=article.group(1) if article else None,
        clause=clause.group(1) if clause else None,
    )
