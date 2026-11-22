"""Băm và kiểm mật khẩu bằng scrypt của thư viện chuẩn (không thêm dependency).

Chuỗi lưu là `scrypt$N$r$p$muối$băm` (base64), mang theo tham số của chính nó nên đổi tham số sau này
không làm hỏng mật khẩu đã lưu. Tham số theo khuyến nghị của OWASP (N=2^15, r=8, p=3, khoảng 32 MiB).
Mật khẩu chuẩn hóa NFKC trước khi băm: chữ có dấu gõ bằng bộ gõ khác nhau (NFC hay NFD) vẫn ra cùng
một mật khẩu.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import unicodedata
from functools import lru_cache

SCRYPT_N = 2**15
SCRYPT_R = 8
SCRYPT_P = 3
SALT_BYTES = 16
KEY_BYTES = 32
# scrypt cần khoảng 128 * N * r byte; mặc định của OpenSSL (32 MiB) không đủ cho N = 2^15
MAX_MEMORY = 128 * 1024 * 1024
SCHEME = "scrypt"


def _derive(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    secret = unicodedata.normalize("NFKC", password).encode("utf-8")
    return hashlib.scrypt(secret, salt=salt, n=n, r=r, p=p, maxmem=MAX_MEMORY, dklen=KEY_BYTES)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(SALT_BYTES)
    key = _derive(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P)
    parts = (SCHEME, str(SCRYPT_N), str(SCRYPT_R), str(SCRYPT_P))
    return "$".join([*parts, base64.b64encode(salt).decode(), base64.b64encode(key).decode()])


def verify_password(password: str, stored: str) -> bool:
    """Đúng khi `password` khớp chuỗi đã lưu; chuỗi lưu sai dạng thì trả False, không ném lỗi."""
    try:
        scheme, n, r, p, salt, key = stored.split("$")
        if scheme != SCHEME:
            return False
        expected = base64.b64decode(key)
        actual = _derive(password, base64.b64decode(salt), int(n), int(r), int(p))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


@lru_cache(maxsize=1)
def dummy_hash() -> str:
    """Bản băm giả để đăng nhập email không tồn tại cũng tốn thời gian như email có thật, không thì
    đo thời gian trả lời là biết email nào đã đăng ký."""
    return hash_password(secrets.token_urlsafe(16))
