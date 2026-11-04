"""Tài nguyên dùng chung của API: graph agentic, engine PostgreSQL, rate limiter, callback trace.

Graph dựng lười ở request đầu, không dựng lúc khởi động: GPU, Qdrant hay PostgreSQL tắt thì API vẫn
lên, request tới nhận 503 kèm lý do, request sau thử dựng lại. Mọi state của phiên nằm ở checkpoint
PostgreSQL (PostgresSaver trên connection pool, #20), tiến trình không giữ gì riêng của phiên nên
chạy được nhiều bản sao (#22).
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any, NoReturn

import httpx
import openai
import psycopg
import sqlalchemy.exc
from langgraph.graph.state import CompiledStateGraph
from qdrant_client.http.exceptions import ResponseHandlingException
from sqlalchemy import Engine

from lawrag.agent.graph import build_agent_graph, flush_langfuse, langfuse_callbacks
from lawrag.api.ratelimit import RateLimiter, make_rate_limiter
from lawrag.config import Settings
from lawrag.storage.db import make_engine

log = logging.getLogger(__name__)

# Số kết nối PostgreSQL của checkpointer mỗi bản sao API
CHECKPOINT_POOL_SIZE = 10


class ServiceError(Exception):
    """Lỗi trả cho client với mã HTTP và lý do đọc được."""

    def __init__(self, status: int, detail: str, *, retry_after_s: int | None = None) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.retry_after_s = retry_after_s


def raise_mapped(exc: BaseException) -> NoReturn:
    """Ném lại `exc` dưới dạng `ServiceError` nếu là lỗi hạ tầng, giữ nguyên nếu không."""
    mapped = service_error(exc)
    if mapped is not None:
        raise mapped from exc
    raise exc


def service_error(exc: BaseException) -> ServiceError | None:
    """Ánh xạ lỗi hạ tầng sang lỗi HTTP; None với lỗi khác (lỗi code, trả 500)."""
    if isinstance(exc, ServiceError):
        return exc
    if isinstance(exc, openai.APITimeoutError):
        return ServiceError(504, "LLM quá thời gian trả lời (LLM_TIMEOUT_S)")
    if isinstance(exc, openai.APIConnectionError):
        return ServiceError(503, "không gọi được LLM ở LLM_BASE_URL; GPU có thể đang tắt")
    if isinstance(exc, openai.APIStatusError):
        return ServiceError(502, f"LLM trả lỗi HTTP {exc.status_code}")
    if isinstance(exc, httpx.TransportError):
        return ServiceError(503, f"không gọi được dịch vụ phụ thuộc (reranker, Qdrant): {exc}")
    if isinstance(exc, ResponseHandlingException):
        return ServiceError(503, "không gọi được Qdrant")
    if isinstance(exc, psycopg.OperationalError | sqlalchemy.exc.OperationalError):
        return ServiceError(503, "không kết nối được PostgreSQL")
    return None


def count_qdrant_chunks(settings: Settings) -> int | None:
    """Số point trong collection Qdrant; lỗi thì None (trang quản trị vẫn hiện số khác)."""
    try:
        from qdrant_client import QdrantClient

        client = QdrantClient(url=settings.qdrant_url, timeout=5)
        return client.count(settings.qdrant_collection, exact=True).count
    except Exception:
        log.warning("không đếm được chunk trong Qdrant", exc_info=True)
        return None


class Runtime:
    """Gói tài nguyên của một tiến trình API. Test truyền `graph_factory` dựng graph với LLM và
    retriever giả, `engine` SQLite và `limiter` in-memory."""

    def __init__(
        self,
        settings: Settings,
        *,
        graph_factory: Callable[[], CompiledStateGraph] | None = None,
        engine: Engine | None = None,
        limiter: RateLimiter | None = None,
        count_chunks: Callable[[], int | None] | None = None,
    ) -> None:
        self.settings = settings
        # create_engine chưa mở kết nối nên PostgreSQL tắt lúc khởi động cũng không sao
        self.engine = engine if engine is not None else make_engine(settings.postgres_dsn)
        self.limiter = limiter or make_rate_limiter(
            settings.redis_url, settings.rate_limit_questions, settings.rate_limit_window_s
        )
        self.count_chunks = count_chunks or (lambda: count_qdrant_chunks(settings))
        self.trace_callbacks: list[Any] = []
        self._graph_factory = graph_factory or self._build_graph
        self._graph: CompiledStateGraph | None = None
        self._lock = threading.Lock()
        self._closers: list[Callable[[], None]] = []

    def graph(self) -> CompiledStateGraph:
        """Graph đã compile; dựng ở lần gọi đầu, lỗi thì 503 và lần sau dựng lại."""
        if self._graph is None:
            with self._lock:
                if self._graph is None:
                    try:
                        self._graph = self._graph_factory()
                    except Exception as exc:
                        log.exception("không dựng được graph")
                        mapped = service_error(exc)
                        detail = mapped.detail if mapped else f"{type(exc).__name__}: {exc}"
                        raise ServiceError(503, f"chưa dựng được graph: {detail}") from exc
        return self._graph

    def _build_graph(self) -> CompiledStateGraph:
        """Graph thật: mô hình và kết nối theo `.env`, checkpoint PostgresSaver trên pool."""
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        from lawrag.agent.deps import AgentDeps

        deps = AgentDeps.from_settings(self.settings)
        dsn = self.settings.postgres_dsn.replace("postgresql+psycopg://", "postgresql://", 1)
        pool = ConnectionPool(
            dsn,
            max_size=CHECKPOINT_POOL_SIZE,
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
            open=True,
        )
        try:
            saver = PostgresSaver(pool)
            saver.setup()
        except Exception:
            pool.close()
            raise
        self._closers.append(pool.close)
        self.trace_callbacks = langfuse_callbacks(self.settings)
        return build_agent_graph(deps, checkpointer=saver)

    def close(self) -> None:
        flush_langfuse()
        for close in self._closers:
            close()
        self._closers.clear()
