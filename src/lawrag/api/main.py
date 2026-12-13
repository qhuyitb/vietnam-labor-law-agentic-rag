"""FastAPI app: `uvicorn lawrag.api.main:app` (`make api`).

`create_app(runtime)` cho test truyền graph và tài nguyên giả; `app` ở cuối module dựng với cấu hình
`.env`. Import module không mở kết nối nào, nên app lên được khi GPU, Qdrant, PostgreSQL hay Redis
còn tắt.
"""

from __future__ import annotations

import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from lawrag.api import (
    account,
    admin,
    admin_documents,
    admin_feedback,
    admin_queries,
    admin_stats,
    admin_users,
    audit,
    auth,
    chat,
    conversations,
    feedback,
    health,
    public,
)
from lawrag.api.metrics import instrument
from lawrag.api.retention import purge_in_background
from lawrag.api.runtime import Runtime, ServiceError
from lawrag.api.schemas import ErrorOut
from lawrag.config import get_settings
from lawrag.processing.validity_roll import roll_in_background
from lawrag.storage.qdrant import make_client


async def _service_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ServiceError)
    body = ErrorOut(
        status=exc.status, detail=exc.detail, retry_after_s=exc.retry_after_s, code=exc.code
    )
    headers = {"Retry-After": str(exc.retry_after_s)} if exc.retry_after_s else None
    return JSONResponse(body.model_dump(), status_code=exc.status, headers=headers)


def create_app(runtime: Runtime | None = None) -> FastAPI:
    runtime = runtime or Runtime(get_settings())

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Tự dọn dữ liệu quá hạn lưu, chạy nền nên không chặn khởi động (retention.py)
        app.state.purge_thread = purge_in_background(
            runtime.engine,
            runtime.checkpointer,
            days=runtime.settings.retention_days,
            pending_ttl_hours=runtime.settings.email_verify_ttl_hours,
        )
        # Nhãn hiệu lực cấp văn bản theo ngày thật: roll ngay rồi mỗi ngày 00:01 giờ VN (deviation #94)
        settings = runtime.settings
        stop = threading.Event()
        app.state.validity_roll_thread = (
            roll_in_background(
                runtime.engine,
                lambda: make_client(settings.qdrant_url, settings.qdrant_timeout_s),
                settings.qdrant_collection,
                stop=stop,
            )
            if settings.validity_roll_enabled
            else None
        )
        yield
        stop.set()
        runtime.close()

    app = FastAPI(title="lawrag API", version="0.1.0", lifespan=lifespan)
    app.state.runtime = runtime
    # Không bật CORS: trình duyệt chỉ gọi route proxy cùng origin của app Next.js (web/app/api), proxy
    # chuyển cookie phiên lên đây. Gọi thẳng API từ origin khác bị trình duyệt chặn (review #129 B7).
    app.add_exception_handler(ServiceError, _service_error)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(account.router)
    app.include_router(chat.router)
    app.include_router(conversations.router)
    app.include_router(feedback.router)
    app.include_router(public.router)
    app.include_router(admin.router)
    app.include_router(admin_users.router)
    app.include_router(admin_documents.router)
    app.include_router(admin_feedback.router)
    app.include_router(admin_queries.router)
    app.include_router(admin_stats.router)
    app.include_router(audit.router)
    instrument(app)
    return app


app = create_app()
