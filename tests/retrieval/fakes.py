"""Mô hình giả tất định cho test tầng truy xuất: không tải model, không cần Docker.

FakeEmbedder băm từng từ vào một vị trí trong vector dense 1024 chiều và vào một chỉ số sparse,
nên hai câu chung nhiều từ thì gần nhau. Đủ để test luồng, bộ lọc và cách gộp; không nói gì về
chất lượng truy xuất thật, chuyện đó đo bằng `eval/retrieval_eval.py` với mô hình thật.
"""

from __future__ import annotations

import math
import re
import zlib
from datetime import date

from qdrant_client import QdrantClient

from lawrag.retrieval.embedder import Embedding
from lawrag.schemas import Chunk, ChunkMetadata
from lawrag.storage.qdrant import DENSE_DIM, ensure_collection, make_point

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)
SPARSE_SPACE = 30_000


def tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _slot(token: str, space: int) -> int:
    return zlib.crc32(token.encode("utf-8")) % space


class FakeEmbedder:
    def _embed(self, text: str) -> Embedding:
        dense = [0.0] * DENSE_DIM
        sparse: dict[int, float] = {}
        for tok in tokens(text):
            dense[_slot(tok, DENSE_DIM)] += 1.0
            idx = _slot(tok, SPARSE_SPACE)
            sparse[idx] = sparse.get(idx, 0.0) + 1.0
        norm = math.sqrt(sum(v * v for v in dense)) or 1.0
        items = sorted(sparse.items())
        return Embedding(
            dense=[v / norm for v in dense],
            sparse_indices=[i for i, _ in items],
            sparse_values=[v for _, v in items],
        )

    def embed_documents(self, texts: list[str]) -> list[Embedding]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> Embedding:
        return self._embed(text)


class FakeReranker:
    """Điểm = số từ của câu hỏi xuất hiện trong chunk. Ghi lại lời gọi để test kiểm."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []

    def score(self, query: str, texts: list[str]) -> list[float]:
        self.calls.append((query, len(texts)))
        q = set(tokens(query))
        return [float(len(q & set(tokens(t)))) for t in texts]


def make_chunk(
    doc_id: str,
    article: str,
    text: str,
    *,
    clause: str | None = None,
    doc_num: str | None = None,
    doc_title: str = "Bộ luật Lao động",
    doc_type: str = "Luật",
    eff_effect: str | None = "in_force",
    article_eff_effect: str | None = None,
    domain: str = "labor",
    position: int = 0,
    eff_from: date | None = None,
    eff_to: date | None = None,
) -> Chunk:
    chunk_id = f"{doc_id}:{article}" + (f":{clause}" if clause else "")
    return Chunk(
        chunk_id=chunk_id,
        doc_id=doc_id,
        parent_id=f"{doc_id}:{article}" if clause else None,
        level="clause" if clause else "article",
        position=position,
        text=text,
        context_string=f"{doc_title} > Điều {article}",
        metadata=ChunkMetadata(
            doc_id=doc_id,
            doc_num=doc_num or f"{doc_id}/2019/QH14",
            doc_title=doc_title,
            doc_type=doc_type,
            eff_effect=eff_effect,
            article_eff_effect=article_eff_effect,
            article_number=article,
            clause_number=clause,
            domain=domain,
            eff_from=eff_from,
            eff_to=eff_to,
        ),
    )


def seed(
    client: QdrantClient, collection: str, chunks: list[Chunk], embedder: FakeEmbedder
) -> None:
    """Tạo collection in-memory và nạp các chunk với vector giả."""
    ensure_collection(client, collection, recreate=True)
    embeddings = embedder.embed_documents([c.embedding_text for c in chunks])
    points = [
        make_point(c, e.dense, e.sparse_indices, e.sparse_values)
        for c, e in zip(chunks, embeddings, strict=True)
    ]
    client.upsert(collection_name=collection, points=points)


# Kho mẫu dùng chung: bốn tình huống hiệu lực khác nhau trong hai văn bản.
def corpus() -> list[Chunk]:
    return [
        make_chunk(
            "139264",
            "98",
            "Người lao động làm thêm giờ được trả lương tính theo đơn giá tiền lương",
            position=1,
        ),
        make_chunk(
            "139264",
            "46",
            "Trợ cấp thôi việc mỗi năm làm việc được trợ cấp một nửa tháng tiền lương",
            position=2,
        ),
        # Điều đã bị bãi bỏ trong văn bản còn hiệu lực
        make_chunk(
            "139264",
            "60",
            "Điều này đã bị bãi bỏ về tiền lương",
            article_eff_effect="expired_total",
            position=3,
        ),
        # Văn bản hết hiệu lực một phần, Điều không có hiệu lực riêng thì vẫn dùng được
        make_chunk(
            "152668",
            "5",
            "Nghị định hướng dẫn về hợp đồng lao động và tiền lương",
            doc_num="145/2020/NĐ-CP",
            doc_title="Nghị định 145",
            doc_type="Nghị định",
            eff_effect="expired_partial",
            position=1,
        ),
        # Văn bản hết hiệu lực toàn bộ
        make_chunk(
            "46744",
            "1",
            "Luật bảo hiểm xã hội cũ về tiền lương đóng bảo hiểm",
            doc_num="58/2014/QH13",
            doc_title="Luật BHXH 2014",
            eff_effect="expired_total",
            position=1,
        ),
        # Khác lĩnh vực
        make_chunk(
            "999",
            "1",
            "Luật đất đai về tiền sử dụng đất",
            doc_num="31/2024/QH15",
            doc_title="Luật Đất đai",
            eff_effect="in_force",
            domain="land",
            position=1,
        ),
    ]
