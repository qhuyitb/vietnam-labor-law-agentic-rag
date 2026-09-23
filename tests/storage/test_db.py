"""Test chuẩn hóa DSN sang driver psycopg 3."""

from __future__ import annotations

import pytest

from lawrag.storage.db import engine_url, make_engine


@pytest.mark.parametrize(
    ("dsn", "expected"),
    [
        (
            "postgresql://lawrag:lawrag@localhost:5432/lawrag",
            "postgresql+psycopg://lawrag:lawrag@localhost:5432/lawrag",
        ),
        ("postgres://u:p@db/x", "postgresql+psycopg://u:p@db/x"),
        ("postgresql+psycopg://u:p@db/x", "postgresql+psycopg://u:p@db/x"),
        ("sqlite:///tmp.sqlite", "sqlite:///tmp.sqlite"),
    ],
)
def test_engine_url(dsn, expected):
    assert engine_url(dsn) == expected


def test_make_engine_uses_psycopg3_driver():
    # Tạo engine không mở kết nối, nên chạy được khi không có PostgreSQL
    assert make_engine("postgresql://u:p@localhost/x").dialect.driver == "psycopg"
