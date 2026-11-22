"""Cache kết quả truy xuất và embedding câu hỏi giữa các câu hỏi (deviation #22).

- `Cache` là Protocol get/set có TTL. `InMemoryCache` cho test và dev không Docker (một tiến trình),
  `RedisCache` cho compose (dùng chung giữa các bản sao API). Chọn bằng `make_cache(settings)`:
  `CACHE_ENABLED=false` (mặc định, và bắt buộc khi đánh giá) thì không có cache; có `REDIS_URL` thì
  Redis, không thì trong bộ nhớ.
- Chỉ cache bước truy xuất (ứng viên hybrid sau RRF, trước rerank) và embedding câu hỏi. Không bao
  giờ cache câu trả lời. Văn bản quản trị viên ngừng sử dụng được lọc ở node sau truy xuất, nên ứng
  viên trong cache không làm lọt văn bản đã tắt.
- Khóa gồm truy vấn đã chuẩn hóa (NFC, gộp khoảng trắng), toàn bộ bộ lọc (kể cả `as_of`), tham số
  truy xuất và `namespace` (collection, ngày snapshot, mô hình embedding): đổi index hay snapshot thì
  khóa đổi theo.
- Redis lỗi thì bỏ qua cache và log cảnh báo, không làm hỏng câu hỏi.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
import unicodedata
from collections import OrderedDict
from typing import Any, Protocol

from lawrag.config import Settings
from lawrag.retrieval.embedder import Embedder, Embedding
from lawrag.retrieval.hit import Hit
from lawrag.retrieval.keyword import HybridResult
from lawrag.schemas import Chunk

log = logging.getLogger(__name__)

# Redis chậm hay chết thì bỏ qua cache sau chừng này giây, không treo câu hỏi
REDIS_TIMEOUT_S = 0.5


class Cache(Protocol):
    def get(self, key: str) -> bytes | None: ...

    def set(self, key: str, value: bytes, ttl_s: int) -> None: ...


class InMemoryCache:
    """Cache trong tiến trình, có TTL và giới hạn số mục (bỏ mục cũ nhất khi đầy)."""

    def __init__(self, max_items: int = 10_000, clock: Any = time.monotonic) -> None:
        self._items: OrderedDict[str, tuple[float, bytes]] = OrderedDict()
        self._max_items = max_items
        self._clock = clock
        self._lock = threading.Lock()

    def get(self, key: str) -> bytes | None:
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            expires_at, value = item
            if expires_at <= self._clock():
                del self._items[key]
                return None
            return value

    def set(self, key: str, value: bytes, ttl_s: int) -> None:
        with self._lock:
            self._items[key] = (self._clock() + ttl_s, value)
            self._items.move_to_end(key)
            while len(self._items) > self._max_items:
                self._items.popitem(last=False)


class RedisCache:
    """Cache trên Redis, dùng chung giữa các bản sao API. Lỗi Redis thì như cache trống."""

    def __init__(self, url: str, *, prefix: str = "lawrag:cache:", client: Any = None) -> None:
        if client is None:
            import redis

            client = redis.Redis.from_url(
                url, socket_timeout=REDIS_TIMEOUT_S, socket_connect_timeout=REDIS_TIMEOUT_S
            )
        self._client = client
        self._prefix = prefix

    def get(self, key: str) -> bytes | None:
        try:
            return self._client.get(self._prefix + key)
        except Exception as exc:  # noqa: BLE001 - mọi lỗi Redis đều bỏ qua cache
            log.warning("bỏ qua cache, Redis lỗi khi đọc: %s", type(exc).__name__)
            return None

    def set(self, key: str, value: bytes, ttl_s: int) -> None:
        try:
            self._client.set(self._prefix + key, value, ex=ttl_s)
        except Exception as exc:  # noqa: BLE001
            log.warning("bỏ qua cache, Redis lỗi khi ghi: %s", type(exc).__name__)


def make_cache(settings: Settings) -> Cache | None:
    """Cache theo cấu hình; None khi `cache_enabled` tắt."""
    if not settings.cache_enabled:
        return None
    if settings.redis_url:
        return RedisCache(settings.redis_url)
    return InMemoryCache()


def cache_namespace(settings: Settings) -> str:
    """Phần khóa đổi khi kho hoặc mô hình đổi, để không đọc nhầm kết quả của index cũ."""
    return ":".join(
        [
            settings.qdrant_collection,
            settings.snapshot_date,
            settings.embedding_model,
            str(settings.embedding_max_length),
        ]
    )


def normalize_query(text: str) -> str:
    """NFC và gộp khoảng trắng; không đổi chữ hoa thường vì tìm sparse phân biệt."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def make_key(kind: str, *parts: Any) -> str:
    """Khóa ngắn, ổn định: loại + sha256 của các phần (dạng JSON)."""
    raw = json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str)
    return f"{kind}:{hashlib.sha256(raw.encode('utf-8')).hexdigest()}"


def dump_embedding(e: Embedding) -> bytes:
    return json.dumps([e.dense, e.sparse_indices, e.sparse_values]).encode("utf-8")


def load_embedding(raw: bytes) -> Embedding:
    dense, indices, values = json.loads(raw)
    return Embedding(dense=dense, sparse_indices=indices, sparse_values=values)


def dump_hybrid(result: HybridResult) -> bytes:
    hits = [
        {
            "chunk": h.chunk.model_dump(mode="json"),
            "score": h.score,
            "source": h.source,
            "rank": h.rank,
            "rerank_score": h.rerank_score,
        }
        for h in result.hits
    ]
    payload = {
        "hits": hits,
        "expanded_query": result.expanded_query,
        "hidden_doc_nums": result.hidden_doc_nums,
    }
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def load_hybrid(raw: bytes) -> HybridResult:
    payload = json.loads(raw)
    hits = [
        Hit(
            chunk=Chunk.model_validate(h["chunk"]),
            score=h["score"],
            source=h["source"],
            rank=h["rank"],
            rerank_score=h["rerank_score"],
        )
        for h in payload["hits"]
    ]
    return HybridResult(
        hits=hits,
        expanded_query=payload["expanded_query"],
        hidden_doc_nums=payload["hidden_doc_nums"],
    )


class CachedEmbedder:
    """Bọc một `Embedder`: embedding câu hỏi đọc từ cache nếu có; embedding văn bản không cache."""

    def __init__(self, inner: Embedder, cache: Cache, *, namespace: str, ttl_s: int) -> None:
        self._inner = inner
        self._cache = cache
        self._namespace = namespace
        self._ttl_s = ttl_s

    def embed_documents(self, texts: list[str]) -> list[Embedding]:
        return self._inner.embed_documents(texts)

    def embed_query(self, text: str) -> Embedding:
        key = make_key("emb", self._namespace, text)
        raw = self._cache.get(key)
        if raw is not None:
            return load_embedding(raw)
        embedding = self._inner.embed_query(text)
        self._cache.set(key, dump_embedding(embedding), self._ttl_s)
        return embedding
