"""Phụ thuộc ngoài của các node: retriever, reranker, LLM, bộ đếm token.

Node là hàm thuần `node(state, deps) -> dict`; graph bọc `deps` vào bằng `functools.partial`. Test
truyền retriever trên Qdrant in-memory, reranker giả, chat model viết sẵn và bộ đếm token giả.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass

from langchain_core.language_models import BaseChatModel

from lawrag.config import Settings
from lawrag.retrieval.rerank import Reranker
from lawrag.retrieval.retriever import Retriever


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


@dataclass
class AgentDeps:
    """Gói phụ thuộc ngoài của node: settings, retriever, LLM, reranker (tùy chọn), bộ đếm token."""

    settings: Settings
    retriever: Retriever
    llm: BaseChatModel
    reranker: Reranker | None = None
    count_tokens: Callable[[str], int] = approx_tokens

    @classmethod
    def from_settings(cls, settings: Settings) -> AgentDeps:
        """Dựng với mô hình thật: Qdrant, BGE-M3, reranker theo `RERANKER_BACKEND`, vLLM."""
        from lawrag.agent.llm import chat_model

        retriever = Retriever.from_settings(settings)
        return cls(
            settings=settings,
            retriever=retriever,
            llm=chat_model(settings, thinking=False),
            reranker=retriever.reranker,
            count_tokens=tokenizer_counter(settings.llm_model),
        )
