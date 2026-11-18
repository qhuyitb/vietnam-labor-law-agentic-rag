"""Kiểm sức khỏe cho Docker healthcheck, `make demo-fallback` và trang tổng quan quản trị (C1, review #132).

- `GET /health`: liveness, tiến trình còn sống là 200; không gọi gì ra ngoài.
- `GET /ready`: readiness, gọi nhẹ từng dịch vụ phụ thuộc (PostgreSQL, Redis, Qdrant, LLM, reranker),
  mỗi cái có timeout ngắn và chạy song song nên tổng thời gian không quá `READY_TIMEOUT_S`. Thiếu dịch
  vụ bắt buộc (PostgreSQL, Qdrant, LLM, reranker ngoài tiến trình) thì 503 kèm trạng thái từng phần;
  Redis chỉ giữ bộ đếm rate limit (lỗi thì cho qua) nên không bắt buộc. Không cần đăng nhập, vì
  Docker và script không có cookie; thân phản hồi không chứa địa chỉ hay khóa nào.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from typing import Any, Literal

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import Engine, text

from lawrag.api.deps import runtime_of
from lawrag.config import Settings

log = logging.getLogger(__name__)

router = APIRouter(tags=["health"])

# Giây chờ tối đa cho mỗi lần gọi dịch vụ phụ thuộc, và cho cả lượt /ready (các probe chạy song song)
READY_TIMEOUT_S = 3.0


@dataclass(frozen=True)
class Check:
    """Kết quả một probe: sống hay không, có bắt buộc để trả lời câu hỏi không, và một dòng giải thích."""

    ok: bool
    required: bool = True
    detail: str | None = None


Probe = Callable[[], Check]


class CheckOut(BaseModel):
    ok: bool
    required: bool
    latency_ms: int | None = None
    detail: str | None = None


class ReadyOut(BaseModel):
    # ok: mọi dịch vụ sống; degraded: chỉ dịch vụ không bắt buộc (Redis) lỗi, vẫn trả lời được;
    # down: thiếu dịch vụ bắt buộc, câu hỏi sẽ nhận 503
    status: Literal["ok", "degraded", "down"]
    checks: dict[str, CheckOut]


# --- probe cho từng dịch vụ ---


def postgres_probe(engine: Engine) -> Check:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return Check(ok=True)


def redis_probe(url: str, *, client_factory: Callable[..., Any] | None = None) -> Check:
    """Redis trống trong cấu hình là đếm rate limit trong tiến trình: không có gì để kiểm."""
    if not url:
        return Check(
            ok=True, required=False, detail="không cấu hình, đếm rate limit trong tiến trình"
        )
    if client_factory is None:
        import redis

        client_factory = redis.Redis.from_url
    client = client_factory(
        url, socket_timeout=READY_TIMEOUT_S, socket_connect_timeout=READY_TIMEOUT_S
    )
    client.ping()
    return Check(ok=True, required=False)


def qdrant_probe(info: Callable[[], Any]) -> Check:
    """Dùng lại `Runtime.qdrant_info` (đọc collection; lỗi thì None)."""
    got = info()
    if got is None:
        return Check(
            ok=False, detail="không đọc được collection (Qdrant tắt hoặc chưa đánh chỉ mục)"
        )
    if got.points == 0:
        return Check(ok=False, detail="collection rỗng, chạy make index")
    return Check(ok=True, detail=f"{got.points} point, trạng thái {got.status}")


def llm_probe(settings: Settings, *, transport: httpx.BaseTransport | None = None) -> Check:
    """`GET /models` của server OpenAI-compatible (vLLM, OpenRouter) và xem `LLM_MODEL` có được phục vụ."""
    base = settings.llm_base_url.rstrip("/")
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"} if settings.llm_api_key else {}
    with httpx.Client(timeout=READY_TIMEOUT_S, transport=transport) as client:
        r = client.get(f"{base}/models", headers=headers)
    if r.status_code >= 400:
        return Check(ok=False, detail=f"/models trả HTTP {r.status_code}")
    try:
        body = r.json()
    except ValueError:
        # Có dịch vụ khác nghe ở cổng này (không phải vLLM): báo rõ thay vì lỗi JSONDecodeError
        return Check(
            ok=False, detail="/models không trả JSON; LLM_BASE_URL có trỏ đúng vLLM không?"
        )
    data = body.get("data") if isinstance(body, dict) else None
    served = [m.get("id") for m in (data or []) if isinstance(m, dict)]
    if settings.llm_model not in served:
        return Check(ok=False, detail=f"server không phục vụ mô hình {settings.llm_model}")
    return Check(ok=True, detail=settings.llm_model)


def reranker_probe(settings: Settings, *, transport: httpx.BaseTransport | None = None) -> Check:
    """Reranker trong tiến trình (`local`) nạp lười ở câu hỏi đầu, không có gì để gọi; TEI và vLLM đều
    có `GET /health`."""
    if settings.reranker_backend == "local":
        return Check(ok=True, detail="chạy trong tiến trình")
    base = settings.reranker_url.rstrip("/")
    with httpx.Client(timeout=READY_TIMEOUT_S, transport=transport) as client:
        r = client.get(f"{base}/health")
    if r.status_code >= 400:
        return Check(ok=False, detail=f"/health trả HTTP {r.status_code}")
    return Check(ok=True, detail=settings.reranker_backend)


def default_probes(
    settings: Settings, engine: Engine, qdrant: Callable[[], Any]
) -> dict[str, Probe]:
    return {
        "postgres": lambda: postgres_probe(engine),
        "redis": lambda: redis_probe(settings.redis_url),
        "qdrant": lambda: qdrant_probe(qdrant),
        "llm": lambda: llm_probe(settings),
        "reranker": lambda: reranker_probe(settings),
    }


# --- gộp kết quả ---

# Redis là dịch vụ duy nhất không bắt buộc; lỗi của nó cũng phải ghi `required=False`
_OPTIONAL = frozenset({"redis"})


def _run(name: str, probe: Probe) -> CheckOut:
    start = time.perf_counter()
    try:
        check = probe()
    except Exception as exc:
        # Chi tiết đầy đủ chỉ ở log: `str(exc)` của driver có địa chỉ và cổng nội bộ, mà /ready không
        # cần đăng nhập (review #129, vòng 2). Ra ngoài chỉ có tên loại lỗi.
        log.warning("probe %s lỗi", name, exc_info=True)
        check = Check(ok=False, required=name not in _OPTIONAL, detail=type(exc).__name__)
    return CheckOut(
        ok=check.ok,
        required=check.required,
        latency_ms=int((time.perf_counter() - start) * 1000),
        detail=check.detail,
    )


def readiness(probes: dict[str, Probe], timeout_s: float = READY_TIMEOUT_S) -> ReadyOut:
    """Chạy mọi probe song song; cái nào quá `timeout_s` thì ghi là không sống, không chờ nó."""
    checks: dict[str, CheckOut] = {}
    # Không dùng `with`: thoát khối `with` là chờ mọi luồng xong, một dịch vụ treo sẽ làm /ready treo
    # theo. Tắt pool không chờ; luồng treo tự kết thúc khi timeout riêng của probe (httpx, socket) hết.
    pool = ThreadPoolExecutor(max_workers=max(1, len(probes)), thread_name_prefix="ready")
    try:
        futures = {name: pool.submit(_run, name, probe) for name, probe in probes.items()}
        deadline = time.monotonic() + timeout_s
        for name, future in futures.items():
            try:
                checks[name] = future.result(timeout=max(0.0, deadline - time.monotonic()))
            except FutureTimeout:
                checks[name] = CheckOut(
                    ok=False,
                    required=name not in _OPTIONAL,
                    latency_ms=int(timeout_s * 1000),
                    detail=f"không trả lời trong {timeout_s:g} giây",
                )
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    if all(c.ok for c in checks.values()):
        status: Literal["ok", "degraded", "down"] = "ok"
    elif all(c.ok or not c.required for c in checks.values()):
        status = "degraded"
    else:
        status = "down"
    return ReadyOut(status=status, checks=checks)


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness: tiến trình nhận request là đủ. Không gọi dịch vụ nào."""
    return {"status": "ok"}


@router.get("/ready", response_model=ReadyOut, responses={503: {"model": ReadyOut}})
def ready(request: Request) -> JSONResponse:
    """Readiness: 200 khi trả lời được câu hỏi (`ok` hoặc `degraded`), 503 khi `down`."""
    out = readiness(runtime_of(request).probes)
    return JSONResponse(out.model_dump(), status_code=200 if out.status != "down" else 503)
