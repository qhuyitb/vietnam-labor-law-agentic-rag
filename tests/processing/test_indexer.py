"""Đánh chỉ mục trên Qdrant in-memory với embedder giả: không Docker, không tải trọng số."""

from __future__ import annotations

import pytest
from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ResponseHandlingException
from tests.retrieval.fakes import FakeEmbedder, corpus, make_chunk

from lawrag.processing.indexer import (
    PayloadMismatchError,
    SyncTooLargeError,
    index_chunks,
    iter_chunks,
    refresh_payloads,
    sync_index,
)
from lawrag.storage import qdrant as qdrant_storage
from lawrag.storage.qdrant import make_client, payload_to_chunk, point_id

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


class RecordingEmbedder(FakeEmbedder):
    """Embedder giả ghi lại các lô nhận được, để kiểm tra thứ tự và số chunk được embedding."""

    def __init__(self) -> None:
        super().__init__()
        self.batches: list[list[str]] = []

    def embed_documents(self, texts):
        self.batches.append(list(texts))
        return super().embed_documents(texts)


def test_chunk_duoc_sap_theo_do_dai_truoc_khi_chia_lo(client: QdrantClient) -> None:
    chunks = corpus()
    embedder = RecordingEmbedder()
    index_chunks(client, COLLECTION, embedder, chunks, batch_size=2)
    seen = [len(text) for batch in embedder.batches for text in batch]
    assert seen == sorted(seen)
    assert client.get_collection(COLLECTION).points_count == len(chunks)


def test_resume_chi_embedding_chunk_chua_co(client: QdrantClient) -> None:
    chunks = corpus()
    index_chunks(client, COLLECTION, FakeEmbedder(), chunks[:2])

    embedder = RecordingEmbedder()
    done = index_chunks(client, COLLECTION, embedder, chunks, batch_size=2, resume=True)
    assert done == len(chunks) - 2
    assert sum(len(b) for b in embedder.batches) == len(chunks) - 2
    assert client.get_collection(COLLECTION).points_count == len(chunks)


def test_resume_va_recreate_khong_di_cung_nhau(client: QdrantClient) -> None:
    with pytest.raises(ValueError):
        index_chunks(client, COLLECTION, FakeEmbedder(), corpus(), recreate=True, resume=True)


def test_payload_only_doi_metadata_giu_nguyen_vector(client: QdrantClient) -> None:
    chunks = corpus()
    index_chunks(client, COLLECTION, FakeEmbedder(), chunks)
    pid = point_id(chunks[0].chunk_id)
    before = client.retrieve(COLLECTION, ids=[pid], with_vectors=True)[0].vector

    updated = [
        c.model_copy(
            update={
                "metadata": c.metadata.model_copy(update={"article_eff_effect": "expired_total"})
            }
        )
        for c in chunks
    ]
    assert refresh_payloads(client, COLLECTION, updated) == len(chunks)

    after = client.retrieve(COLLECTION, ids=[pid], with_payload=True, with_vectors=True)[0]
    assert after.vector == before
    assert payload_to_chunk(after.payload) == updated[0]
    assert client.get_collection(COLLECTION).points_count == len(chunks)


def test_payload_only_tu_choi_khi_chu_embedding_da_doi(client: QdrantClient) -> None:
    """Chữ đổi thì vector cũ sai; phải dừng trước khi ghi bất cứ point nào."""
    chunks = corpus()
    index_chunks(client, COLLECTION, FakeEmbedder(), chunks)
    changed = [chunks[0].model_copy(update={"text": "chữ khác"}), *chunks[1:]]
    first = point_id(chunks[1].chunk_id)
    before = client.retrieve(COLLECTION, ids=[first], with_payload=True)[0].payload

    with pytest.raises(PayloadMismatchError, match="1 chunk đổi chữ"):
        refresh_payloads(client, COLLECTION, changed)
    assert client.retrieve(COLLECTION, ids=[first], with_payload=True)[0].payload == before


def test_payload_only_tu_choi_khi_thieu_hoac_thua_point(client: QdrantClient) -> None:
    chunks = corpus()
    index_chunks(client, COLLECTION, FakeEmbedder(), chunks[:-1])
    with pytest.raises(PayloadMismatchError, match="thiếu 1 point"):
        refresh_payloads(client, COLLECTION, chunks)

    index_chunks(client, COLLECTION, FakeEmbedder(), chunks)
    with pytest.raises(PayloadMismatchError, match="thừa 1 point"):
        refresh_payloads(client, COLLECTION, chunks[:-1])


class FlakyClient:
    """Bọc client thật, `upsert` lỗi mạng `failures` lần đầu như khi tunnel trên 5G chập chờn."""

    def __init__(self, inner: QdrantClient, failures: int) -> None:
        self._inner = inner
        self.failures = failures
        self.upsert_calls = 0

    def upsert(self, **kwargs):
        self.upsert_calls += 1
        if self.failures > 0:
            self.failures -= 1
            raise ResponseHandlingException(TimeoutError("timed out"))
        return self._inner.upsert(**kwargs)

    def __getattr__(self, name):
        return getattr(self._inner, name)


