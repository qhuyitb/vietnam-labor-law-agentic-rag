"""Bảng mã đóng băng của gateway vbpl.vn.

Nguồn: docs/notes/vbpl-survey.md mục 4 và 5. Gateway chỉ trả về mã trần, không kèm nhãn chữ;
các bảng dưới đây đã được kiểm chứng tay trên giao diện vbpl.vn (dự án graphrag-legal-thesis,
tháng 8-9/2026). Gặp mã lạ thì phải dừng và báo lỗi: một cạnh bị gán nhãn sai (đọc "bãi bỏ"
thành "sửa đổi") sẽ làm sai lệch toàn bộ suy luận hiệu lực ở các bước sau.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ReferenceGroup = Literal["genealogy", "open_citation"]


@dataclass(frozen=True)
class ReferenceType:
    code: int
    label_vi: str
    group: ReferenceGroup


@dataclass(frozen=True)
class EffStatus:
    code: str
    label_vi: str
    effect: str


class UnknownCodeError(ValueError):
    """Mã không có trong bảng đóng băng. Dừng lại, kiểm chứng trên giao diện rồi mới thêm."""


REFERENCE_TYPES: dict[int, ReferenceType] = {
    t.code: t
    for t in (
        ReferenceType(1, "Văn bản bị bãi bỏ", "genealogy"),
        ReferenceType(2, "Văn bản được công bố", "open_citation"),
        ReferenceType(3, "Căn cứ ban hành", "open_citation"),
        ReferenceType(4, "Văn bản được dẫn chiếu", "open_citation"),
        ReferenceType(5, "Văn bản bị đình chỉ thi hành", "genealogy"),
        ReferenceType(6, "Văn bản được đính chính", "genealogy"),
        ReferenceType(7, "Văn bản được hợp nhất", "genealogy"),
        ReferenceType(8, "Văn bản được hướng dẫn áp dụng", "open_citation"),
        ReferenceType(9, "Văn bản được quy định chi tiết, hướng dẫn thi hành", "genealogy"),
        ReferenceType(10, "Văn bản được sửa đổi bổ sung", "genealogy"),
        ReferenceType(11, "Văn bản bị tạm ngưng hiệu lực", "genealogy"),
        ReferenceType(12, "Văn bản được thay thế", "genealogy"),
        ReferenceType(14, "Văn bản được giải thích", "open_citation"),
    )
}

# Nhóm quan hệ làm thay đổi hiệu lực, hoặc thời điểm có hiệu lực, của một quy định.
VALIDITY_CODES: frozenset[int] = frozenset({1, 5, 6, 10, 11, 12})
# Mã 9 ở chiều vào của một luật chính là danh sách nghị định, thông tư hướng dẫn luật đó.
GUIDANCE_CODE: int = 9
# Văn bản hợp nhất: là văn bản phái sinh, phần lớn không có nội dung text trên gateway.
CONSOLIDATION_CODE: int = 7

EFF_STATUSES: dict[str, EffStatus] = {
    s.code: s
    for s in (
        EffStatus("CHL", "Còn hiệu lực", "in_force"),
        EffStatus("HHL", "Hết hiệu lực toàn bộ", "expired_total"),
        EffStatus("HHL1P", "Hết hiệu lực một phần", "expired_partial"),
        EffStatus("TNHL", "Ngưng hiệu lực", "suspended"),
        EffStatus("TNHL1P", "Ngưng hiệu lực một phần", "suspended_partial"),
        EffStatus("CCHL", "Chưa có hiệu lực", "not_yet_in_force"),
        EffStatus("KCPH", "Không còn phù hợp", "obsolete"),
    )
}

# Trường history[].content còn chứa các mốc thời gian, không chỉ trạng thái.
HISTORY_DATE_CODES: dict[str, str] = {
    "DATE_BH": "issued",
    "DATE_HL": "effective_from",
    "DATE_HHL": "effective_to",
}

# Các mã có hậu tố (HHL1P1..HHL1P4) chưa rõ nghĩa chữ số cuối; chỉ tin phần tiền tố.
_SUFFIXED_PREFIXES = ("HHL1P", "TNHL1P")


def reference_type(code: int | str) -> ReferenceType:
    try:
        key = int(code)
    except (TypeError, ValueError) as exc:
        raise UnknownCodeError(f"referenceType not an int: {code!r}") from exc
    try:
        return REFERENCE_TYPES[key]
    except KeyError as exc:
        raise UnknownCodeError(f"referenceType {key} not in frozen table") from exc


def eff_status(code: str) -> EffStatus:
    """Tra mã effStatus, quy các mã có hậu tố về đúng tiền tố đã được kiểm chứng."""
    if code in EFF_STATUSES:
        return EFF_STATUSES[code]
    for prefix in _SUFFIXED_PREFIXES:
        if code.startswith(prefix) and code[len(prefix) :].isdigit():
            return EFF_STATUSES[prefix]
    raise UnknownCodeError(f"effStatus {code!r} not in frozen table")
