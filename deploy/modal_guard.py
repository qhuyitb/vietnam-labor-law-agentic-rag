"""Phần thuần của Modal app `modal_gpu.py` và `modal_judge.py`: lệnh vLLM, chờ server sẵn sàng và
middleware chặn request không có khóa.

Tách khỏi `modal_gpu.py` vì hai lý do: tiến trình vLLM trong container import middleware theo đường
dẫn `modal_guard.TokenGuard` (cờ `--middleware`), và test offline chạy được mà không cần cài `modal`.

Khóa là `LLM_API_KEY` (Modal Secret `lawrag-gpu`, cùng giá trị với `LLM_API_KEY` ở máy cá nhân).
Một request qua được `TokenGuard` khi:

    header `Authorization: Bearer <khóa>`   client LLM (ChatOpenAI, `/ready` của API) đã gửi sẵn
    đường dẫn bắt đầu bằng `/<khóa>`         client reranker không gửi header nào, nên `RERANKER_URL`
                                            mang khóa trong đường dẫn: `https://...modal.run/<khóa>`;
                                            middleware cắt tiền tố rồi chuyển `/rerank`, `/health` cho vLLM

Còn lại trả 401. Không có middleware này thì URL `*.modal.run` mở cho mọi người: vLLM `--api-key` chỉ
chặn đường dẫn `/v1/...`, còn `/rerank`, `/invocations`, `/tokenize` vẫn gọi được không cần khóa.
"""

from __future__ import annotations

import hmac
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable, Iterable, MutableMapping
from typing import Any

# Giống hệt lệnh self-host trên Vast (docs/notes/vllm-on-gpu.md mục 4 và 5c, cấu hình đo chính
# docs/results/freeze-20261122.md): LLM 0,80 VRAM rồi reranker 0,08 trên cùng card 24 GB.
VLLM_IMAGE = "vllm/vllm-openai:v0.11.0"
LLM_MODEL = "Qwen/Qwen3-14B-AWQ"
RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"
LLM_PORT = 8000
RERANK_PORT = 8081
LLM_GPU_MEMORY = "0.80"
RERANK_GPU_MEMORY = "0.08"

# Judge Qwen3-32B-AWQ (deviation #79, `modal_judge.py`), một mình một card L40S 48 GB. Request chấm
# lớn nhất khoảng 22k token (40k ký tự ngữ cảnh ~16k token, câu hỏi ~5k, đầu ra < 1k), nên dùng
# đủ 32k context gốc của Qwen3. Trọng số ~19 GB, phần còn lại của 0,92 VRAM là KV cache (~90k
# token, đủ cho 4 request song song của `--workers 4`).
JUDGE_MODEL = "Qwen/Qwen3-32B-AWQ"
JUDGE_PORT = 8000
JUDGE_MAX_MODEL_LEN = "32768"
JUDGE_GPU_MEMORY = "0.92"

KEY_ENV = "LLM_API_KEY"
# Khóa ngắn hơn thế này (ví dụ "EMPTY" của .env.example) thì không bật server, vì URL là công khai
MIN_KEY_LEN = 16
GUARD = "modal_guard.TokenGuard"

Scope = MutableMapping[str, Any]
ASGIApp = Callable[[Scope, Callable[[], Awaitable[Any]], Callable[[Any], Awaitable[None]]], Any]


def _server(model: str) -> list[str]:
    return ["python3", "-m", "vllm.entrypoints.openai.api_server", "--model", model]


def llm_command() -> list[str]:
    """Lệnh vLLM của Qwen3-14B-AWQ. Khóa `--api-key` truyền qua biến `VLLM_API_KEY` (vLLM đọc biến
    này khi không có cờ), để khóa không nằm trong danh sách tiến trình và log in lệnh."""
    return [
        *_server(LLM_MODEL),
        "--max-model-len",
        "16384",
        "--enable-auto-tool-choice",
        "--tool-call-parser",
        "hermes",
        "--enable-prefix-caching",
        "--gpu-memory-utilization",
        LLM_GPU_MEMORY,
        "--host",
        "0.0.0.0",
        "--port",
        str(LLM_PORT),
        "--middleware",
        GUARD,
    ]


