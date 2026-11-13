"""FastAPI app: `uvicorn lawrag.api.main:app` (`make api`).

`create_app(runtime)` cho test truyền graph và tài nguyên giả; `app` ở cuối module dựng với cấu hình
`.env`. Import module không mở kết nối nào, nên app lên được khi GPU, Qdrant, PostgreSQL hay Redis
còn tắt.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from lawrag.api import (
    admin,
    admin_documents,
    admin_feedback,
    admin_users,
    audit,
    auth,
    chat,
    conversations,
    feedback,
    health,
    public,
)
from lawrag.api.runtime import Runtime, ServiceError
from lawrag.api.schemas import ErrorOut
from lawrag.config import get_settings


async def _service_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ServiceError)
    body = ErrorOut(status=exc.status, detail=exc.detail, retry_after_s=exc.retry_after_s)
    headers = {"Retry-After": str(exc.retry_after_s)} if exc.retry_after_s else None
    return JSONResponse(body.model_dump(), status_code=exc.status, headers=headers)


def create_app(runtime: Runtime | None = None) -> FastAPI:
    runtime = runtime or Runtime(get_settings())

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        runtime.close()

    app = FastAPI(title="lawrag API", version="0.1.0", lifespan=lifespan)
    app.state.runtime = runtime
    origins = [o.strip() for o in runtime.settings.api_cors_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Retry-After"],
    )
    app.add_exception_handler(ServiceError, _service_error)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(chat.router)
    app.include_router(conversations.router)
    app.include_router(feedback.router)
    app.include_router(public.router)
    app.include_router(admin.router)
    app.include_router(admin_users.router)
    app.include_router(admin_documents.router)
    app.include_router(admin_feedback.router)
    app.include_router(audit.router)
    return app


app = create_app()
