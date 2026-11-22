"""Fixture chung cho test API."""

from __future__ import annotations

import pytest

from lawrag.api import passwords


@pytest.fixture(autouse=True)
def cheap_password_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    """Giảm chi phí scrypt trong test (N = 2^15 mất khoảng 0,2 giây mỗi lần băm). Tham số nằm trong
    chuỗi đã lưu nên `verify_password` vẫn đọc đúng; chính tham số thật có test riêng."""
    monkeypatch.setattr(passwords, "SCRYPT_N", 2**4)
    monkeypatch.setattr(passwords, "SCRYPT_P", 1)
    passwords.dummy_hash.cache_clear()
