"""Rate limit số câu hỏi theo cửa sổ cố định (deviation #22).

Bộ đếm nằm ở Redis để mọi bản sao API đếm chung; bản in-memory dùng cho test và khi không cấu hình
Redis (chỉ đúng với một bản sao). Redis lỗi thì cho qua và log cảnh báo: rate limit hỏng không được
làm hệ thống ngừng trả lời.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Decision:
    allowed: bool
    retry_after_s: int = 0


ALLOW = Decision(allowed=True)


class RateLimiter(Protocol):
    def hit(self, key: str) -> Decision:
        """Đếm một câu hỏi của `key`; trả về có được chạy không và phải chờ bao lâu."""
        ...


class NoLimit:
    def hit(self, key: str) -> Decision:
        return ALLOW


class MemoryRateLimiter:
    """Bộ đếm trong tiến trình; `clock` thay được trong test."""

    def __init__(self, limit: int, window_s: int, clock: Callable[[], float] = time.time) -> None:
        self.limit = limit
        self.window_s = window_s
        self.clock = clock
        self._counts: dict[tuple[str, int], int] = {}
        self._lock = threading.Lock()

    def hit(self, key: str) -> Decision:
        now = self.clock()
        window = int(now // self.window_s)
        with self._lock:
            self._counts = {k: v for k, v in self._counts.items() if k[1] == window}
            count = self._counts.get((key, window), 0) + 1
            self._counts[(key, window)] = count
        if count <= self.limit:
            return ALLOW
        return Decision(False, max(1, int((window + 1) * self.window_s - now)))


class RedisRateLimiter:
    """INCR một khóa theo cửa sổ, đặt hạn bằng cửa sổ ở lần đếm đầu."""

    def __init__(self, client: Any, limit: int, window_s: int, prefix: str = "lawrag:rl") -> None:
        self.client = client
        self.limit = limit
        self.window_s = window_s
        self.prefix = prefix

    def hit(self, key: str) -> Decision:
        import redis

        window = int(time.time() // self.window_s)
        name = f"{self.prefix}:{key}:{window}"
        try:
            count = int(self.client.incr(name))
            if count == 1:
                self.client.expire(name, self.window_s)
            if count <= self.limit:
                return ALLOW
            ttl = int(self.client.ttl(name))
        except redis.RedisError:
            log.warning("Redis lỗi, bỏ qua rate limit", exc_info=True)
            return ALLOW
        return Decision(False, max(1, ttl))


def make_rate_limiter(redis_url: str, limit: int, window_s: int) -> RateLimiter:
    """Redis khi có `redis_url`, in-memory khi để trống, không giới hạn khi `limit` là 0. Không mở
    kết nối ở đây: Redis tắt lúc khởi động API cũng không sao."""
    if limit <= 0:
        return NoLimit()
    if not redis_url:
        return MemoryRateLimiter(limit, window_s)
    import redis

    client = redis.Redis.from_url(redis_url, socket_timeout=1, socket_connect_timeout=1)
    return RedisRateLimiter(client, limit, window_s)
