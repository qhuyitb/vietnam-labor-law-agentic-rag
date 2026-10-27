"""Chuẩn hóa cạnh quan hệ văn bản từ `data/raw/edges.jsonl` thành bảng tra cứu được hai chiều.

Quy ước hướng: **văn bản tác động luôn là `source`**. Cạnh chiều vào lấy từ `/diagram` đã được
`vbpl/discover.py` lật về đúng hướng này rồi, nên ở đây chỉ còn khử trùng và gắn nhãn.

Nhãn và nhóm tra từ `vbpl/vocab.py`, không tự đặt. Gặp mã lạ thì dừng, vì một cạnh bị đọc nhầm
"bãi bỏ" thành "sửa đổi" sẽ làm sai toàn bộ suy luận hiệu lực phía sau.

Đầu ra là nguồn dữ liệu của tool `get_related_documents`. `external_documents` giữ tên và số hiệu
của văn bản ở đầu cạnh mà kho không nạp, lấy từ `name` trong `/diagram` đã tải lúc discover, để tool
không chỉ trả mỗi id (Agent từng lấy id đó gọi `get_document` rồi `check_source`, q3-06 ngày 26/10).
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from lawrag.docnum import DOC_NUM_RE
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


# Hai khóa của `/diagram`: văn bản tác động lên văn bản đang xét, và văn bản nó tác động lên
DIAGRAM_KEYS = ("documentNamesBySource", "documentNamesByType")


def diagram_names(diagrams: Iterable[JsonDict]) -> dict[str, str]:
    """Tên của mọi văn bản nhắc trong các diagram, theo id; tên đầu tiên gặp được giữ (NFC)."""
    names: dict[str, str] = {}
    for diagram in diagrams:
        for key in DIAGRAM_KEYS:
            for items in (diagram.get(key) or {}).values():
                for item in items or []:
                    if not isinstance(item, dict) or not item.get("id"):
                        continue
                    name = unicodedata.normalize("NFC", str(item.get("name") or "")).strip()
                    if name:
                        names.setdefault(str(item["id"]), name)
    return names


def external_documents(
    relations: Iterable[Relation], names: dict[str, str], corpus_ids: set[str]
) -> list[JsonDict]:
    """Văn bản ở đầu cạnh mà kho không nạp, kèm tên và số hiệu tách từ tên (nếu có dạng số/năm/ký hiệu).

    Văn bản không có tên trong diagram nào thì bỏ: tool vẫn trả id và link như trước.
    """
    ids = {r.source_doc_id for r in relations} | {r.target_doc_id for r in relations}
    rows = []
    for doc_id in sorted(ids - corpus_ids):
        name = names.get(doc_id)
        if not name:
            continue
        match = DOC_NUM_RE.search(name)
        rows.append({"doc_id": doc_id, "name": name, "doc_num": match.group(1) if match else None})
    return rows
