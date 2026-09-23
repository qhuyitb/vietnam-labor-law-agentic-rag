"""Kết nối PostgreSQL: một chỗ duy nhất biến `POSTGRES_DSN` thành engine SQLAlchemy.

Lý do có module riêng: DSN dạng `postgresql://...` (dạng người ta vẫn viết trong `.env`) làm
SQLAlchemy chọn driver psycopg2, trong khi dự án chỉ cài psycopg 3 (`psycopg[binary]`). Đổi tiền
tố thành `postgresql+psycopg://` ở đây thì loader, Alembic và API sau này dùng chung một cách.
DSN SQLite (`sqlite://...`) giữ nguyên, để test và thử lệnh không cần PostgreSQL.
"""

from __future__ import annotations

from sqlalchemy import Engine, create_engine

_PLAIN_PREFIXES = ("postgresql://", "postgres://")


def engine_url(dsn: str) -> str:
    """Chuẩn hóa DSN sang driver psycopg 3; DSN đã ghi rõ driver hoặc không phải Postgres thì giữ."""
    for prefix in _PLAIN_PREFIXES:
        if dsn.startswith(prefix):
            return "postgresql+psycopg://" + dsn[len(prefix) :]
    return dsn


def make_engine(dsn: str) -> Engine:
    """Tạo engine từ DSN trong config (hoặc DSN truyền qua cờ `--dsn`)."""
    return create_engine(engine_url(dsn))
