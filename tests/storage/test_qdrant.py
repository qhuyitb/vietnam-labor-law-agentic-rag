from __future__ import annotations

from datetime import date

from qdrant_client import QdrantClient

from lawrag.schemas import Chunk, ChunkMetadata
from lawrag.storage.qdrant import (
    DENSE_DIM,
    PAYLOAD_INDEXES,
    chunk_to_payload,
    ensure_collection,
    is_local,
    make_point,
    payload_to_chunk,
    point_id,
)


def sample_chunk() -> Chunk:
    return Chunk(
        chunk_id="139264:60:3",
        doc_id="139264",
        parent_id="139264:60",
        level="clause",
        position=60,
        text="Nội dung khoản 3",
        context_string="Bộ luật Lao động > Chương VI > Điều 60. Tiền lương",
        metadata=ChunkMetadata(
            doc_id="139264",
            doc_num="45/2019/QH14",
            doc_title="Bộ luật Lao động",
            doc_type="Luật",
            issue_date=date(2019, 11, 20),
            eff_from=date(2021, 1, 1),
            eff_status_code="HHL1P",
            eff_effect="expired_partial",
            article_eff_effect="expired_total",
            repealed_by_doc_id="152668",
            validity_conflict=True,
            article_number="60",
            clause_number="3",
            snapshot_date=date(2026, 9, 15),
        ),
    )


def test_payload_round_trips_including_dates_and_none():
    chunk = sample_chunk()
    payload = chunk_to_payload(chunk)
    assert payload["issue_date"] == "2019-11-20"  # ngày thành chuỗi ISO
    assert payload["article_eff_effect"] == "expired_total"
    assert payload["generated_title"] is None  # None giữ nguyên để is_null của Qdrant bắt được
    assert payload_to_chunk(payload) == chunk


def test_payload_to_chunk_ignores_unknown_keys():
    payload = chunk_to_payload(sample_chunk())
    payload["some_future_field"] = 1
    assert payload_to_chunk(payload).chunk_id == "139264:60:3"


def test_point_id_is_stable_and_distinct():
    assert point_id("139264:60:3") == point_id("139264:60:3")
    assert point_id("139264:60:3") != point_id("139264:60:4")


def test_ensure_collection_creates_once_and_upsert_is_idempotent():
    client = QdrantClient(":memory:")
    assert ensure_collection(client, "c") is True
    assert ensure_collection(client, "c") is False
    info = client.get_collection("c")
    assert info.config.params.vectors["dense"].size == DENSE_DIM
    assert "sparse" in info.config.params.sparse_vectors
    # Bản in-memory không có payload index (qdrant-client chỉ cảnh báo), nên chỉ kiểm danh sách.
    assert is_local(client)
    assert {"doc_id", "eff_effect", "article_eff_effect", "doc_type", "domain"} <= set(
        PAYLOAD_INDEXES
    )

    chunk = sample_chunk()
    point = make_point(chunk, [0.0] * DENSE_DIM, [1, 5], [0.5, 0.2])
    client.upsert(collection_name="c", points=[point])
    client.upsert(collection_name="c", points=[point])
    assert client.count("c").count == 1


def test_recreate_drops_old_points():
    client = QdrantClient(":memory:")
    ensure_collection(client, "c")
    client.upsert(
        collection_name="c",
        points=[make_point(sample_chunk(), [0.0] * DENSE_DIM, [1], [1.0])],
    )
    assert ensure_collection(client, "c", recreate=True) is True
    assert client.count("c").count == 0


class _ServerStub:
    """Giả client Qdrant server: chỉ đủ để kiểm payload index nào được tạo thêm."""

    def __init__(self, existing: set[str]):
        self.created: list[str] = []
        self._existing = existing

    def get_collection(self, name):
        from types import SimpleNamespace

        return SimpleNamespace(payload_schema={f: object() for f in self._existing})

    def create_payload_index(self, collection_name, field_name, field_schema):
        self.created.append(field_name)


def test_missing_payload_indexes_are_added_to_an_existing_collection():
    """Collection tạo trước khi thêm trường (`superseded_by_doc_id`) hoặc khôi phục từ snapshot cũ
    vẫn phải có đủ index, không chỉ collection vừa tạo."""
    from lawrag.storage.qdrant import PAYLOAD_INDEXES, ensure_payload_indexes

    stub = _ServerStub(set(PAYLOAD_INDEXES) - {"superseded_by_doc_id"})
    assert ensure_payload_indexes(stub, "labor_law") == ["superseded_by_doc_id"]
    assert stub.created == ["superseded_by_doc_id"]

    full = _ServerStub(set(PAYLOAD_INDEXES))
    assert ensure_payload_indexes(full, "labor_law") == [] and full.created == []
