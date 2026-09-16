"""Ngữ cảnh chạy tool cho test: SQLite nạp bằng loader, retriever giả trên Qdrant in-memory, gateway giả."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest
from qdrant_client import QdrantClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from tests.processing.test_knowledge import seed
from tests.retrieval.fakes import FakeEmbedder, FakeReranker, corpus
from tests.retrieval.fakes import seed as seed_qdrant

from lawrag.config import Settings
from lawrag.processing.knowledge import main as knowledge_main
from lawrag.processing.loader import load_corpus
from lawrag.retrieval.keyword import SparseSearch
from lawrag.retrieval.retriever import Retriever
from lawrag.retrieval.semantic import SemanticSearch
from lawrag.storage.models import Base
from lawrag.tools.base import ToolContext
from lawrag.vbpl.client import GatewayError


class FakeGateway:
    """Chỉ có `list_documents`, đủ cho check_source. `fail=True` giả lập gateway lỗi."""

    def __init__(self, items: list[dict[str, Any]], *, fail: bool = False):
        self.items = items
        self.fail = fail
        self.calls: list[str] = []

    def list_documents(self, *, keyword: str | None = None, **_: Any) -> dict[str, Any]:
        self.calls.append(keyword or "")
        if self.fail:
            raise GatewayError("HTTP 503")
        return {"items": self.items, "total": len(self.items)}


@pytest.fixture
def db_session_factory(tmp_path: Path):
    store = seed(tmp_path)
    processed = tmp_path / "processed"
    knowledge_main(
        ["--raw-dir", str(store.root), "--out-dir", str(processed), "--today", "2026-09-14"]
    )
    engine = create_engine(f"sqlite:///{tmp_path / 'tools.sqlite'}")
    Base.metadata.create_all(engine)
    load_corpus(engine, store, processed, snapshot_date="2026-09-14", today=date(2026, 9, 14))
    return sessionmaker(engine)


@pytest.fixture
def fake_retriever() -> Retriever:
    client = QdrantClient(":memory:")
    embedder = FakeEmbedder()
    seed_qdrant(client, "test", corpus(), embedder)
    return Retriever(
        SemanticSearch(client, "test", embedder),
        SparseSearch(client, "test", embedder),
        FakeReranker(),
        top_k=10,
        keep=8,
    )


@pytest.fixture
def gateway() -> FakeGateway:
    return FakeGateway(
        [
            {
                "id": "152668",
                "title": "Nghị định số 145/2020/NĐ-CP Quy định chi tiết Bộ luật Lao động",
                "docNum": "145/2020/NĐ-CP",
            },
            {"id": "1", "title": "Quyết định số 75/2026/QĐ-UBND về sở hữu trí tuệ", "docNum": None},
        ]
    )


@pytest.fixture
def ctx(db_session_factory, fake_retriever, gateway) -> ToolContext:
    return ToolContext(
        settings=Settings(),
        retriever=fake_retriever,
        session_factory=db_session_factory,
        gateway=gateway,
    )
