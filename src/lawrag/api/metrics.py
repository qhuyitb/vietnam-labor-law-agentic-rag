"""Metrics Prometheus của API (`GET /metrics`, deviation #24): chỉ bật đọc trong buổi đo tải.

- Metric HTTP chuẩn (số request, histogram độ trễ theo route và mã trả về) do
  `prometheus-fastapi-instrumentator` sinh.
- Hai metric riêng theo câu hỏi, ghi ở `api/chat.py` khi một lượt kết thúc, nên `/stream` cũng được
  đo hết (metric HTTP chỉ đo tới lúc trả header của luồng SSE).

`/metrics` không nằm trong allowlist của proxy giao diện (web/), API chỉ nghe 127.0.0.1 trên máy, nên
từ Internet không đọc được; Prometheus scrape trong mạng compose.
"""

from __future__ import annotations

from fastapi import FastAPI
from prometheus_client import Counter, Histogram
from prometheus_fastapi_instrumentator import Instrumentator

# Định nghĩa một lần ở mức module: registry của prometheus_client là toàn cục, đăng ký lại cùng tên
# (mỗi lần `create_app` trong test) sẽ lỗi trùng.
QUESTIONS = Counter(
    "lawrag_questions_total",
    "Lượt hỏi đã kết thúc. kind: question (câu mới) hoặc resume (câu bổ sung sau khi hệ thống hỏi "
    "lại); outcome: answered, clarify, refused, no_basis, hoặc error khi lượt chạy lỗi.",
    ["kind", "outcome"],
)
QUESTION_SECONDS = Histogram(
    "lawrag_question_seconds",
    "Độ trễ một lượt hỏi chạy xong (không gồm lượt lỗi), từ lúc nhận request tới khi có câu trả "
    "lời hoặc câu hỏi lại; câu có hỏi lại thì lượt đầu và lượt bổ sung đo riêng.",
    ["kind"],
    buckets=(1, 2, 5, 10, 15, 20, 30, 45, 60, 90, 120, 180, 300),
)


def _kind(resumed: bool) -> str:
    return "resume" if resumed else "question"


def observe_answer(*, resumed: bool, outcome: str | None, seconds: float) -> None:
    """Một lượt chạy xong: đếm theo outcome và ghi độ trễ."""
    kind = _kind(resumed)
    QUESTIONS.labels(kind=kind, outcome=outcome or "unknown").inc()
    QUESTION_SECONDS.labels(kind=kind).observe(seconds)


def observe_failure(*, resumed: bool) -> None:
    """Một lượt chạy lỗi (GPU tắt, Qdrant lỗi...): chỉ đếm, không ghi độ trễ."""
    QUESTIONS.labels(kind=_kind(resumed), outcome="error").inc()


def instrument(app: FastAPI) -> None:
    """Gắn middleware đo HTTP và mở `GET /metrics` (không vào OpenAPI)."""
    Instrumentator(excluded_handlers=["/metrics", "/health", "/ready"]).instrument(app).expose(
        app, include_in_schema=False
    )
