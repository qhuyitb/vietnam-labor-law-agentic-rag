"""Lọc metadata trước khi rerank: hiệu lực, loại văn bản, văn bản cụ thể, lĩnh vực, cấp chunk.

Cùng một bộ lọc có hai dạng: `matches()` là vị từ thuần trên `ChunkMetadata` để dùng trong test
và để lọc lại danh sách đã có trong bộ nhớ; `to_qdrant()` dịch sang `models.Filter` để Qdrant lọc
ngay lúc tìm. Hai dạng phải cho cùng kết quả, test `test_filters.py` kiểm điều đó.

Quy tắc hiệu lực mặc định, là lý do `processing/` phải gắn hiệu lực cấp Điều vào chunk:

- Chunk có `article_eff_effect` riêng thì nó chỉ được làm chunk **chết thêm**: Điều bị bãi bỏ
  trong một văn bản còn hiệu lực phải bị loại; Điều còn sống trong một văn bản "hết hiệu lực một
  phần" được giữ (vì văn bản đó vẫn tính là còn dùng được). Hiệu lực cấp Điều không làm sống lại
  văn bản đã chết: Điều "hết hiệu lực một phần" (chết một Điểm, hoặc mã chưa kiểm chứng) trong
  văn bản hết hiệu lực toàn bộ vẫn bị loại.
- Chunk không có hiệu lực riêng thì theo văn bản, và văn bản **hết hiệu lực một phần vẫn tính là
  còn dùng được**: phần lớn Điều của nó vẫn sống, chỉ vài Điều đã bị sửa, mà những Điều đó đã
  mang `article_eff_effect` riêng rồi.
- Văn bản đã bị thay thế (`superseded_by_doc_id`, cạnh mã 12 tới văn bản đang có hiệu lực trong
  kho) bị loại dù nguồn vẫn ghi "còn hiệu lực": nguồn hay quên cập nhật văn bản cũ.
- Văn bản hết hiệu lực toàn bộ, chưa có hiệu lực, hoặc mã lạ (không suy ra được `eff_effect`)
  đều bị loại khi lọc mặc định. Câu hỏi nhóm 3 về hiệu lực theo thời điểm thì dùng
  `validity="all"` rồi để node `filter_validity` phân xử.
"""

from __future__ import annotations

from datetime import date
from typing import Literal, Protocol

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


class HasEffect(Protocol):
    """Thứ mang hiệu lực hai cấp: `ChunkMetadata` hoặc `Passage` của tool."""

    @property
    def eff_effect(self) -> str | None: ...

    @property
    def article_eff_effect(self) -> str | None: ...


def effective_status(meta: HasEffect) -> str | None:
    """Hiệu lực áp dụng cho chunk này: văn bản đã chết thì theo văn bản, không thì cấp Điều nếu có.

    Nhận cả `ChunkMetadata` lẫn `Passage`, để `filter_validity` dùng đúng quy tắc của bộ lọc."""
    if meta.eff_effect not in LIVE_EFFECTS:
        return meta.eff_effect
    return meta.article_eff_effect or meta.eff_effect


def is_live(meta: ChunkMetadata) -> bool:
    """Điều khoản này còn dùng được không, theo quy tắc ở docstring module."""
    if meta.superseded_by_doc_id:
        return False
    return meta.eff_effect in LIVE_EFFECTS and (
        meta.article_eff_effect is None or meta.article_eff_effect in LIVE_EFFECTS
    )


def valid_on(eff_from: date | None, eff_to: date | None, as_of: date) -> bool:
    """Văn bản có hiệu lực vào ngày `as_of`: `eff_from <= as_of < eff_to`; ngày rỗng coi là mở.

    `eff_to` là ngày văn bản hết hiệu lực, nên văn bản hết đúng ngày hỏi thì không còn áp dụng ngày đó.
    """
    if eff_from is not None and eff_from > as_of:
        return False
    if eff_to is not None and eff_to <= as_of:
        return False
    return True


def matches(
    meta: ChunkMetadata, filters: RetrievalFilters, level: ChunkLevel | None = None
) -> bool:
    """Vị từ thuần. `level` truyền riêng vì nó là trường của Chunk chứ không phải ChunkMetadata."""
    if filters.validity == "in_force" and not is_live(meta):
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
    """Dịch is_live() sang Qdrant: văn bản còn sống, và cấp Điều hoặc trống hoặc còn sống."""
    return models.Filter(
        must=[
            _match_any("eff_effect", list(LIVE_EFFECTS)),
            models.Filter(
                should=[
                    models.IsNullCondition(is_null=models.PayloadField(key="article_eff_effect")),
                    _match_any("article_eff_effect", list(LIVE_EFFECTS)),
                ]
            ),
        ]
    )


def to_qdrant(filters: RetrievalFilters) -> models.Filter | None:
    """Dịch bộ lọc sang Filter của Qdrant. Trả None khi không có điều kiện nào."""
    must: list[models.Condition] = []
    if filters.validity == "in_force":
        must.append(_live_condition())
        # Payload cũ chưa có khóa này cũng tính là trống, nên không cần nạp lại mới lọc được.
        must.append(
            models.IsEmptyCondition(is_empty=models.PayloadField(key="superseded_by_doc_id"))
        )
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
