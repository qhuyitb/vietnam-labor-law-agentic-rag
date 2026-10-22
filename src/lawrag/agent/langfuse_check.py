"""Kiểm khóa Langfuse Cloud trong `.env` trước khi thuê GPU (`make langfuse-check`).

Chỉ in kết quả xác thực và host, không bao giờ in khóa. Mã thoát: 0 khóa đúng, 1 thiếu khóa trong
`.env`, 2 khóa sai hoặc không gọi được Langfuse (nhầm vùng EU/US, mất mạng).
"""

from __future__ import annotations

import sys

from lawrag.config import Settings, get_settings


def _client_class():  # noqa: ANN202 - import lười để test thay bằng đồ giả
    from langfuse import Langfuse

    return Langfuse


def main(settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        print(
            "thiếu LANGFUSE_PUBLIC_KEY hoặc LANGFUSE_SECRET_KEY trong .env; graph sẽ chạy không trace"
        )
        return 1
    print(f"host: {settings.langfuse_host}")
    try:
        ok = _client_class()(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host,
        ).auth_check()
    except Exception as exc:  # mất mạng, host sai dạng
        print(f"không gọi được Langfuse: {type(exc).__name__}: {exc}")
        return 2
    if not ok:
        print(
            "Langfuse từ chối khóa: kiểm lại khóa của project và vùng của host "
            "(EU https://cloud.langfuse.com, US https://us.cloud.langfuse.com)"
        )
        return 2
    print("OK: khóa Langfuse hợp lệ, lần chạy graph tới sẽ có trace")
    return 0


if __name__ == "__main__":
    sys.exit(main())
