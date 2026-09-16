"""Lọc metadata trước khi rerank: hiệu lực, loại văn bản, văn bản cụ thể, lĩnh vực, cấp chunk.

Cùng một bộ lọc có hai dạng: `matches()` là vị từ thuần trên `ChunkMetadata` để dùng trong test
và để lọc lại danh sách đã có trong bộ nhớ; `to_qdrant()` dịch sang `models.Filter` để Qdrant lọc
ngay lúc tìm. Hai dạng phải cho cùng kết quả, test `test_filters.py` kiểm điều đó.

Quy tắc hiệu lực mặc định, là lý do `processing/` phải gắn hiệu lực cấp Điều vào chunk:

- Chunk có `article_eff_effect` riêng thì tin nó: Điều bị bãi bỏ trong một văn bản còn hiệu lực
  phải bị loại; Điều còn sống trong một văn bản "hết hiệu lực một phần" phải được giữ.
- Chunk không có hiệu lực riêng thì theo văn bản, và văn bản **hết hiệu lực một phần vẫn tính là
  còn dùng được**: phần lớn Điều của nó vẫn sống, chỉ vài Điều đã bị sửa, mà những Điều đó đã
  mang `article_eff_effect` riêng rồi.
- Văn bản hết hiệu lực toàn bộ, chưa có hiệu lực, hoặc mã lạ (không suy ra được `eff_effect`)
  đều bị loại khi lọc mặc định. Câu hỏi nhóm 3 về hiệu lực theo thời điểm thì dùng
  `validity="all"` rồi để node `filter_validity` phân xử.

Lọc theo thời điểm (`as_of`): câu hỏi "năm 2018 thì quy định thế nào" cần văn bản **có hiệu lực
vào ngày đó**, không phải văn bản còn hiệu lực hôm nay. Khi đặt `as_of`, quy tắc hiệu lực hiện
hành bị bỏ qua và thay bằng khoảng ngày cấp văn bản: `eff_from` rỗng hoặc ≤ `as_of`, và `eff_to`
rỗng hoặc > `as_of`. Chỉ lọc được ở cấp văn bản: kho không có ngày sửa đổi cho từng Điều, nên
Điều đã bị bãi bỏ sau thời điểm hỏi vẫn được giữ và `filter_validity` gắn cảnh báo. Không lọc
theo ngày thì RAG lấy nhầm bản hiện hành cho câu hỏi về quá khứ gần như mọi lần (xem
`docs/notes/related-work-web-2026-09.md` mục 2).
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict
from qdrant_client import models

from lawrag.schemas import ChunkLevel, ChunkMetadata

# Mức hiệu lực còn dùng được, ở cả cấp văn bản lẫn cấp Điều.
LIVE_EFFECTS = ("in_force", "expired_partial")


class RetrievalFilters(BaseModel):
    """Điều kiện lọc mà tool `search_legal` nhận từ Agent. Mặc định là "còn hiệu lực, lao động"."""

    model_config = ConfigDict(extra="forbid")

    validity: Literal["in_force", "all"] = "in_force"
    doc_types: list[str] | None = None
    doc_ids: list[str] | None = None
    doc_nums: list[str] | None = None
    domain: str | None = "labor"
    level: ChunkLevel | None = None
    as_of: date | None = None


def effective_status(meta: ChunkMetadata) -> str | None:
    """Hiệu lực áp dụng cho chunk này: cấp Điều nếu có, không thì cấp văn bản."""
    return meta.article_eff_effect or meta.eff_effect


def is_live(meta: ChunkMetadata) -> bool:
    """Điều khoản này còn dùng được không, theo quy tắc ở docstring module."""
    return effective_status(meta) in LIVE_EFFECTS


def valid_on(eff_from: date | None, eff_to: date | None, as_of: date) -> bool:
    """Văn bản có hiệu lực vào ngày `as_of` theo khoảng ngày cấp văn bản; ngày rỗng coi là mở."""
    if eff_from is not None and eff_from > as_of:
        return False
    if eff_to is not None and eff_to <= as_of:
        return False
    return True


def matches(
    meta: ChunkMetadata, filters: RetrievalFilters, level: ChunkLevel | None = None
) -> bool:
    """Vị từ thuần. `level` truyền riêng vì nó là trường của Chunk chứ không phải ChunkMetadata."""
    if filters.as_of is not None:
        if not valid_on(meta.eff_from, meta.eff_to, filters.as_of):
            return False
    elif filters.validity == "in_force" and not is_live(meta):
        return False
    if filters.doc_types and meta.doc_type not in filters.doc_types:
        return False
    if filters.doc_ids and meta.doc_id not in filters.doc_ids:
        return False
    if filters.doc_nums and meta.doc_num not in filters.doc_nums:
        return False
    if filters.domain and meta.domain != filters.domain:
        return False
    if filters.level and level != filters.level:
        return False
    return True


def _match_any(field: str, values: list[str]) -> models.FieldCondition:
    return models.FieldCondition(key=field, match=models.MatchAny(any=values))


def _live_condition() -> models.Filter:
    """Dịch is_live() sang Qdrant: hoặc cấp Điều còn sống, hoặc không có cấp Điều và văn bản còn sống."""
    return models.Filter(
        should=[
            _match_any("article_eff_effect", list(LIVE_EFFECTS)),
            models.Filter(
                must=[
                    models.IsNullCondition(is_null=models.PayloadField(key="article_eff_effect")),
                    _match_any("eff_effect", list(LIVE_EFFECTS)),
                ]
            ),
        ]
    )


def _as_of_conditions(as_of: date) -> list[models.Filter]:
    """Dịch valid_on() sang Qdrant; ngày lưu trong payload là chuỗi ISO nên dùng DatetimeRange."""
    day = as_of.isoformat()
    return [
        models.Filter(
            should=[
                models.IsNullCondition(is_null=models.PayloadField(key="eff_from")),
                models.FieldCondition(key="eff_from", range=models.DatetimeRange(lte=day)),
            ]
        ),
        models.Filter(
            should=[
                models.IsNullCondition(is_null=models.PayloadField(key="eff_to")),
                models.FieldCondition(key="eff_to", range=models.DatetimeRange(gt=day)),
            ]
        ),
    ]


def to_qdrant(filters: RetrievalFilters) -> models.Filter | None:
    """Dịch bộ lọc sang Filter của Qdrant. Trả None khi không có điều kiện nào."""
    must: list[models.Condition] = []
    if filters.as_of is not None:
        must.extend(_as_of_conditions(filters.as_of))
    elif filters.validity == "in_force":
        must.append(_live_condition())
    if filters.doc_types:
        must.append(_match_any("doc_type", filters.doc_types))
    if filters.doc_ids:
        must.append(_match_any("doc_id", filters.doc_ids))
    if filters.doc_nums:
        must.append(_match_any("doc_num", filters.doc_nums))
    if filters.domain:
        must.append(
            models.FieldCondition(key="domain", match=models.MatchValue(value=filters.domain))
        )
    if filters.level:
        must.append(
            models.FieldCondition(key="level", match=models.MatchValue(value=filters.level))
        )
    return models.Filter(must=must) if must else None
