"""Locust đo tải API (deviation #24): p50/p95 độ trễ và throughput theo số người hỏi đồng thời.

Chạy trong container `locustio/locust` (profile `loadtest`, `make loadtest`), không import ở đâu
khác trong `lawrag` vì venv của dự án không cài locust. Mỗi user ảo lặp: lấy ngẫu nhiên một câu của
split `LOADTEST_SPLIT` trong bộ kiểm thử, hỏi với một `session_id` mới, chờ `LOADTEST_WAIT_S` giây.

- `LOADTEST_ENDPOINT=invoke` (mặc định): `POST /invoke`, đo tới khi có `Answer`.
- `LOADTEST_ENDPOINT=stream`: `POST /stream`, đọc hết luồng SSE tới sự kiện `result`/`error`, nên
  độ trễ là của cả câu trả lời chứ không chỉ tới lúc nhận header.

Lỗi: mã khác 200, hoặc luồng SSE kết thúc bằng `error`. Câu trả lời `outcome` nào cũng là thành công;
số theo outcome xem ở metric `lawrag_questions_total` (Grafana) hoặc `query_logs`.
"""

from __future__ import annotations

import json
import os
import random
import uuid

from locust import HttpUser, constant, task

QUESTIONS_FILE = os.environ.get("LOADTEST_QUESTIONS", "data/testset/questions.jsonl")
SPLIT = os.environ.get("LOADTEST_SPLIT", "dev")
ENDPOINT = os.environ.get("LOADTEST_ENDPOINT", "invoke")
WAIT_S = float(os.environ.get("LOADTEST_WAIT_S", "1"))
# Câu chạy đủ vòng truy xuất có thể quá 2 phút khi GPU đang nghẽn
TIMEOUT_S = float(os.environ.get("LOADTEST_TIMEOUT_S", "300"))


def load_questions(path: str, split: str) -> list[str]:
    """Câu hỏi của một split (`dev`/`test`/`all`) trong file JSONL của bộ kiểm thử."""
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    questions = [r["question"] for r in rows if split == "all" or r.get("split") == split]
    if not questions:
        raise SystemExit(f"không có câu nào của split {split!r} trong {path}")
    return questions


def last_sse_event(body: str) -> str | None:
    """Tên sự kiện SSE cuối cùng trong thân phản hồi (`result`, `error`...)."""
    events = [
        line[len("event:") :].strip() for line in body.splitlines() if line.startswith("event:")
    ]
    return events[-1] if events else None


QUESTIONS = load_questions(QUESTIONS_FILE, SPLIT)


class Asker(HttpUser):
    wait_time = constant(WAIT_S)

    @task
    def ask(self) -> None:
        body = {"question": random.choice(QUESTIONS), "session_id": f"load-{uuid.uuid4().hex}"}
        if ENDPOINT == "stream":
            with self.client.post(
                "/stream", json=body, timeout=TIMEOUT_S, catch_response=True, name="/stream"
            ) as r:
                if r.status_code != 200:
                    r.failure(f"HTTP {r.status_code}")
                elif last_sse_event(r.text) != "result":
                    r.failure(f"luồng SSE kết thúc bằng {last_sse_event(r.text)!r}")
            return
        with self.client.post(
            "/invoke", json=body, timeout=TIMEOUT_S, catch_response=True, name="/invoke"
        ) as r:
            if r.status_code != 200:
                r.failure(f"HTTP {r.status_code}: {r.text[:200]}")
