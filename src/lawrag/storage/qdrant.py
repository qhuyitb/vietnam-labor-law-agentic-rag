"""Hình dạng collection Qdrant: một collection giữ cả vector dense lẫn sparse của BGE-M3.

Đặt ở `storage/` chứ không ở `retrieval/` hay `processing/` vì cả hai bên đều cần cùng một hình
dạng: `processing/indexer.py` ghi vào, `retrieval/` đọc ra. Để ở một trong hai package thì
package kia phải import chéo.

Payload của mỗi point là **toàn bộ Chunk làm phẳng**: các trường của `Chunk` và các trường của
`ChunkMetadata` nằm cùng một mức. Làm phẳng để điều kiện lọc viết là `eff_effect` chứ không phải
`metadata.eff_effect`, và để `payload_to_chunk` dựng lại được đúng `Chunk` đã nạp, không cần đọc
lại `chunks.jsonl`.

Id point của Qdrant phải là số nguyên hoặc UUID, còn `chunk_id` của mình là chuỗi dạng
`139264:60:3`. Dùng UUID5 sinh từ `chunk_id` nên cùng một chunk luôn ra cùng một id, nạp lại là
upsert chứ không sinh bản trùng.
"""

from __future__ import annotations

import uuid
from typing import Any

from qdrant_client import QdrantClient, models

from lawrag.schemas import Chunk, ChunkMetadata

JsonDict = dict[str, Any]

DENSE_VECTOR = "dense"
SPARSE_VECTOR = "sparse"
DENSE_DIM = 1024  # số chiều đầu ra của BGE-M3

# Trường payload có index. Năm trường đầu để lọc hiệu lực, loại, lĩnh vực; ba trường sau để
# tool get_document và keyword_search khớp chính xác số hiệu, số Điều và cấp chunk.
PAYLOAD_INDEXES: dict[str, models.PayloadSchemaType] = {
    "doc_id": models.PayloadSchemaType.KEYWORD,
    "eff_effect": models.PayloadSchemaType.KEYWORD,
    "article_eff_effect": models.PayloadSchemaType.KEYWORD,
    "doc_type": models.PayloadSchemaType.KEYWORD,
    "domain": models.PayloadSchemaType.KEYWORD,
    "doc_num": models.PayloadSchemaType.KEYWORD,
    "article_number": models.PayloadSchemaType.KEYWORD,
    "level": models.PayloadSchemaType.KEYWORD,
    # Lọc theo thời điểm áp dụng (RetrievalFilters.as_of)
    "eff_from": models.PayloadSchemaType.DATETIME,
    "eff_to": models.PayloadSchemaType.DATETIME,
}

_METADATA_FIELDS = frozenset(ChunkMetadata.model_fields)
_CHUNK_FIELDS = frozenset(Chunk.model_fields) - {"metadata"}


def make_client(url: str) -> QdrantClient:
    """Client Qdrant. `":memory:"` chạy trong tiến trình, dùng cho test và máy không có Docker."""
    if url == ":memory:":
        return QdrantClient(":memory:")
    return QdrantClient(url=url)


def is_local(client: QdrantClient) -> bool:
    """Client chạy trong tiến trình (`:memory:` hoặc thư mục) chứ không phải server.

    Bản local không hỗ trợ payload index và chỉ cảnh báo chứ không lỗi; biết trước để khỏi gọi.
    `_client` là thuộc tính nội bộ của qdrant-client, chưa có cách hỏi công khai.
    """
    from qdrant_client.local.qdrant_local import QdrantLocal

    return isinstance(getattr(client, "_client", None), QdrantLocal)


def ensure_collection(client: QdrantClient, name: str, *, recreate: bool = False) -> bool:
    """Tạo collection theo đúng hình dạng nếu chưa có. Trả về True nếu vừa tạo mới.

    `recreate=True` xóa collection cũ trước, dùng cho `make reindex`. Không bao giờ xóa ngầm.
    """
    if recreate and client.collection_exists(name):
        client.delete_collection(name)
    if client.collection_exists(name):
        return False
    client.create_collection(
        collection_name=name,
        vectors_config={
            DENSE_VECTOR: models.VectorParams(size=DENSE_DIM, distance=models.Distance.COSINE)
        },
        sparse_vectors_config={
            SPARSE_VECTOR: models.SparseVectorParams(modifier=models.Modifier.IDF)
        },
    )
    if not is_local(client):
        for field, schema in PAYLOAD_INDEXES.items():
            client.create_payload_index(collection_name=name, field_name=field, field_schema=schema)
    return True


def point_id(chunk_id: str) -> str:
    """UUID ổn định từ chunk_id, để upsert là ghi đè đúng point cũ."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))


def chunk_to_payload(chunk: Chunk) -> JsonDict:
    """Làm phẳng Chunk + ChunkMetadata thành một dict, ngày tháng thành chuỗi ISO."""
    data = chunk.model_dump(mode="json")
    metadata = data.pop("metadata")
    return {**data, **metadata}


def payload_to_chunk(payload: JsonDict) -> Chunk:
    """Ngược lại của chunk_to_payload. Bỏ qua khóa lạ để payload thêm trường sau này không vỡ."""
    chunk_part = {k: v for k, v in payload.items() if k in _CHUNK_FIELDS}
    meta_part = {k: v for k, v in payload.items() if k in _METADATA_FIELDS}
    return Chunk(**chunk_part, metadata=ChunkMetadata(**meta_part))


def make_point(
    chunk: Chunk, dense: list[float], sparse_indices: list[int], sparse_values: list[float]
) -> models.PointStruct:
    """Một point Qdrant từ chunk và hai vector của nó."""
    return models.PointStruct(
        id=point_id(chunk.chunk_id),
        vector={
            DENSE_VECTOR: dense,
            SPARSE_VECTOR: models.SparseVector(indices=sparse_indices, values=sparse_values),
        },
        payload=chunk_to_payload(chunk),
    )
