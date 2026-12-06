"""Đồ giả dùng chung cho test `agent/`: chat model viết sẵn câu trả lời, retriever in-memory."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import Field, PrivateAttr, ValidationError
from qdrant_client import QdrantClient
from tests.retrieval.fakes import FakeEmbedder, seed

from lawrag.config import Settings
from lawrag.retrieval.keyword import SparseSearch
from lawrag.retrieval.retriever import Retriever
from lawrag.retrieval.semantic import SemanticSearch
from lawrag.schemas import Chunk

COLLECTION = "test_agent"


class ScriptedChat(BaseChatModel):
    """Chat model trả lần lượt các AIMessage viết sẵn; ghi lại mọi hội thoại đã nhận."""

    replies: list[AIMessage] = Field(default_factory=list)
    seen: list[list[BaseMessage]] = Field(default_factory=list)
    # Tên các tool được bind ở mỗi lần `bind_tools`
    bound: list[list[str]] = Field(default_factory=list)
    _i: int = PrivateAttr(default=0)

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _next(self, messages: list[BaseMessage]) -> AIMessage:
        self.seen.append(list(messages))
        reply = self.replies[self._i]
        self._i += 1
        return reply

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:  # noqa: ANN001
        return ChatResult(generations=[ChatGeneration(message=self._next(messages))])

    def bind_tools(self, tools, **kwargs):  # noqa: ANN001 - tool call đã nằm sẵn trong AIMessage
        self.bound.append([t["function"]["name"] if isinstance(t, dict) else str(t) for t in tools])
        return self

    def with_structured_output(self, schema, **kwargs):  # noqa: ANN001
        # Mô phỏng include_raw=True của ChatOpenAI: trả raw, parsed, parsing_error
        def run(messages: Any) -> dict[str, Any]:
            raw = self._next(messages)
            try:
                return {
                    "raw": raw,
                    "parsed": schema.model_validate_json(raw.content),
                    "parsing_error": None,
                }
            except ValidationError as exc:
                return {"raw": raw, "parsed": None, "parsing_error": exc}

        return RunnableLambda(run)


def answer_json(
    answer: str, citations: list[tuple[str, str]], *, has_basis: bool = True
) -> AIMessage:
    """Câu trả lời structured output của node generate: citations là cặp (passage_id, quote)."""
    body = {
        "answer": answer,
        "citations": [{"passage_id": pid, "quote": q} for pid, q in citations],
        "has_basis": has_basis,
    }
    return AIMessage(content=json.dumps(body, ensure_ascii=False))


def make_retriever(chunks: list[Chunk], *, top_k: int = 10) -> Retriever:
    """Retriever thật trên Qdrant in-memory với embedder giả, không reranker."""
    client = QdrantClient(":memory:")
    embedder = FakeEmbedder()
    seed(client, COLLECTION, chunks, embedder)
    return Retriever(
        SemanticSearch(client, COLLECTION, embedder),
        SparseSearch(client, COLLECTION, embedder),
        None,
        top_k=top_k,
    )


def settings(**overrides: Any) -> Settings:
    """Settings cố định cho test, không phụ thuộc `.env` của máy."""
    # Roll hiệu lực mặc định tắt: bật thì thread nền của API đi ghi Qdrant theo QDRANT_URL
    base: dict[str, Any] = {
        "rerank_keep": 3,
        "generate_context_budget_tokens": 10_000,
        "validity_roll_enabled": False,
    }
    return Settings(_env_file=None, **{**base, **overrides})


def intake_json(standalone: str, route: str = "retrieve", **fields: Any) -> AIMessage:
    """Câu trả lời structured output của node intake."""
    body = {"standalone_question": standalone, "route_label": route, **fields}
    return AIMessage(content=json.dumps(body, ensure_ascii=False))


def tool_call(name: str, args: dict[str, Any], call_id: str = "c1", thought: str = "") -> AIMessage:
    """Một lượt ReAct gọi một tool."""
    return tool_calls([(name, args)], call_id=call_id, thought=thought)


def tool_calls(
    calls: list[tuple[str, dict[str, Any]]], call_id: str = "c", thought: str = ""
) -> AIMessage:
    """Một lượt ReAct gọi nhiều tool cùng lúc."""
    return AIMessage(
        content=thought,
        tool_calls=[
            {"name": name, "args": args, "id": f"{call_id}{i}", "type": "tool_call"}
            for i, (name, args) in enumerate(calls)
        ],
    )


DONE = AIMessage(content="XONG")


def search(query: str, call_id: str = "s1") -> AIMessage:
    return tool_call("search_legal", {"query": query}, call_id=call_id)


def grade_json(verdict: str, missing: str = "", clarify: str | None = None) -> AIMessage:
    body = {"retrieval_eval": verdict, "missing": missing, "clarify_question": clarify}
    return AIMessage(content=json.dumps(body, ensure_ascii=False))


def critique_json(grounded: str = "full", complete: bool = True, feedback: str = "") -> AIMessage:
    body = {"grounded": grounded, "complete": complete, "feedback": feedback}
    return AIMessage(content=json.dumps(body, ensure_ascii=False))


def expand_json(kind: str, tasks: list[str]) -> AIMessage:
    body = {"missing_kind": kind, "tasks": tasks, "reason": ""}
    return AIMessage(content=json.dumps(body, ensure_ascii=False))
