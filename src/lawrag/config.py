"""Central configuration. Every module reads settings from here, never from os.environ."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All runtime settings, loaded from environment variables and an optional .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # LLM (OpenAI-compatible). Dev = hosted provider, demo/eval = self-hosted vLLM.
    llm_base_url: str = "http://localhost:8000/v1"
    llm_model: str = "Qwen/Qwen3-14B-AWQ"
    llm_api_key: str = "EMPTY"
    llm_provider_kind: Literal["vllm", "openrouter"] = "vllm"
    llm_temperature: float = 0.1
    llm_max_tokens: int = 2048
    llm_seed: int | None = 42
    llm_timeout_s: int = 120

    # Judge model for LLM-as-judge evaluation (self-hosted Qwen3-32B).
    judge_base_url: str = "http://localhost:8001/v1"
    judge_model: str = "Qwen/Qwen3-32B-AWQ"
    judge_api_key: str = "EMPTY"

    # Embedding / reranker
    embedding_model: str = "BAAI/bge-m3"
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    embedding_device: Literal["cpu", "cuda"] = "cpu"

    # Storage
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "labor_law"
    postgres_dsn: str = "postgresql://lawrag:lawrag@localhost:5432/lawrag"

    # Observability
    langfuse_host: str = "http://localhost:3000"
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""

    # Agent budgets (three nested limits, see thesis outline section 3.3)
    max_tool_calls_per_run: int = Field(default=4, ge=1)
    max_iterations: int = Field(default=3, ge=1)
    max_tool_calls_total: int = Field(default=12, ge=1)
    hitl_enabled: bool = True

    # Corpus
    snapshot_date: str = "2026-01-01"
    domain: str = "labor"
    data_dir: Path = Path("data")

    # vbpl.vn gateway (see docs/notes/vbpl-survey.md)
    gateway_base_url: str = "https://vbpl-bientap-gateway.moj.gov.vn/api"
    gateway_min_interval_s: float = 0.3
    gateway_timeout_s: int = 30
    gateway_max_retries: int = 3

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def document_list_path(self) -> Path:
        return self.data_dir / "testset" / "document_list.csv"


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings singleton."""
    return Settings()