def test_loi_mang_khi_upsert_thi_thu_lai_va_van_nap_du(client: QdrantClient) -> None:
    chunks = corpus()
    flaky = FlakyClient(client, failures=2)
    waits: list[float] = []
    done = index_chunks(flaky, COLLECTION, FakeEmbedder(), chunks, retries=3, sleep=waits.append)
    assert done == len(chunks)
    assert client.get_collection(COLLECTION).points_count == len(chunks)
    assert waits == [5.0, 10.0]


def test_loi_mang_qua_so_lan_thu_thi_dung(client: QdrantClient) -> None:
    flaky = FlakyClient(client, failures=10)
    with pytest.raises(ResponseHandlingException):
        index_chunks(flaky, COLLECTION, FakeEmbedder(), corpus(), retries=2, sleep=lambda _: None)
    assert flaky.upsert_calls == 3


def test_make_client_truyen_timeout_cho_server(monkeypatch: pytest.MonkeyPatch) -> None:
    """Thay QdrantClient bằng đồ giả: tạo client thật sẽ gọi server để kiểm phiên bản."""
    seen: dict = {}
    monkeypatch.setattr(qdrant_storage, "QdrantClient", lambda **kw: seen.update(kw))
    make_client("http://localhost:6333", timeout=90)
    assert seen == {"url": "http://localhost:6333", "timeout": 90}


def test_xoa_point_cu_cua_van_ban_khong_con_trong_chunks(client: QdrantClient) -> None:
    # Vá công thức làm Điều 57 dài quá ngưỡng, tách xuống Khoản: point "57" cũ phải bị xóa
    from lawrag.processing.indexer import delete_stale_points

    old = [make_chunk("9", "56", "Điều 56 cũ"), make_chunk("9", "57", "Điều 57 cũ")]
    other = make_chunk("8", "1", "văn bản khác")
    index_chunks(client, COLLECTION, FakeEmbedder(), [*old, other])
    new = [
        make_chunk("9", "56", "Điều 56 có công thức"),
        make_chunk("9", "57", "Khoản 1", clause="1"),
        make_chunk("9", "57", "Khoản 2", clause="2"),
    ]
    index_chunks(client, COLLECTION, FakeEmbedder(), new)
    removed = delete_stale_points(client, COLLECTION, "9", {c.chunk_id for c in new})
    assert removed == 1
    ids = {p.payload["chunk_id"] for p in client.scroll(COLLECTION, limit=100)[0]}
    assert ids == {"9:56", "9:57:1", "9:57:2", "8:1"}


def _no_model():
    raise AssertionError("không được nạp mô hình khi không có chunk nào phải embedding")


def test_sync_chi_embedding_chunk_moi_hoac_doi_chu_va_xoa_point_thua(client: QdrantClient) -> None:
    chunks = corpus()
    gone = make_chunk("8", "1", "văn bản đã bỏ khỏi kho")
    index_chunks(client, COLLECTION, FakeEmbedder(), [*chunks[:-1], gone])
    unchanged = point_id(chunks[1].chunk_id)
    before = client.retrieve(COLLECTION, ids=[unchanged], with_vectors=True)[0].vector

    current = [chunks[0].model_copy(update={"text": "Điều 98 sửa đổi"}), *chunks[1:]]
    embedder = RecordingEmbedder()
    result = sync_index(client, COLLECTION, current, lambda: embedder)

    assert sorted(t for b in embedder.batches for t in b) == sorted(
        [current[0].embedding_text, current[-1].embedding_text]
    )
    assert (result.embedded, result.deleted, result.payloads) == (2, 1, len(current))
    assert client.get_collection(COLLECTION).points_count == len(current)
    assert client.retrieve(COLLECTION, ids=[unchanged], with_vectors=True)[0].vector == before
    # Sau sync, chỉ ghi payload phải khớp hoàn toàn
    assert refresh_payloads(client, COLLECTION, current) == len(current)


def test_sync_chi_doi_metadata_thi_khong_nap_mo_hinh(client: QdrantClient) -> None:
    chunks = corpus()
    index_chunks(client, COLLECTION, FakeEmbedder(), chunks)
    updated = [
        c.model_copy(
            update={
                "metadata": c.metadata.model_copy(update={"article_eff_effect": "expired_total"})
            }
        )
        for c in chunks
    ]
    result = sync_index(client, COLLECTION, updated, _no_model)
    assert (result.embedded, result.deleted) == (0, 0)
    stored = client.retrieve(COLLECTION, ids=[point_id(chunks[0].chunk_id)], with_payload=True)
    assert payload_to_chunk(stored[0].payload) == updated[0]


def test_sync_qua_nguong_thi_dung_truoc_khi_ghi(client: QdrantClient) -> None:
    """Đổi parser làm hàng nghìn chunk đổi chữ: để GPU làm, collection giữ nguyên."""
    chunks = corpus()
    index_chunks(client, COLLECTION, FakeEmbedder(), chunks[:1])
    first = point_id(chunks[0].chunk_id)
    before = client.retrieve(COLLECTION, ids=[first], with_payload=True)[0].payload

    with pytest.raises(SyncTooLargeError, match=f"cần embedding {len(chunks) - 1} chunk"):
        sync_index(client, COLLECTION, chunks, _no_model, max_embed=len(chunks) - 2)
    assert client.get_collection(COLLECTION).points_count == 1
    assert client.retrieve(COLLECTION, ids=[first], with_payload=True)[0].payload == before