def judge_command() -> list[str]:
    """Lệnh vLLM của judge. Thinking tắt theo từng request (`chat_template_kwargs`), không cần
    reasoning parser; khóa qua biến `VLLM_API_KEY` như `llm_command`."""
    return [
        *_server(JUDGE_MODEL),
        "--max-model-len",
        JUDGE_MAX_MODEL_LEN,
        "--enable-prefix-caching",
        "--gpu-memory-utilization",
        JUDGE_GPU_MEMORY,
        "--host",
        "0.0.0.0",
        "--port",
        str(JUDGE_PORT),
        "--middleware",
        GUARD,
    ]


def wait_ready(proc: subprocess.Popen, port: int, key: str, timeout_s: float) -> None:
    """Chờ `GET /health` trả 200; tiến trình vLLM chết giữa chừng thì báo lỗi ngay."""
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/health", headers={"Authorization": f"Bearer {key}"}
    )
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(
                f"vLLM cổng {port} thoát với mã {proc.returncode}, xem log phía trên"
            )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                if response.status == 200:
                    return
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            pass
        time.sleep(5)
    raise TimeoutError(f"vLLM cổng {port} chưa sẵn sàng sau {timeout_s / 60:.0f} phút")


def rerank_command() -> list[str]:
    """Lệnh vLLM của reranker (`RERANKER_BACKEND=vllm`, deviation #53)."""
    return [
        *_server(RERANKER_MODEL),
        "--task",
        "score",
        "--gpu-memory-utilization",
        RERANK_GPU_MEMORY,
        "--host",
        "0.0.0.0",
        "--port",
        str(RERANK_PORT),
        "--middleware",
        GUARD,
    ]


def read_key(environ: MutableMapping[str, str] | None = None) -> str:
    """Khóa từ Secret; thiếu hoặc quá ngắn thì dừng hẳn thay vì mở endpoint không khóa."""
    key = (environ if environ is not None else os.environ).get(KEY_ENV, "")
    if len(key) < MIN_KEY_LEN:
        raise RuntimeError(
            f"{KEY_ENV} trong Modal Secret thiếu hoặc ngắn hơn {MIN_KEY_LEN} ký tự; "
            "tạo lại bằng openssl rand -hex 24 (docs/huong-dan-chay.md mục 3.7.2)"
        )
    return key


def strip_key_prefix(path: str, key: str) -> str | None:
    """`/<khóa>/rerank` -> `/rerank`; đường dẫn không mang khóa thì trả None."""
    prefix = f"/{key}"
    head, rest = path[: len(prefix)], path[len(prefix) :]
    # So bytes: compare_digest không nhận str có ký tự ngoài ASCII (đường dẫn lạ ai đó gửi tới)
    if not hmac.compare_digest(head.encode(), prefix.encode()) or (
        rest and not rest.startswith("/")
    ):
        return None
    return rest or "/"


def bearer_ok(headers: Iterable[tuple[bytes, bytes]], key: str) -> bool:
    expected = f"Bearer {key}".encode()
    return any(
        name.lower() == b"authorization" and hmac.compare_digest(value, expected)
        for name, value in headers
    )


class TokenGuard:
    """Middleware ASGI thuần, vLLM gắn bằng `--middleware modal_guard.TokenGuard`.

    vLLM gắn nó sau middleware xác thực của chính vLLM nên nó chạy trước: cắt tiền tố khóa xong thì
    `--api-key` của vLLM thấy đường dẫn gốc.
    """

    def __init__(self, app: ASGIApp):
        self.app = app
        self.key = read_key()

    async def __call__(self, scope: Scope, receive: Any, send: Any) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        stripped = strip_key_prefix(scope["path"], self.key)
        if stripped is not None:
            # Sửa tại chỗ chứ không chép scope: access log của uvicorn đọc đúng dict này, nên log
            # container ghi `/rerank` chứ không ghi khóa.
            scope["path"] = stripped
            scope["raw_path"] = stripped.encode()
        elif not bearer_ok(scope.get("headers", []), self.key):
            await _deny(scope, send)
            return
        await self.app(scope, receive, send)


async def _deny(scope: Scope, send: Any) -> None:
    if scope["type"] == "websocket":
        await send({"type": "websocket.close", "code": 1008})
        return
    body = json.dumps({"error": "unauthorized"}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 401,
            "headers": [(b"content-type", b"application/json")],
        }
    )
    await send({"type": "http.response.body", "body": body})
