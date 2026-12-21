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
from dataclasses import dataclass
from typing import Any, NoReturn

import httpx
import openai
import psycopg
import sqlalchemy.exc
from langgraph.graph.state import CompiledStateGraph
from qdrant_client.http.exceptions import ResponseHandlingException
from sqlalchemy import Engine, create_engine

from lawrag.agent.graph import build_agent_graph, flush_langfuse, langfuse_callbacks
from lawrag.api.mailer import Mailer, make_mailer
from lawrag.api.ratelimit import RateLimiter, make_rate_limiter
from lawrag.config import Settings
from lawrag.storage.db import engine_url

log = logging.getLogger(__name__)

# Số kết nối PostgreSQL của checkpointer mỗi bản sao API
CHECKPOINT_POOL_SIZE = 10
# Giây chờ một lần kết nối PostgreSQL. Không đặt thì libpq chờ tới khi hệ điều hành bỏ cuộc: một địa chỉ
# bị "nuốt gói" (Docker Desktop chuyển tiếp cổng chập chờn) làm treo cả request và pool quá hạn 30 giây,
# trong khi đặt giới hạn thì lần thử kế tiếp thường thành công ngay.
DB_CONNECT_TIMEOUT_S = 5


class ServiceError(Exception):
    """Lỗi trả cho client với mã HTTP và lý do đọc được."""

    def __init__(
        self, status: int, detail: str, *, retry_after_s: int | None = None, code: str | None = None
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.retry_after_s = retry_after_s
        # Mã máy đọc để giao diện tách các lỗi cùng HTTP status, ví dụ `guest_quota` (khách hết lượt,
        # #159) khác 429 "hỏi quá nhanh"
        self.code = code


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


def error_code(exc: BaseException) -> str:
    """Mã lỗi ngắn ghi vào `query_logs.error` (review #129 B3), để tính tỷ lệ lỗi theo loại. Dò cả
    lỗi gốc bọc bên trong (`ServiceError` "chưa dựng được graph" bọc lỗi kết nối Qdrant...)."""
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, openai.APITimeoutError):
            return "llm_timeout"
        if isinstance(current, openai.APIConnectionError):
            return "llm_down"
        if isinstance(current, openai.APIStatusError):
            return "llm_error"
        if isinstance(current, ResponseHandlingException):
            return "qdrant_down"
        if isinstance(current, psycopg.OperationalError | sqlalchemy.exc.OperationalError):
            return "db_down"
        if isinstance(current, httpx.TransportError | ConnectionError):
            return "dependency_down"
        current = current.__cause__ or current.__context__
    return "internal"


@dataclass(frozen=True)
class QdrantInfo:
    """Trạng thái collection Qdrant cho trang quản trị (AD06)."""

    points: int
    # green: sẵn sàng; yellow: đang tối ưu hoặc đánh chỉ mục; red: lỗi; grey: chờ tối ưu
    status: str


def qdrant_info(settings: Settings) -> QdrantInfo | None:
    """Số point và trạng thái collection; lỗi (Qdrant tắt, chưa có collection) thì None, trang quản
    trị vẫn hiện các số khác."""
    try:
        from qdrant_client import QdrantClient

        client = QdrantClient(url=settings.qdrant_url, timeout=5)
        info = client.get_collection(settings.qdrant_collection)
        status = getattr(info.status, "value", str(info.status))
        return QdrantInfo(points=info.points_count or 0, status=status)
    except Exception:
        log.warning("không đọc được trạng thái collection Qdrant", exc_info=True)
        return None


def _make_api_engine(dsn: str) -> Engine:
    """Engine của API: kiểm kết nối còn sống trước khi dùng lại và giới hạn thời gian mỗi lần kết nối."""
    url = engine_url(dsn)
    if url.startswith("postgresql"):
        return create_engine(
            url, pool_pre_ping=True, connect_args={"connect_timeout": DB_CONNECT_TIMEOUT_S}
        )
    return create_engine(url)


