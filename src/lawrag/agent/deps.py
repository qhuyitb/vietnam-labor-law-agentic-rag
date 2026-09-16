"""Những thứ node cần mà không tự dựng: LLM, ngữ cảnh tool, reranker, cấu hình, hàm ghi leo thang.

Gom vào một đối tượng để graph nhận đúng một tham số, và để test thay từng thứ bằng bản giả
(`FakeLLM`, retriever giả, SQLite) mà không chạm code node.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from langchain_core.language_models import BaseChatModel

from lawrag.config import Settings
from lawrag.retrieval.rerank import Reranker
from lawrag.tools.base import ToolContext

Escalate = Callable[[dict[str, Any]], None]


def _no_escalation(_: dict[str, Any]) -> None:
    """Mặc định không ghi đâu cả; api/ truyền hàm ghi vào bảng `escalations`."""


@dataclass
class AgentDeps:
    settings: Settings
    llm: BaseChatModel
    tools: ToolContext
    reranker: Reranker | None = None
    escalate: Escalate = field(default=_no_escalation)
    # Ngưỡng điểm rerank để bỏ qua bước chấm bằng LLM. Logit của bge-reranker-v2-m3, phải tinh
    # chỉnh trên dev với đúng mô hình đó; None nghĩa là luôn chấm.
    grade_skip_threshold: float | None = None
    # Cấu hình ablation (eval/run_agent.py): nhánh tìm của graph baseline và tool bị tắt.
    baseline_mode: str = "hybrid"  # hybrid | semantic | sparse
    disabled_tools: frozenset[str] = frozenset()

    @classmethod
    def from_settings(cls, settings: Settings, **overrides: Any) -> AgentDeps:
        """Dựng với mô hình thật. Import lười vì kéo theo torch và sqlalchemy engine."""
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        from lawrag.agent.llm import make_llm
        from lawrag.retrieval.retriever import Retriever
        from lawrag.vbpl.client import GatewayClient

        retriever = overrides.pop("retriever", None) or Retriever.from_settings(settings)
        tools = ToolContext(
            settings=settings,
            retriever=retriever,
            session_factory=sessionmaker(create_engine(settings.postgres_dsn)),
            gateway=GatewayClient(
                base_url=settings.gateway_base_url,
                min_interval_s=settings.gateway_min_interval_s,
                timeout_s=settings.gateway_timeout_s,
                max_retries=settings.gateway_max_retries,
            ),
        )
        return cls(
            settings=settings,
            llm=overrides.pop("llm", None) or make_llm(settings),
            tools=tools,
            reranker=overrides.pop("reranker", None) or retriever.reranker,
            **overrides,
        )
