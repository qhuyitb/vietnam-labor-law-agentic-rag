"""Chuẩn hóa cạnh quan hệ văn bản từ `data/raw/edges.jsonl` thành bảng tra cứu được hai chiều.

Quy ước hướng: **văn bản tác động luôn là `source`**. Cạnh chiều vào lấy từ `/diagram` đã được
`vbpl/discover.py` lật về đúng hướng này rồi, nên ở đây chỉ còn khử trùng và gắn nhãn.

Nhãn và nhóm tra từ `vbpl/vocab.py`, không tự đặt. Gặp mã lạ thì dừng, vì một cạnh bị đọc nhầm
"bãi bỏ" thành "sửa đổi" sẽ làm sai toàn bộ suy luận hiệu lực phía sau.

Đầu ra là nguồn dữ liệu của tool `get_related_documents`.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from lawrag.processing.validity_overrides import is_false_replacement_edge
from lawrag.vbpl.vocab import reference_type

JsonDict = dict[str, Any]


@dataclass(frozen=True)
class Relation:
    source_doc_id: str
    target_doc_id: str
    reference_type: int
    label_vi: str
    group: str
    seen_on_doc_id: str | None = None

    def as_row(self) -> JsonDict:
        return {
            "source_doc_id": self.source_doc_id,
            "target_doc_id": self.target_doc_id,
            "reference_type": self.reference_type,
            "label_vi": self.label_vi,
            "group": self.group,
            "seen_on_doc_id": self.seen_on_doc_id,
        }


def build_relations(edges: Iterable[JsonDict]) -> list[Relation]:
    """Khử trùng và gắn nhãn cho danh sách cạnh thô. Bỏ cạnh tự trỏ vào chính nó."""
    seen: dict[tuple[str, str, int], Relation] = {}
    for edge in edges:
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        if not source or not target or source == target:
            continue
        info = reference_type(edge.get("code"))  # ném UnknownCodeError nếu mã lạ
        if is_false_replacement_edge(source, target, info.code):
            continue  # ngoại lệ đã đối chiếu văn bản: Luật 74 chỉ thay Luật Việc làm 38
        key = (source, target, info.code)
        if key in seen:
            continue
        seen[key] = Relation(
            source_doc_id=source,
            target_doc_id=target,
            reference_type=info.code,
            label_vi=info.label_vi,
            group=info.group,
            seen_on_doc_id=str(edge["seen_on"]) if edge.get("seen_on") else None,
        )
    return sorted(seen.values(), key=lambda r: (r.source_doc_id, r.target_doc_id, r.reference_type))


def incoming(
    relations: Iterable[Relation], doc_id: str, codes: set[int] | None = None
) -> list[Relation]:
    """Các văn bản tác động LÊN `doc_id` (ai sửa, ai bãi bỏ, ai thay thế tôi)."""
    return [
        r
        for r in relations
        if r.target_doc_id == doc_id and (codes is None or r.reference_type in codes)
    ]


def outgoing(
    relations: Iterable[Relation], doc_id: str, codes: set[int] | None = None
) -> list[Relation]:
    """Các văn bản mà `doc_id` tác động lên."""
    return [
        r
        for r in relations
        if r.source_doc_id == doc_id and (codes is None or r.reference_type in codes)
    ]
