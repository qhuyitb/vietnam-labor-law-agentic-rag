"""Phụ thuộc ngoài của các node: retriever, reranker, LLM, bộ đếm token, tài nguyên của tool.

Node là hàm thuần `node(state, deps) -> dict`; graph bọc `deps` vào bằng `functools.partial`. Test
truyền retriever trên Qdrant in-memory, reranker giả, chat model viết sẵn, bộ đếm token giả, và
`ToolContext` trên SQLite.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from langchain_core.language_models import BaseChatModel
from sqlalchemy import Engine

from lawrag.config import Settings
from lawrag.retrieval.rerank import Reranker
from lawrag.retrieval.retriever import Retriever
from lawrag.tools.base import ToolContext

log = logging.getLogger(__name__)


def approx_tokens(text: str) -> int:
    """Ước lượng thô 3 ký tự một token (tiếng Việt), khi không nạp được tokenizer."""
    return max(1, len(text) // 3)


def tokenizer_counter(model_name: str) -> Callable[[str], int]:
    """Bộ đếm token theo tokenizer của mô hình; lỗi nạp thì lùi về `approx_tokens`."""
    try:
        from transformers import AutoTokenizer

        tokenizer = AutoTokenizer.from_pretrained(model_name)
    except Exception as exc:  # thiếu transformers, không tải được, tên mô hình lạ
        print(
            f"không nạp được tokenizer {model_name} ({exc}); ước lượng 3 ký tự/token",
            file=sys.stderr,
        )
        return approx_tokens
    return lambda text: len(tokenizer.encode(text, add_special_tokens=False))


def no_disabled_docs() -> frozenset[str]:
    return frozenset()


def load_disabled_doc_ids(engine: Engine) -> frozenset[str]:
    """Id các văn bản quản trị viên đã cho ngừng sử dụng (bảng `disabled_documents`, AD04).

    Đọc lại ở mỗi lần chạy `filter_validity` để quyết định của quản trị viên có tác dụng ngay. Đọc
    lỗi (cơ sở dữ liệu tắt, chưa chạy migration) thì coi như không có văn bản nào bị ngừng và log
    cảnh báo: lỗi này không được làm hỏng câu trả lời.
    """
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from lawrag.storage.models import DisabledDocument

    try:
        with Session(engine) as db:
            return frozenset(db.scalars(select(DisabledDocument.doc_id)))
    except Exception:
        log.warning("không đọc được danh sách văn bản ngừng sử dụng", exc_info=True)
        return frozenset()


@dataclass
class AgentDeps:
    """Gói phụ thuộc ngoài của node: settings, retriever, LLM, reranker (tùy chọn), bộ đếm token.

    `tools` là tài nguyên của 8 tool trong `agent_retrieve` (không có thì dựng từ `retriever`, chỉ
    hai tool tìm kiếm chạy được). `escalation_engine` là nơi ghi hàng đợi leo thang; None thì không
    ghi (test, chạy không có PostgreSQL). `disabled_doc_ids` trả id các văn bản quản trị viên đã
    ngừng sử dụng, `filter_validity` bỏ đoạn của chúng; mặc định là không có văn bản nào.
    """

    settings: Settings
    retriever: Retriever
    llm: BaseChatModel
    reranker: Reranker | None = None
    count_tokens: Callable[[str], int] = approx_tokens
    tools: ToolContext | None = None
    escalation_engine: Engine | None = None
    disabled_doc_ids: Callable[[], frozenset[str]] = no_disabled_docs

    # Client bật thinking cho `agent_retrieve` (`AGENT_RETRIEVE_THINKING`); None thì dùng `llm`
    retrieve_llm: BaseChatModel | None = None

    @property
    def react_llm(self) -> BaseChatModel:
        """LLM của vòng ReAct: client thinking nếu đã bật, không thì client chung."""
        return self.retrieve_llm or self.llm

    def tool_context(self) -> ToolContext:
        if self.tools is None:
            self.tools = ToolContext(retriever=self.retriever)
        return self.tools

    @classmethod
    def from_settings(cls, settings: Settings) -> AgentDeps:
        """Dựng với mô hình thật: Qdrant, BGE-M3, reranker theo `RERANKER_BACKEND`, vLLM,
        PostgreSQL cho tool tra cứu và hàng đợi leo thang, gateway VBPL cho `check_source`."""
        from lawrag.agent.llm import chat_model
        from lawrag.storage.db import make_engine
        from lawrag.vbpl.client import GatewayClient

        retriever = Retriever.from_settings(settings)
        engine = make_engine(settings.postgres_dsn)
        return cls(
            settings=settings,
            retriever=retriever,
            llm=chat_model(settings, thinking=settings.llm_thinking),
            retrieve_llm=(
                chat_model(settings, thinking=True, max_tokens=settings.llm_thinking_max_tokens)
                if settings.agent_retrieve_thinking
                else None
            ),
            reranker=retriever.reranker,
            count_tokens=tokenizer_counter(settings.llm_model),
            tools=ToolContext(engine=engine, retriever=retriever, gateway=GatewayClient()),
            escalation_engine=engine,
            disabled_doc_ids=partial(load_disabled_doc_ids, engine),
        )
