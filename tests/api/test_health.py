"""`/health` và `/ready` (C1, review #132): probe giả và `httpx.MockTransport`, không gọi ra ngoài."""

from __future__ import annotations

import time

import httpx
from tests.agent.fakes import settings
from tests.api.helpers import make_client, memory_engine

from lawrag.api.health import (
    Check,
    llm_probe,
    postgres_probe,
    qdrant_probe,
    readiness,
    redis_probe,
    reranker_probe,
)
from lawrag.api.runtime import QdrantInfo


def ok() -> Check:
    return Check(ok=True)


def down() -> Check:
    raise ConnectionError("connection refused")


def test_health_khong_goi_dich_vu_nao() -> None:
    client, _ = make_client([], probes={"llm": down})
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_ready_du_dich_vu_thi_200_ok() -> None:
    client, _ = make_client([], probes={"postgres": ok, "llm": ok})
    r = client.get("/ready")
    body = r.json()
    assert r.status_code == 200 and body["status"] == "ok"
    assert set(body["checks"]) == {"postgres", "llm"}
    assert all(c["ok"] and c["latency_ms"] is not None for c in body["checks"].values())


def test_ready_thieu_llm_thi_503_kem_ly_do() -> None:
    client, _ = make_client([], probes={"postgres": ok, "llm": down})
    r = client.get("/ready")
    body = r.json()
    assert r.status_code == 503 and body["status"] == "down"
    assert body["checks"]["postgres"]["ok"] is True
    llm = body["checks"]["llm"]
    # Chỉ tên loại lỗi ra ngoài, không có thông điệp của driver
    assert llm["ok"] is False and llm["required"] is True and llm["detail"] == "ConnectionError"


def test_ready_chi_redis_loi_thi_van_tra_loi_duoc() -> None:
    # Redis chỉ giữ bộ đếm rate limit (lỗi thì cho qua), nên thiếu nó vẫn là 200, trạng thái degraded
    client, _ = make_client([], probes={"postgres": ok, "redis": down})
    r = client.get("/ready")
    body = r.json()
    assert r.status_code == 200 and body["status"] == "degraded"
    assert body["checks"]["redis"] == {
        "ok": False,
        "required": False,
        "latency_ms": body["checks"]["redis"]["latency_ms"],
        "detail": "ConnectionError",
    }


def test_probe_treo_bi_cat_o_timeout() -> None:
    def hang() -> Check:
        time.sleep(1.0)
        return Check(ok=True)

    start = time.perf_counter()
    out = readiness({"qdrant": hang, "postgres": ok}, timeout_s=0.2)
    assert time.perf_counter() - start < 0.9  # không chờ probe treo chạy xong
    assert out.status == "down"
    assert out.checks["qdrant"].ok is False and "0.2 giây" in (out.checks["qdrant"].detail or "")
    assert out.checks["postgres"].ok is True


# --- từng probe ---


def models_transport(status: int = 200, ids: tuple[str, ...] = ()) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/models")
        assert request.headers["authorization"] == "Bearer EMPTY"
        return httpx.Response(status, json={"data": [{"id": i} for i in ids]})

    return httpx.MockTransport(handler)


def test_llm_probe_kiem_mo_hinh_duoc_phuc_vu() -> None:
    s = settings(llm_base_url="http://gpu:8000/v1", llm_model="Qwen/Qwen3-14B-AWQ")
    assert llm_probe(s, transport=models_transport(ids=("Qwen/Qwen3-14B-AWQ",))).ok
    other = llm_probe(s, transport=models_transport(ids=("Qwen/Qwen3-32B-AWQ",)))
    assert not other.ok and "Qwen/Qwen3-14B-AWQ" in (other.detail or "")
    failed = llm_probe(s, transport=models_transport(status=502))
    assert not failed.ok and "502" in (failed.detail or "")
    # Cổng của LLM_BASE_URL do chương trình khác giữ, trả HTML: báo rõ, không ném JSONDecodeError
    html = httpx.MockTransport(lambda request: httpx.Response(200, text="<html>hello</html>"))
    wrong = llm_probe(s, transport=html)
    assert not wrong.ok and "không trả JSON" in (wrong.detail or "")


def test_reranker_probe_theo_backend() -> None:
    assert reranker_probe(settings(reranker_backend="local")).ok

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/health"
        return httpx.Response(200)

    tei = settings(reranker_backend="tei", reranker_url="http://gpu:8081")
    assert reranker_probe(tei, transport=httpx.MockTransport(handler)).ok
    dead = httpx.MockTransport(lambda request: httpx.Response(503))
    assert not reranker_probe(tei, transport=dead).ok


def test_qdrant_probe() -> None:
    assert qdrant_probe(lambda: QdrantInfo(points=32729, status="green")).ok
    assert not qdrant_probe(lambda: None).ok
    empty = qdrant_probe(lambda: QdrantInfo(points=0, status="green"))
    assert not empty.ok and "make index" in (empty.detail or "")


def test_redis_probe() -> None:
    blank = redis_probe("")
    assert blank.ok and blank.required is False

    class StubRedis:
        def ping(self) -> bool:
            return True

    assert redis_probe("redis://x:6379/0", client_factory=lambda url, **kw: StubRedis()).ok


def test_postgres_probe_chay_select_1() -> None:
    assert postgres_probe(memory_engine()).ok


def test_probe_loi_khong_lo_dia_chi_noi_bo_ra_ngoai() -> None:
    # Review #129 vòng 2: /ready không cần đăng nhập, lỗi của driver có địa chỉ và cổng nội bộ
    def leaky() -> Check:
        raise ConnectionError('connection to server at "127.0.0.1", port 55432 failed: refused')

    client, _ = make_client([], probes={"postgres": leaky, "llm": ok})
    r = client.get("/ready")
    assert r.status_code == 503
    assert "127.0.0.1" not in r.text and "55432" not in r.text
    assert r.json()["checks"]["postgres"]["detail"] == "ConnectionError"
