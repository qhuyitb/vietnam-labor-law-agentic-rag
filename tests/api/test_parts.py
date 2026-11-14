"""Các phần nhỏ của API: rate limiter, đếm token, IP sau Cloudflare Tunnel."""

from __future__ import annotations

import redis
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult
from starlette.requests import Request

from lawrag.api.deps import client_ip
from lawrag.api.querylog import UsageCounter
from lawrag.api.ratelimit import MemoryRateLimiter, NoLimit, RedisRateLimiter, make_rate_limiter


class Clock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def test_memory_limiter_dem_theo_cua_so_va_khoa() -> None:
    clock = Clock(100.0)
    limiter = MemoryRateLimiter(2, 60, clock=clock)
    assert limiter.hit("a").allowed and limiter.hit("a").allowed
    blocked = limiter.hit("a")
    assert not blocked.allowed and blocked.retry_after_s == 20
    assert limiter.hit("b").allowed
    clock.now = 120.0  # sang cửa sổ mới
    assert limiter.hit("a").allowed


class StubRedis:
    def __init__(self, fail: bool = False) -> None:
        self.counts: dict[str, int] = {}
        self.expires: dict[str, int] = {}
        self.fail = fail

    def incr(self, name: str) -> int:
        if self.fail:
            raise redis.ConnectionError("Redis tắt")
        self.counts[name] = self.counts.get(name, 0) + 1
        return self.counts[name]

    def expire(self, name: str, seconds: int) -> None:
        self.expires[name] = seconds

    def ttl(self, name: str) -> int:
        return 7


def test_redis_limiter_dat_han_o_lan_dau_va_tra_ttl_khi_vuot() -> None:
    client = StubRedis()
    limiter = RedisRateLimiter(client, 1, 60)
    assert limiter.hit("s:x").allowed
    [name] = client.expires
    assert name.startswith("lawrag:rl:s:x:") and client.expires[name] == 60
    blocked = limiter.hit("s:x")
    assert not blocked.allowed and blocked.retry_after_s == 7


def test_redis_loi_thi_cho_qua() -> None:
    assert RedisRateLimiter(StubRedis(fail=True), 1, 60).hit("s:x").allowed


def test_chon_limiter_theo_cau_hinh() -> None:
    assert isinstance(make_rate_limiter("redis://localhost:6379/0", 0, 60), NoLimit)
    assert isinstance(make_rate_limiter("", 5, 60), MemoryRateLimiter)
    assert isinstance(make_rate_limiter("redis://localhost:6379/0", 5, 60), RedisRateLimiter)


def test_usage_counter_cong_token_tu_usage_metadata() -> None:
    usage = UsageCounter()
    message = AIMessage(
        content="x", usage_metadata={"input_tokens": 120, "output_tokens": 30, "total_tokens": 150}
    )
    usage.on_llm_end(LLMResult(generations=[[ChatGeneration(message=message)]]))
    usage.on_llm_end(
        LLMResult(
            generations=[[ChatGeneration(message=AIMessage(content="y"))]],
            llm_output={"token_usage": {"prompt_tokens": 10, "completion_tokens": 5}},
        )
    )
    assert (usage.llm_calls, usage.prompt_tokens, usage.completion_tokens) == (2, 130, 35)


def _request(headers: dict[str, str]) -> Request:
    return Request(
        {
            "type": "http",
            "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
            "client": ("127.0.0.1", 5000),
        }
    )


def test_chi_doc_ip_tu_header_khi_bat_trust_proxy() -> None:
    headers = {"CF-Connecting-IP": "203.0.113.5", "X-Forwarded-For": "198.51.100.1, 10.0.0.1"}
    assert client_ip(_request(headers), trust_proxy=False) == "127.0.0.1"
    assert client_ip(_request(headers), trust_proxy=True) == "203.0.113.5"
    xff = {"X-Forwarded-For": "198.51.100.1, 10.0.0.1"}
    assert client_ip(_request(xff), trust_proxy=True) == "198.51.100.1"
    assert client_ip(_request({}), trust_proxy=True) == "127.0.0.1"


def test_ma_loi_ghi_vao_query_logs() -> None:
    import httpx
    import openai

    from lawrag.api.runtime import ServiceError, error_code

    request = httpx.Request("POST", "http://gpu/v1/chat/completions")
    assert error_code(openai.APITimeoutError(request=request)) == "llm_timeout"
    assert error_code(openai.APIConnectionError(request=request)) == "llm_down"
    assert error_code(ValueError("lỗi code")) == "internal"
    # Lỗi gốc nằm trong ServiceError bọc ngoài (graph chưa dựng được)
    try:
        try:
            raise ConnectionError("reranker tắt")
        except ConnectionError as inner:
            raise ServiceError(503, "chưa dựng được graph") from inner
    except ServiceError as outer:
        assert error_code(outer) == "dependency_down"


def test_do_chinh_xac_cua_as_of() -> None:
    from datetime import date

    from lawrag.api.schemas import as_of_precision

    day = date(2024, 7, 1)
    assert as_of_precision({"question": "Ngày 01/07/2024 lương?"}, day) == "day"
    assert as_of_precision({"question": "Tháng 7/2024 lương?"}, day) == "month"
    assert as_of_precision({"question": "Năm 2024 lương?"}, date(2024, 1, 1)) == "year"
    # Ngày do LLM điền (chỉ giữ năm), regex không thấy trong câu hỏi: 01/01 là "year"
    assert as_of_precision({"question": "Hồi đó lương?"}, date(2019, 1, 1)) == "year"
    assert as_of_precision({"question": "Hồi đó lương?"}, day) == "day"
    assert as_of_precision({"question": "Lương?"}, None) is None


def test_phep_tinh_trong_answer_kem_dieu_luat() -> None:
    from lawrag.agent.state import Calculation, new_state
    from lawrag.api.schemas import answer_from_state
    from lawrag.tools.base import Passage

    p = Passage(
        passage_id="139264:98",
        doc_id="139264",
        doc_num="45/2019/QH14",
        doc_title="Bộ luật Lao động",
        level="article",
        article_number="98",
        citation="Điều 98 Bộ luật Lao động 45/2019/QH14",
        text="Tiền lương làm thêm giờ...",
    )
    state = new_state("Làm thêm giờ?")
    state["outcome"] = "answered"
    state["final_answer"] = "Ít nhất 150%."
    state["context"] = [p]
    state["calculations"] = [
        Calculation(
            expression="luong * 1.5",
            variables={"luong": 100.0},
            passage_id=p.passage_id,
            doc_id="139264",
            result_text="150",
        ),
        Calculation(  # đoạn không còn trong ngữ cảnh: vẫn trả phép tính, thiếu tên Điều
            expression="a + b",
            variables={"a": 1.0, "b": 2.0},
            passage_id="khong-co:1",
            doc_id="x",
            result_text="3",
        ),
    ]
    out = answer_from_state("s1", state)
    assert [(c.expression, c.inputs, c.result, c.doc_id) for c in out.calculations] == [
        ("luong * 1.5", {"luong": 100.0}, "150", "139264"),
        ("a + b", {"a": 1.0, "b": 2.0}, "3", "x"),
    ]
    assert out.calculations[0].citation == p.citation and out.calculations[1].citation is None
