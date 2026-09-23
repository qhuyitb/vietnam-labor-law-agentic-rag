"""Cấu hình Alembic: lấy URL từ cấu hình ứng dụng, lấy metadata từ models.Base."""

from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from lawrag.config import get_settings
from lawrag.storage.db import engine_url
from lawrag.storage.models import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Ưu tiên biến ALEMBIC_URL (dùng để sinh migration offline bằng SQLite), sau đó tới POSTGRES_DSN.
# engine_url đổi `postgresql://` sang driver psycopg 3, vì dự án không cài psycopg2.
config.set_main_option(
    "sqlalchemy.url", engine_url(os.environ.get("ALEMBIC_URL") or get_settings().postgres_dsn)
)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
