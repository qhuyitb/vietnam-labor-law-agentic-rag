"""Frozen code tables for the vbpl.vn gateway.

Sources: docs/notes/vbpl-survey.md sections 4 and 5. The gateway returns bare codes with no
labels; these tables were verified by hand against the vbpl.vn UI (by the graphrag-legal-thesis
project, 2026-08/09). Unknown codes must fail loudly: a silently mislabeled edge ("bãi bỏ" read as
"sửa đổi") corrupts validity inference downstream.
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
    """A code not present in the frozen tables. Stop and add it after verifying on the UI."""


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

# Relations that change whether, or from when, a provision is in force.
VALIDITY_CODES: frozenset[int] = frozenset({1, 5, 6, 10, 11, 12})
# "Văn bản được quy định chi tiết, hướng dẫn thi hành": inbound on a law = its decrees/circulars.
GUIDANCE_CODE: int = 9
# Consolidated documents: derived, mostly without text on the gateway.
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

# history[].content also carries date markers.
HISTORY_DATE_CODES: dict[str, str] = {
    "DATE_BH": "issued",
    "DATE_HL": "effective_from",
    "DATE_HHL": "effective_to",
}

# Suffixed partial codes (HHL1P1..HHL1P4) have an unresolved digit; only the prefix is trusted.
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
    """Resolve an effStatus code, mapping suffixed partial codes onto their verified prefix."""
    if code in EFF_STATUSES:
        return EFF_STATUSES[code]
    for prefix in _SUFFIXED_PREFIXES:
        if code.startswith(prefix) and code[len(prefix) :].isdigit():
            return EFF_STATUSES[prefix]
    raise UnknownCodeError(f"effStatus {code!r} not in frozen table")
