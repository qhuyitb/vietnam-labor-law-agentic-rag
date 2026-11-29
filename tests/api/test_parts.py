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

    def get(self, name: str) -> int | None:
        if self.fail:
            raise redis.ConnectionError("Redis tắt")
        return self.counts.get(name)

    def decr(self, name: str) -> int:
        # DECR của Redis không đụng tới TTL: không chạm `expires`
        self.counts[name] = self.counts.get(name, 0) - 1
        return self.counts[name]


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


def test_memory_limiter_dem_luot_con_lai_va_hoan_luot() -> None:
    """#159: `remaining` sau mỗi lượt; `refund` trả một lượt, không xuống dưới 0, không lùi cửa sổ."""
    clock = Clock(100.0)
    limiter = MemoryRateLimiter(2, 60, clock=clock)
    assert limiter.hit("g").remaining == 1
    assert limiter.hit("g").remaining == 0
    blocked = limiter.hit("g")
    assert not blocked.allowed and blocked.remaining == 0
    limiter.refund("g")  # lượt bị chặn vẫn đã đếm: còn 2, chưa được hỏi
    limiter.refund("g")
    assert limiter.hit("g").allowed
    for _ in range(5):
        limiter.refund("other")  # khóa chưa đếm: không âm
    assert limiter.hit("other").remaining == 1
    clock.now = 125.0  # cửa sổ vẫn kết thúc ở giây 120 như cũ: sang cửa sổ mới thì đủ lượt
    assert limiter.hit("g").remaining == 1


def test_redis_limiter_hoan_luot_khong_am_khong_doi_ttl() -> None:
    client = StubRedis()
    limiter = RedisRateLimiter(client, 2, 60)
    assert limiter.hit("g:x").remaining == 1
    [name] = client.expires
    limiter.refund("g:x")
    limiter.refund("g:x")  # đã về 0: không DECR tiếp
    assert client.counts[name] == 0 and client.expires == {name: 60}
    limiter.refund("g:y")  # khóa không có: không tạo khóa
    assert all(not n.startswith("lawrag:rl:g:y") for n in client.counts)
    RedisRateLimiter(StubRedis(fail=True), 1, 60).refund("g:x")  # Redis lỗi: không ném


def test_no_limit_khong_dem() -> None:
    limiter = NoLimit()
    assert limiter.hit("g").remaining is None
    limiter.refund("g")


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


def _law(doc_id: str, article: str, doc_num: str, title: str):
    from lawrag.tools.base import Passage

    return Passage(
        passage_id=f"{doc_id}:{article}",
        doc_id=doc_id,
        doc_num=doc_num,
        doc_title=title,
        level="article",
        article_number=article,
        citation=f"Điều {article} {title} {doc_num}",
        text="…",
    )


def test_no_basis_tach_van_ban_lien_quan_va_van_ban_chua_nap_khoi_cau_tra_loi() -> None:
    """Review #129 B1: chữ trong `final_answer` do chính `finalize` ghép; API bỏ hai danh sách đã
    thành trường riêng. State (run_baseline, bước chấm) vẫn giữ nguyên chữ."""
    from lawrag.agent.nodes.finalize import _no_basis
    from lawrag.agent.state import MissingDoc, new_state
    from lawrag.api.schemas import answer_from_state

    state = new_state("Hưởng chế độ gì?")
    state["context"] = [
        _law("139264", "98", "45/2019/QH14", "Bộ luật Lao động"),
        _law("139264", "99", "45/2019/QH14", "Bộ luật Lao động"),
        _law("183939", "3", "293/2025/NĐ-CP", "Nghị định 293/2025"),
    ]
    state["missing_docs"] = [
        MissingDoc(
            ref="12/2022/NĐ-CP",
            doc_num="12/2022/NĐ-CP",
            title="Nghị định xử phạt",
            url="https://vbpl.vn/x",
        )
    ]
    state.update(
        _no_basis(state, "Bản nháp có căn cứ một phần.", "mô hình báo ngữ cảnh không đủ căn cứ")
    )
    assert "Văn bản liên quan trong kho" in state["final_answer"]  # state giữ chữ đã ghép

    out = answer_from_state("s1", state)
    assert out.outcome == "no_basis"
    assert "Văn bản liên quan trong kho" not in out.final_answer
    assert "vbpl.vn" not in out.final_answer and "Bản nháp có căn cứ một phần." in out.final_answer
    assert [(d.doc_id, d.doc_num) for d in out.related_docs] == [
        ("139264", "45/2019/QH14"),
        ("183939", "293/2025/NĐ-CP"),
    ]
    assert [(m.doc_num, m.url) for m in out.missing_docs] == [
        ("12/2022/NĐ-CP", "https://vbpl.vn/x")
    ]


def test_cau_tra_loi_cu_luu_related_docs_dang_chuoi_van_doc_duoc() -> None:
    from lawrag.api.schemas import Answer

    old = Answer.model_validate_json(
        '{"session_id": "s", "outcome": "no_basis", "final_answer": "…", "related_docs": ["45/2019/QH14"]}'
    )
    assert [(d.doc_id, d.doc_num) for d in old.related_docs] == [(None, "45/2019/QH14")]
    assert old.missing_docs == []
