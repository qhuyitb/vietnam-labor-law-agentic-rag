"""Ngoại lệ đã duyệt tay cho các lỗi metadata hiệu lực đã biết của VBPL.

Raw từ gateway giữ nguyên. Mỗi ngoại lệ phải hẹp, ghi rõ căn cứ pháp lý, và thêm test hồi quy
khi sửa danh sách này.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

JsonDict = dict[str, Any]

# Điều 54 Luật 74/2025/QH15 làm hết hiệu lực Luật Việc làm 38/2013/QH13 (đã sửa đổi theo
# Luật 41/2024/QH15), không phải toàn bộ Luật BHXH 41/2024/QH15. Gateway ghi sai cả cạnh thay
# thế toàn văn bản lẫn trạng thái hết hiệu lực toàn bộ.
_DOCUMENT_OVERRIDES: dict[str, dict[str, Any]] = {
    "175027": {
        "effStatus": {"code": "CHL", "name": "Còn hiệu lực"},
        "effTo": None,
    }
}

_FALSE_REPLACEMENT_EDGES = {
    ("179273", "175027", 12),
    # Điều 16 khoản 2 NĐ 235/2026/NĐ-CP: chỉ "các quy định liên quan về hợp đồng ... trong đơn vị
    # sự nghiệp công lập quy định tại Nghị định số 111/2022/NĐ-CP" hết hiệu lực; phần về cơ quan
    # hành chính của NĐ 111/2022 vẫn còn. Gateway ghi cạnh thay thế cả văn bản.
    ("ced51c40-7a19-11f1-88f2-57aec1a21e5e", "158651", 12),
}


def override_document_validity(doc: JsonDict) -> JsonDict:
    """Trả bản sao đã áp ngoại lệ hiệu lực cấp văn bản; không sửa `doc` tại chỗ."""
    doc_id = str(doc.get("id") or "")
    override = _DOCUMENT_OVERRIDES.get(doc_id)
    if not override:
        return doc
    corrected = dict(doc)
    for key, value in override.items():
        if key == "effStatus" and isinstance(corrected.get(key), dict):
            status = dict(corrected[key])
            status.pop("id", None)  # UUID của gateway gắn với trạng thái HHL sai
            corrected[key] = {**status, **deepcopy(value)}
        else:
            corrected[key] = deepcopy(value)
    return corrected


def override_corpus_effect(doc_id: str, effect: str | None) -> str | None:
    """Giữ bảng hiệu lực toàn kho (đọc từ manifest) khớp với metadata đã sửa."""
    return "in_force" if str(doc_id) in _DOCUMENT_OVERRIDES else effect


def is_false_replacement_edge(source: str, target: str, code: int) -> bool:
    """Cạnh quan hệ đã đối chiếu là nhập sai, bỏ khi dựng quan hệ."""
    return (str(source), str(target), int(code)) in _FALSE_REPLACEMENT_EDGES


def is_overridden_admin_expiry(doc_id: str, row: JsonDict) -> bool:
    """Chỉ bỏ các dòng Admin ghi hết hiệu lực toàn văn bản của Luật 41/2024."""
    if str(doc_id) != "175027":
        return False
    provisions = row.get("expiryProvisions") or []
    if isinstance(provisions, str):
        provisions = [provisions]
    return (
        row.get("createdBy") == "Admin"
        and (row.get("content") or "").strip() == "HHL"
        and "Toàn bộ văn bản" in provisions
    )