class Runtime:
    """Gói tài nguyên của một tiến trình API. Test truyền `graph_factory` dựng graph với LLM và
    retriever giả, `engine` SQLite, `limiter` in-memory và `checkpointer` trong bộ nhớ."""

    def __init__(
        self,
        settings: Settings,
        *,
        graph_factory: Callable[[], CompiledStateGraph] | None = None,
        engine: Engine | None = None,
        limiter: RateLimiter | None = None,
        ip_limiter: RateLimiter | None = None,
        auth_limiter: RateLimiter | None = None,
        feedback_limiter: RateLimiter | None = None,
        guest_limiter: RateLimiter | None = None,
        checkpointer: Any = None,
        qdrant: Callable[[], QdrantInfo | None] | None = None,
        probes: dict[str, Callable[[], Any]] | None = None,
        mailer: Mailer | None = None,
    ) -> None:
        self.settings = settings
        # Gửi email xác minh, đặt lại mật khẩu, xác nhận góp ý (api/mailer.py); mặc định theo
        # MAIL_BACKEND, test truyền LogMailer để đọc lại mail
        self.mailer: Mailer = mailer or make_mailer(settings)
        # create_engine chưa mở kết nối nên PostgreSQL tắt lúc khởi động cũng không sao
        self.engine = engine if engine is not None else _make_api_engine(settings.postgres_dsn)
        # Câu hỏi: mỗi tài khoản (khóa `u:<id>`) và tổng mỗi IP cho cả khách lẫn tài khoản (`ip:<ip>`)
        self.limiter = limiter or make_rate_limiter(
            settings.redis_url, settings.rate_limit_questions, settings.rate_limit_window_s
        )
        self.ip_limiter = ip_limiter or make_rate_limiter(
            settings.redis_url, settings.rate_limit_per_ip, settings.rate_limit_window_s
        )
        # Đếm riêng cho đăng ký và đăng nhập, không chung hạn mức với câu hỏi
        self.auth_limiter = auth_limiter or make_rate_limiter(
            settings.redis_url, settings.auth_rate_limit_attempts, settings.auth_rate_limit_window_s
        )
        # Đánh giá và góp ý: hạn mức riêng, không ăn vào hạn mức câu hỏi
        self.feedback_limiter = feedback_limiter or make_rate_limiter(
            settings.redis_url,
            settings.feedback_rate_limit_attempts,
            settings.feedback_rate_limit_window_s,
        )
        # Hạn mức khách theo cookie khách (khóa `g:<guest_id>`, #159)
        self.guest_limiter = guest_limiter or make_rate_limiter(
            settings.redis_url, settings.guest_quota_questions, settings.guest_quota_window_s
        )
        self.qdrant_info = qdrant or (lambda: qdrant_info(settings))
        # Probe của /ready (api/health.py); import ở đây vì health -> deps -> runtime
        from lawrag.api.health import default_probes

        self.probes = (
            probes
            if probes is not None
            else default_probes(settings, self.engine, self.qdrant_info)
        )
        self.trace_callbacks: list[Any] = []
        self._graph_factory = graph_factory or self._build_graph
        self._graph: CompiledStateGraph | None = None
        self._checkpointer: Any = checkpointer
        # RLock vì dựng graph gọi tiếp `checkpointer()` khi đang giữ khóa
        self._lock = threading.RLock()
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

    def checkpointer(self) -> Any:
        """Checkpointer của graph (PostgresSaver trên pool). Tách khỏi graph để xóa hội thoại không
        phải nạp mô hình embedding, reranker và LLM; PostgreSQL tắt thì lỗi 503 như các chỗ khác."""
        if self._checkpointer is None:
            with self._lock:
                if self._checkpointer is None:
                    try:
                        self._checkpointer = self._make_checkpointer()
                    except Exception as exc:
                        raise_mapped(exc)
        return self._checkpointer

    def _make_checkpointer(self) -> Any:
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        dsn = self.settings.postgres_dsn.replace("postgresql+psycopg://", "postgresql://", 1)
        # min_size=1: mở lười từng kết nối. Docker Desktop trên Windows hay làm rơi các kết nối mở cùng
        # lúc tới cổng Postgres (đo 2026-11-05: 4 kết nối đồng thời thành công 0/4, tuần tự thì ổn), mà
        # pool mặc định mở sẵn 4 kết nối khi khởi động nên cả pool quá hạn và API trả 503.
        # `check` bỏ kết nối đã chết (Postgres khởi động lại, cổng bị ngắt) trước khi đưa cho request.
        pool = ConnectionPool(
            dsn,
            min_size=1,
            max_size=CHECKPOINT_POOL_SIZE,
            kwargs={
                "autocommit": True,
                "prepare_threshold": 0,
                "row_factory": dict_row,
                "connect_timeout": DB_CONNECT_TIMEOUT_S,
            },
            check=ConnectionPool.check_connection,
            open=True,
        )
        try:
            saver = PostgresSaver(pool)
            saver.setup()
        except Exception:
            pool.close()
            raise
        self._closers.append(pool.close)
        return saver

    def _build_graph(self) -> CompiledStateGraph:
        """Graph thật: mô hình và kết nối theo `.env`, checkpoint PostgresSaver trên pool."""
        from lawrag.agent.deps import AgentDeps

        # Checkpointer trước: PostgreSQL tắt thì lỗi ngay, không phải đợi nạp mô hình rồi mới biết
        saver = self.checkpointer()
        deps = AgentDeps.from_settings(self.settings)
        self.trace_callbacks = langfuse_callbacks(self.settings)
        return build_agent_graph(deps, checkpointer=saver)

    def close(self) -> None:
        flush_langfuse()
        for close in self._closers:
            close()
        self._closers.clear()
