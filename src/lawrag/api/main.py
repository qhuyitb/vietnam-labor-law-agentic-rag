"""FastAPI: `/invoke`, `/stream` (SSE), `/resume` (HITL), trang quản trị, trạng thái kho.

Service dựng lười: app **khởi động được khi GPU tắt**; câu hỏi tới lúc LLM / Qdrant chưa sẵn
sàng nhận 503 kèm thông báo rõ. Endpoint quản trị (`/escalations`, `/status`) chỉ cần PostgreSQL
nên vẫn chạy khi mô hình chưa có.

    .venv/bin/uvicorn lawrag.api.main:app --reload --port 8080
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sse_starlette.sse import EventSourceResponse

from lawrag.api.schemas import (
    AnswerResponse,
    AskRequest,
    CorpusStatus,
    EscalationOut,
    ResumeRequest,
)
from lawrag.api.service import AgentService
from lawrag.config import get_settings
from lawrag.storage.models import Article, Clause, Document, Escalation, Snapshot


def create_app(service: AgentService | None = None) -> FastAPI:
    """`service` truyền vào cho test; None thì dựng từ `.env` lúc khởi động."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.service = service or AgentService.from_settings(get_settings())
        yield

    app = FastAPI(title="LawRAG — tra cứu pháp luật lao động", version="0.1.0", lifespan=lifespan)

    def svc() -> AgentService:
        return app.state.service

    def ready_graph(s: AgentService) -> None:
        try:
            s.graph()
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/health")
    def health() -> dict[str, Any]:
        s = svc()
        return {"status": "ok", "llm_ready": s.ready, "llm_error": s.error}

    @app.post("/invoke", response_model=AnswerResponse)
    async def invoke(req: AskRequest) -> AnswerResponse:
        s = svc()
        ready_graph(s)
        history = [t.model_dump() for t in req.chat_history]
        return await run_in_threadpool(
            s.ask, req.question, thread_id=req.thread_id, chat_history=history
        )

    @app.post("/resume", response_model=AnswerResponse)
    async def resume(req: ResumeRequest) -> AnswerResponse:
        s = svc()
        ready_graph(s)
        return await run_in_threadpool(s.resume, req.thread_id, req.answer)

    @app.post("/stream")
    async def stream(req: AskRequest) -> EventSourceResponse:
        s = svc()
        ready_graph(s)
        history = [t.model_dump() for t in req.chat_history]

        def events() -> Iterator[dict[str, str]]:
            for ev in s.stream(req.question, thread_id=req.thread_id, chat_history=history):
                yield {"event": ev["event"], "data": json.dumps(ev["data"], ensure_ascii=False)}

        return EventSourceResponse(events())

    # ---- quản trị --------------------------------------------------------------

    @app.get("/escalations", response_model=list[EscalationOut])
    def escalations(
        reason: str | None = Query(default=None),
        resolved: bool | None = Query(default=None),
        limit: int = Query(default=100, ge=1, le=1000),
    ) -> list[EscalationOut]:
        s = svc()
        if s.session_factory is None:
            raise HTTPException(status_code=503, detail="chưa cấu hình PostgreSQL")
        stmt = select(Escalation).order_by(Escalation.created_at.desc(), Escalation.id.desc())
        if reason:
            stmt = stmt.where(Escalation.reason == reason)
        if resolved is not None:
            stmt = stmt.where(Escalation.resolved == resolved)
        with s.session_factory() as session:
            rows = session.scalars(stmt.limit(limit)).all()
            return [
                EscalationOut(
                    id=r.id,
                    question=r.question,
                    reason=r.reason,
                    missing_doc_ref=r.missing_doc_ref,
                    retrieved_context=r.retrieved_context,
                    tool_trace=r.tool_trace,
                    resolved=r.resolved,
                    created_at=r.created_at.isoformat() if r.created_at else None,
                )
                for r in rows
            ]

    @app.post("/escalations/{escalation_id}/resolve")
    def resolve_escalation(escalation_id: int) -> dict[str, Any]:
        s = svc()
        if s.session_factory is None:
            raise HTTPException(status_code=503, detail="chưa cấu hình PostgreSQL")
        with s.session_factory() as session:
            row = session.get(Escalation, escalation_id)
            if row is None:
                raise HTTPException(status_code=404, detail="không có mục leo thang này")
            row.resolved = True
            session.commit()
        return {"id": escalation_id, "resolved": True}

    @app.get("/status", response_model=CorpusStatus)
    def status() -> CorpusStatus:
        s = svc()
        out = CorpusStatus(llm_ready=s.ready, llm_error=s.error)
        if s.session_factory is None:
            return out
        with s.session_factory() as session:
            snap = session.scalars(select(Snapshot).order_by(Snapshot.snapshot_date.desc())).first()
            out.snapshot_date = snap.snapshot_date.isoformat() if snap else None
            out.documents = session.scalar(select(func.count()).select_from(Document)) or 0
            out.articles = session.scalar(select(func.count()).select_from(Article)) or 0
            out.clauses = session.scalar(select(func.count()).select_from(Clause)) or 0
            out.validity_conflicts = (
                session.scalar(
                    select(func.count()).select_from(Document).where(Document.validity_conflict)
                )
                or 0
            )
            out.escalations_open = (
                session.scalar(
                    select(func.count()).select_from(Escalation).where(~Escalation.resolved)
                )
                or 0
            )
        retriever = s.deps.tools.retriever if s.deps else None
        dense = getattr(retriever, "_dense", None)
        client = getattr(dense, "_client", None)
        if client is not None:
            collection = getattr(dense, "_collection", s.settings.qdrant_collection)
            try:
                out.chunks = client.get_collection(collection).points_count
            except Exception:  # noqa: BLE001 - Qdrant tắt thì để None
                out.chunks = None
        return out

    return app


app = create_app()
