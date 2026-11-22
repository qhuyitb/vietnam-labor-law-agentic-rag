"""Phần dùng chung của các router: lấy `Runtime` của app và IP người gọi."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import Request

from lawrag.api.runtime import Runtime


def runtime_of(request: Request) -> Runtime:
    return request.app.state.runtime


def utcnow() -> datetime:
    """Giờ UTC không kèm múi giờ, cùng kiểu với cột DateTime của bảng. Độ chính xác micro giây, còn
    `now()` của SQLite chỉ tới giây nên hai hội thoại cập nhật liền nhau sẽ bằng thời gian."""
    return datetime.now(UTC).replace(tzinfo=None)


def client_ip(request: Request, *, trust_proxy: bool) -> str:
    """IP người hỏi; sau Cloudflare Tunnel thì IP kết nối là của cloudflared nên đọc header."""
    if trust_proxy:
        forwarded = (
            request.headers.get("cf-connecting-ip")
            or request.headers.get("x-forwarded-for", "").split(",")[0]
        )
        if forwarded.strip():
            return forwarded.strip()
    return request.client.host if request.client else "unknown"


# Ký tự thoát cho LIKE: ô tìm kiếm có % hay _ thì tìm đúng ký tự đó, không thành ký tự đại diện
LIKE_ESCAPE = "\\"


def like_pattern(text: str) -> str:
    """Mẫu LIKE tìm `text` ở bất kỳ đâu, không phân biệt hoa thường (gọi kèm `escape=LIKE_ESCAPE`).
    Thoát dấu gạch chéo ngược, `%`, `_` trong chữ người dùng gõ: tìm "_" chỉ ra chuỗi có dấu gạch
    dưới."""
    escaped = (
        text.strip()
        .lower()
        .replace(LIKE_ESCAPE, LIKE_ESCAPE + LIKE_ESCAPE)
        .replace("%", LIKE_ESCAPE + "%")
        .replace("_", LIKE_ESCAPE + "_")
    )
    return f"%{escaped}%"
