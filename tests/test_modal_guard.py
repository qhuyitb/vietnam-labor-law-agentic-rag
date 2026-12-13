"""Phần thuần của Modal app (deploy/modal_guard.py): lệnh vLLM khớp lệnh đã đo trên Vast, và
middleware chỉ cho qua request mang khóa. Không chạy Modal hay vLLM."""

from __future__ import annotations

import pytest
from deploy import modal_guard
from deploy.modal_guard import (
    TokenGuard,
    bearer_ok,
    judge_command,
    llm_command,
    read_key,
    rerank_command,
    strip_key_prefix,
)

KEY = "0123456789abcdef0123456789abcdef"


def _flag(cmd: list[str], name: str) -> str:
    return cmd[cmd.index(name) + 1]


def test_lenh_llm_giong_lenh_self_host_da_do() -> None:
    cmd = llm_command()
    assert _flag(cmd, "--model") == "Qwen/Qwen3-14B-AWQ"
    assert _flag(cmd, "--max-model-len") == "16384"
    assert _flag(cmd, "--tool-call-parser") == "hermes"
    assert "--enable-auto-tool-choice" in cmd and "--enable-prefix-caching" in cmd
    assert _flag(cmd, "--gpu-memory-utilization") == "0.80"
    assert _flag(cmd, "--port") == str(modal_guard.LLM_PORT)
    assert _flag(cmd, "--middleware") == "modal_guard.TokenGuard"
    # khóa đi qua biến VLLM_API_KEY, không nằm trên dòng lệnh
    assert "--api-key" not in cmd


def test_lenh_reranker_chung_card_sau_llm() -> None:
    cmd = rerank_command()
    assert _flag(cmd, "--model") == "BAAI/bge-reranker-v2-m3"
    assert _flag(cmd, "--task") == "score"
    assert _flag(cmd, "--gpu-memory-utilization") == "0.08"
    assert _flag(cmd, "--port") == str(modal_guard.RERANK_PORT)
    assert _flag(cmd, "--middleware") == "modal_guard.TokenGuard"


def test_lenh_judge_qwen3_32b_context_du_cho_request_cham() -> None:
    cmd = judge_command()
    assert _flag(cmd, "--model") == "Qwen/Qwen3-32B-AWQ"
    # request chấm lớn nhất ~22k token (judge_context_chars 40k ký tự + câu hỏi + đầu ra)
    assert int(_flag(cmd, "--max-model-len")) >= 24576
    assert _flag(cmd, "--gpu-memory-utilization") == "0.92"
    assert "--enable-prefix-caching" in cmd
    assert _flag(cmd, "--port") == str(modal_guard.JUDGE_PORT)
    assert _flag(cmd, "--middleware") == "modal_guard.TokenGuard"
    # judge không gọi tool, khóa không nằm trên dòng lệnh
    assert "--enable-auto-tool-choice" not in cmd and "--api-key" not in cmd


@pytest.mark.parametrize("value", ["", "EMPTY", "changeme"])
def test_khoa_thieu_hoac_ngan_thi_khong_bat(value: str) -> None:
    with pytest.raises(RuntimeError):
        read_key({"LLM_API_KEY": value})
    assert read_key({"LLM_API_KEY": KEY}) == KEY


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (f"/{KEY}/rerank", "/rerank"),
        (f"/{KEY}/health", "/health"),
        (f"/{KEY}", "/"),
        (f"/{KEY}x/rerank", None),  # khóa chỉ là tiền tố của đoạn đầu, không tính
        ("/rerank", None),
        ("/v1/models", None),
        ("/đường-lạ", None),
    ],
)
def test_cat_tien_to_khoa(path: str, expected: str | None) -> None:
    assert strip_key_prefix(path, KEY) == expected


def test_bearer() -> None:
    assert bearer_ok([(b"Authorization", f"Bearer {KEY}".encode())], KEY)
    assert not bearer_ok([(b"authorization", b"Bearer EMPTY")], KEY)
    assert not bearer_ok([], KEY)


async def _call(path: str, headers: list[tuple[bytes, bytes]] | None = None):
    seen: list[dict] = []
    sent: list[dict] = []

    async def app(scope, receive, send):
        seen.append(dict(scope))

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "path": path, "raw_path": path.encode(), "headers": headers or []}
    await TokenGuard(app)(scope, None, send)
    return scope, seen, sent


@pytest.fixture(autouse=True)
def _key_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", KEY)


async def test_guard_cho_qua_reranker_mang_khoa_va_cat_tien_to() -> None:
    scope, seen, sent = await _call(f"/{KEY}/rerank")
    assert [s["path"] for s in seen] == ["/rerank"]
    assert seen[0]["raw_path"] == b"/rerank"
    # sửa tại chỗ để access log của uvicorn không ghi khóa
    assert scope["path"] == "/rerank" and not sent


async def test_guard_cho_qua_llm_co_bearer() -> None:
    _, seen, _ = await _call("/v1/chat/completions", [(b"authorization", f"Bearer {KEY}".encode())])
    assert [s["path"] for s in seen] == ["/v1/chat/completions"]


@pytest.mark.parametrize("path", ["/rerank", "/invocations", "/health", "/v1/models"])
async def test_guard_chan_request_khong_khoa(path: str) -> None:
    _, seen, sent = await _call(path, [(b"authorization", b"Bearer EMPTY")])
    assert not seen
    assert sent[0]["status"] == 401


async def test_guard_cho_qua_lifespan() -> None:
    seen: list[str] = []

    async def app(scope, receive, send):
        seen.append(scope["type"])

    await TokenGuard(app)({"type": "lifespan"}, None, None)
    assert seen == ["lifespan"]
