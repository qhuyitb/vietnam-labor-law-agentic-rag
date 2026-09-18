"""Đánh chỉ mục trên Qdrant in-memory với embedder giả: không Docker, không tải trọng số."""

from __future__ import annotations

import pytest
from qdrant_client import QdrantClient
from tests.retrieval.fakes import FakeEmbedder, corpus, make_chunk

from lawrag.processing.indexer import index_chunks, iter_chunks
from lawrag.storage.qdrant import payload_to_chunk, point_id

COLLECTION = "test_index"


@pytest.fixture
def client() -> QdrantClient:
    return QdrantClient(":memory:")


def test_nap_du_so_chunk(client: QdrantClient) -> None:
    chunks = corpus()
    assert index_chunks(client, COLLECTION, FakeEmbedder(), chunks, batch_size=2) == len(chunks)
    assert client.get_collection(COLLECTION).points_count == len(chunks)


def test_nap_lai_la_upsert_khong_sinh_ban_trung(client: QdrantClient) -> None:
    """Id point sinh tất định từ chunk_id, nên chạy hai lần vẫn đúng chừng ấy point."""
    chunks = corpus()
    index_chunks(client, COLLECTION, FakeEmbedder(), chunks)
    index_chunks(client, COLLECTION, FakeEmbedder(), chunks)
    assert client.get_collection(COLLECTION).points_count == len(chunks)


def test_payload_dung_lai_duoc_nguyen_chunk(client: QdrantClient) -> None:
    """Payload phải giữ đủ trường để `payload_to_chunk` dựng lại đúng Chunk đã nạp.

    Trường hay bị bỏ sót nhất là `context_string`: mất nó thì `embedding_text` dựng lại sai.
    """
    chunk = make_chunk("139264", "98", "Người lao động làm thêm giờ")
    index_chunks(client, COLLECTION, FakeEmbedder(), [chunk])

    stored = client.retrieve(COLLECTION, ids=[point_id(chunk.chunk_id)], with_payload=True)
    assert payload_to_chunk(stored[0].payload) == chunk


def test_hai_vector_deu_co_mat(client: QdrantClient) -> None:
    chunk = make_chunk("139264", "98", "Người lao động làm thêm giờ")
    index_chunks(client, COLLECTION, FakeEmbedder(), [chunk])

    stored = client.retrieve(COLLECTION, ids=[point_id(chunk.chunk_id)], with_vectors=True)
    vectors = stored[0].vector
    assert len(vectors["dense"]) == 1024
    assert len(vectors["sparse"].indices) > 0


def test_recreate_xoa_sach_collection_cu(client: QdrantClient) -> None:
    index_chunks(client, COLLECTION, FakeEmbedder(), corpus())
    one = [make_chunk("139264", "1", "Điều còn lại duy nhất")]
    index_chunks(client, COLLECTION, FakeEmbedder(), one, recreate=True)
    assert client.get_collection(COLLECTION).points_count == 1


def test_iter_chunks_bo_qua_dong_trong_khi_dem_limit(tmp_path) -> None:
    chunks = corpus()[:3]
    path = tmp_path / "chunks.jsonl"
    path.write_text("\n\n".join(c.model_dump_json() for c in chunks) + "\n\n", encoding="utf-8")

    assert len(list(iter_chunks(path))) == 3
    assert len(list(iter_chunks(path, limit=2))) == 2


def test_lo_cuoi_khong_day_van_duoc_nap(client: QdrantClient) -> None:
    """batch_size không chia hết số chunk: lô lẻ cuối cùng vẫn phải vào collection."""
    chunks = corpus()
    assert len(chunks) % 4 != 0
    index_chunks(client, COLLECTION, FakeEmbedder(), chunks, batch_size=4)
    assert client.get_collection(COLLECTION).points_count == len(chunks)
