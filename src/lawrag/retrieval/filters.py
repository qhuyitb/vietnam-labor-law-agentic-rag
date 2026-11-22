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
  `validity="all"` kèm `as_of`, rồi để node `filter_validity` phân xử phần còn lại.

Lọc theo thời điểm (`as_of`, deviation #61): chỉ lấy văn bản có hiệu lực vào ngày đó, `eff_from <=
as_of < ngày hết`, ngày hết là `eff_to` của nguồn, nguồn để trống thì `eff_to_inferred`; ngày rỗng
là mở, như `valid_on`. Lọc ngay trong truy vấn chứ không sau top k: lọc sau thì văn bản mới cùng chủ
đề chiếm hết top 10 rồi bị loại gần hết (q3-18 ngày 14/04/2020: 9/10 đoạn bị `filter_validity` loại,
95/2013/NĐ-CP không vào top 10; trace Langfuse buổi đo 26/10 tối).
"""

from __future__ import annotations

from datetime import date
from typing import Literal, Protocol, get_args

from pydantic import BaseModel, ConfigDict, Field
from pydantic.json_schema import SkipJsonSchema
from qdrant_client import models

from lawrag.schemas import ChunkLevel, ChunkMetadata

# Mức hiệu lực còn dùng được, ở cả cấp văn bản lẫn cấp Điều.
LIVE_EFFECTS = ("in_force", "expired_partial")

# Mọi `doc_type` có trong kho (đếm trên `chunks.jsonl`). Dùng Literal để giá trị lạ ("law",
# "nghidinh") báo lỗi ngay và hiện đủ giá trị hợp lệ trong JSON schema của tool, thay vì lặng lẽ
# lọc ra 0 đoạn. Đổi kho thì cập nhật cả danh sách này; `tests/retrieval/test_filters.py` so với kho.
DocType = Literal[
    "Luật",
    "Bộ luật",
    "Nghị định",
    "Thông tư",
    "Thông tư liên tịch",
    "Quyết định",
    "Nghị quyết",
    "Nghị quyết liên tịch",
    "Chỉ thị",
    "Pháp lệnh",
    "Lệnh",
]
DOC_TYPES: tuple[str, ...] = get_args(DocType)

# Cấp chunk mà mỗi giá trị `level` của bộ lọc giữ lại. Điều dài được chunker tách xuống Khoản thì
# không có chunk cấp Điều, nên lọc "article" phải giữ cả các Khoản đó, nếu không cả Điều biến mất khỏi
# kết quả: kho có 1.880 Điều như vậy (12.417 chunk, khoảng 38% kho), mô hình đặt `level="article"` ở
# khoảng một nửa lượt tìm kiếm (trace dev 17/11: q5-10 mất NĐ 145/2020 Điều 55, q2-21 mất Điều 8).
LEVEL_MATCHES: dict[str, tuple[ChunkLevel, ...]] = {
    "article": ("article", "clause"),
    "clause": ("clause",),
    "appendix": ("appendix",),
}


class RetrievalFilters(BaseModel):
    """Điều kiện lọc mà tool `search_legal` nhận từ Agent. Mặc định là "còn hiệu lực, lao động"."""

    model_config = ConfigDict(extra="forbid")

    validity: Literal["in_force", "all"] = "in_force"
    doc_types: list[DocType] | None = None
    doc_ids: list[str] | None = None
    doc_nums: list[str] | None = None
    domain: str | None = "labor"
    level: ChunkLevel | None = None
    # Chỉ lấy văn bản có hiệu lực vào ngày này (xem docstring module)
    as_of: date | None = None


# Phần bộ lọc mà mô hình được phép đặt khi gọi tool tìm kiếm.
#
# Không có `domain`: cả kho chỉ có lĩnh vực `labor` nên mô hình thấy tham số này chỉ tạo cơ hội gọi
# sai (`domain: "social_insurance"` lọc ra 0 đoạn). `RetrievalFilters` bên trong vẫn giữ mặc định
# `labor`; `to_retrieval()` chuyển sang đó. `top_k` không nằm trong bộ lọc mà là tham số riêng của
# tool. Giữ ở dạng comment, không phải docstring, vì pydantic đưa docstring vào JSON schema mà mô
# hình đọc.
#
# Không có `doc_types` (deviation #57): buổi đo 26/10, 25/64 lượt có lọc loại văn bản chỉ chọn
# `["Luật","Nghị định"]`, tức tự loại Thông tư dù Thông tư chiếm 51% chunk của kho; q2-38 (đáp án ở
# TT 18/2021) trượt vì thế. Nhắm đúng văn bản đã có `doc_nums` và `get_related_documents`.
# `RetrievalFilters` bên trong vẫn lọc được theo loại văn bản.
class ToolFilters(BaseModel):
    """Bộ lọc kết quả tìm kiếm."""

    model_config = ConfigDict(extra="forbid")

    validity: Literal["in_force", "all"] = Field(
        default="in_force",
        description='"in_force" chỉ lấy điều khoản còn dùng được (mặc định); "all" lấy cả đã hết hiệu lực.',
    )
    doc_ids: list[str] | None = Field(default=None, description="Chỉ lấy các văn bản có id này.")
    doc_nums: list[str] | None = Field(
        default=None, description='Chỉ lấy các văn bản có số hiệu này, ví dụ "145/2020/NĐ-CP".'
    )
    level: ChunkLevel | None = Field(
        default=None, description="Chỉ lấy chunk cấp này (Điều, Khoản hoặc phụ lục)."
    )
    # Thời điểm áp dụng do graph đặt từ câu hỏi (`state["as_of"]`), không nằm trong schema mô hình
    # thấy: mô hình hay viết truy vấn bỏ mất ngày (q3-12), nên không để nó tự điền.
    as_of: SkipJsonSchema[date | None] = None

    def to_retrieval(self) -> RetrievalFilters:
        return RetrievalFilters(**self.model_dump())

    def relaxed(self) -> tuple[ToolFilters, list[str]]:
        """Bộ lọc đã bỏ phần chỉ định văn bản (`doc_nums`, `doc_ids`), kèm mô tả phần đã bỏ; không có
        gì để bỏ thì danh sách mô tả rỗng.

        Dùng khi tìm có chỉ định văn bản mà ra 0 đoạn: mô hình hay đoán số hiệu từ trí nhớ (buổi đo
        25/10, q5-28 lọc `14/2014/QH13` trong khi kho dùng `41/2024/QH15`). Giữ `validity` và
        `level` vì đó không phải phần đoán văn bản.
        """
        dropped = [
            f"{name}={value}" for name in ("doc_nums", "doc_ids") if (value := getattr(self, name))
        ]
        return self.model_copy(update={"doc_nums": None, "doc_ids": None}), dropped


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
    if filters.as_of and not valid_on(
        meta.eff_from, meta.eff_to or meta.eff_to_inferred, filters.as_of
    ):
        return False
    if filters.doc_types and meta.doc_type not in filters.doc_types:
        return False
    if filters.doc_ids and meta.doc_id not in filters.doc_ids:
        return False
    if filters.doc_nums and meta.doc_num not in filters.doc_nums:
        return False
    if filters.domain and meta.domain != filters.domain:
        return False
    if filters.level and level not in LEVEL_MATCHES[filters.level]:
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


def _is_empty(field: str) -> models.IsEmptyCondition:
    """Trường rỗng, null hoặc không có khóa (payload nạp trước khi có trường đó)."""
    return models.IsEmptyCondition(is_empty=models.PayloadField(key=field))


def _date_range(field: str, **bounds: date) -> models.FieldCondition:
    return models.FieldCondition(
        key=field,
        range=models.DatetimeRange(**{k: v.isoformat() for k, v in bounds.items()}),
    )


def _valid_on_condition(as_of: date) -> models.Filter:
    """Dịch `valid_on(eff_from, eff_to or eff_to_inferred, as_of)` sang Qdrant."""
    return models.Filter(
        must=[
            models.Filter(should=[_is_empty("eff_from"), _date_range("eff_from", lte=as_of)]),
            models.Filter(
                should=[
                    _date_range("eff_to", gt=as_of),
                    models.Filter(
                        must=[
                            _is_empty("eff_to"),
                            models.Filter(
                                should=[
                                    _is_empty("eff_to_inferred"),
                                    _date_range("eff_to_inferred", gt=as_of),
                                ]
                            ),
                        ]
                    ),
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
        must.append(_match_any("level", list(LEVEL_MATCHES[filters.level])))
    if filters.as_of:
        must.append(_valid_on_condition(filters.as_of))
    return models.Filter(must=must) if must else None
