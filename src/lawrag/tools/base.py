"""Phần dùng chung của 8 tool: ngữ cảnh chạy và hợp đồng đầu ra.

Mọi tool trả về kết quả có cấu trúc (pydantic) gồm `doc_id`, số hiệu, vị trí điều khoản, nguyên
văn và trạng thái hiệu lực (CLAUDE.md, quy ước code), để node `verify_citations` phía sau đối
chiếu được từng trích dẫn với đúng đoạn đã đưa cho LLM. `Passage` là dạng chung đó; các tool tra
cứu bọc thêm phần riêng (lịch sử hiệu lực, quan hệ, định nghĩa) quanh nó.

`ToolContext` gom những thứ tool cần mà không tự dựng: retriever (Qdrant + mô hình), phiên
PostgreSQL, cấu hình. Test truyền retriever giả và SQLite vào đây, không cần Docker.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from lawrag.config import Settings
from lawrag.retrieval.hit import Hit
from lawrag.schemas import Chunk

if TYPE_CHECKING:
    from lawrag.retrieval.retriever import Retriever
    from lawrag.vbpl.client import GatewayClient


class ToolUnavailableError(RuntimeError):
    """Tool cần thứ chưa được cấu hình (không có retriever, không có cơ sở dữ liệu...)."""


@dataclass
class ToolContext:
    settings: Settings
    retriever: Retriever | None = None
    session_factory: Callable[[], Session] | None = None
    gateway: GatewayClient | None = None

    def require_retriever(self) -> Retriever:
        if self.retriever is None:
            raise ToolUnavailableError(
                "chưa có retriever: cần Qdrant đã index và nhóm phụ thuộc models"
            )
        return self.retriever

    def session(self) -> Session:
        if self.session_factory is None:
            raise ToolUnavailableError(
                "chưa có cơ sở dữ liệu: đặt POSTGRES_DSN và chạy make load-db"
            )
        return self.session_factory()


class Passage(BaseModel):
    """Một đoạn điều luật đã lấy về, đủ trường để trích dẫn và để kiểm trích dẫn."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    doc_id: str
    doc_num: str | None = None
    doc_title: str
    doc_type: str | None = None
    article_number: str | None = None
    article_title: str | None = None
    clause_number: str | None = None
    level: str = "article"
    citation: str
    text: str
    eff_effect: str | None = Field(default=None, description="hiệu lực cấp văn bản")
    article_eff_effect: str | None = Field(
        default=None, description="hiệu lực riêng cấp Điều/Khoản"
    )
    repealed_by_doc_id: str | None = None
    validity_conflict: bool = False
    eff_from: date | None = Field(default=None, description="ngày văn bản bắt đầu có hiệu lực")
    eff_to: date | None = Field(default=None, description="ngày văn bản hết hiệu lực, nếu có")
    source_url: str | None = None
    score: float | None = None

    @property
    def effective_status(self) -> str | None:
        return self.article_eff_effect or self.eff_effect

    @classmethod
    def from_chunk(cls, chunk: Chunk, score: float | None = None) -> Passage:
        meta = chunk.metadata
        return cls(
            chunk_id=chunk.chunk_id,
            doc_id=chunk.doc_id,
            doc_num=meta.doc_num,
            doc_title=meta.doc_title,
            doc_type=meta.doc_type,
            article_number=meta.article_number,
            article_title=meta.article_title,
            clause_number=meta.clause_number,
            level=chunk.level,
            citation=chunk.citation,
            text=chunk.text,
            eff_effect=meta.eff_effect,
            article_eff_effect=meta.article_eff_effect,
            repealed_by_doc_id=meta.repealed_by_doc_id,
            validity_conflict=meta.validity_conflict,
            eff_from=meta.eff_from,
            eff_to=meta.eff_to,
            source_url=meta.source_url,
            score=score,
        )

    @classmethod
    def from_hit(cls, hit: Hit) -> Passage:
        return cls.from_chunk(
            hit.chunk, score=hit.rerank_score if hit.rerank_score is not None else hit.score
        )
