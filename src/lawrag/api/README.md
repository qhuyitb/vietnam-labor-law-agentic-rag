# `api` — backend FastAPI

Trả lời câu hỏi: **hệ thống được phục vụ qua HTTP thế nào?** Package này đóng gói graph agentic
(`agent/graph.py`, `build_agent_graph`) thành service HTTP cho giao diện Next.js (issue #119) và
trang quản trị. GĐ 5 trong `TODO.md`, issue #118.

## Module

| Module | Việc |
|---|---|
| `main.py` | `create_app(runtime)` dựng FastAPI app: CORS, handler lỗi chung, lifespan đóng pool khi tắt. `app` ở cuối module là app chạy thật (`uvicorn lawrag.api.main:app`). |
| `chat.py` | `POST /invoke`, `POST /stream` (SSE), `POST /resume`; rate limit trước khi chạy; ghi `query_logs` khi câu chạy xong. |
| `admin.py` | `GET /admin/escalations` (lọc, phân trang, CSV), `GET /admin/corpus-status`; cần mật khẩu. |
| `schemas.py` | Hợp đồng request/response: `AskRequest`, `ResumeRequest`, `Answer`, `CitationOut`, `ErrorOut`; `answer_from_state` dựng `Answer` từ state của graph. |
| `events.py` | `step_payload`: tóm gọn phần state một node vừa ghi thành sự kiện `step` của `/stream`. |
| `runtime.py` | `Runtime`: graph dựng lười, checkpointer `PostgresSaver` trên connection pool, engine PostgreSQL, rate limiter, callback Langfuse. `service_error` ánh xạ lỗi hạ tầng sang 502/503/504. |
| `querylog.py` | `UsageCounter` (callback đếm lượt gọi LLM và token), `write_query_log` ghi một dòng `query_logs`. |
| `ratelimit.py` | Rate limit cửa sổ cố định: Redis (dùng chung giữa các bản sao), in-memory (test, một bản sao). |

## Endpoint

| Endpoint | Việc |
|---|---|
| `POST /invoke` | Hỏi một câu, chờ câu trả lời đầy đủ (`Answer`). |
| `POST /stream` | Như `/invoke` nhưng trả Server-Sent Events: `step` sau mỗi node, cuối cùng `result` (`Answer`) hoặc `error` (`ErrorOut`). |
| `POST /resume` | Gửi câu người dùng trả lời cho câu hỏi lại của một phiên đang dừng ở `ask_user` (HITL), chạy tiếp graph, trả `Answer`. |
| `GET /admin/escalations` | Hàng đợi leo thang, mới nhất trước. Tham số: `reason` (`missing_document` / `retrieval_miss` / `out_of_scope`), `resolved`, `page`, `page_size` (≤ 200), `format=csv` (xuất mọi dòng khớp bộ lọc, tối đa 10.000). |
| `GET /admin/corpus-status` | Ngày snapshot mới nhất, số văn bản, số Điều, số chunk trong Qdrant (`null` khi không đếm được), số văn bản có `validity_conflict`. |

Tài liệu OpenAPI tự sinh ở `/docs` khi API đang chạy.

### Request

```jsonc
// POST /invoke, POST /stream
{"question": "Làm thêm giờ ngày lễ được trả bao nhiêu?", "session_id": "a1b2c3"}  // session_id tùy chọn
// POST /resume
{"session_id": "a1b2c3", "reply": "Hà Nội"}
```

`question` và `reply` dài 1–2.000 ký tự. `session_id` gồm chữ, số và `_ . : -`, tối đa 64 ký tự;
không gửi thì server tạo phiên mới và trả về trong `Answer`. Mọi câu hỏi tiếp theo của phiên gửi
cùng `session_id` để có lịch sử hội thoại.

### `Answer`

```jsonc
{
  "session_id": "a1b2c3",
  "outcome": "answered",          // answered | clarify | refused | no_basis
  "awaiting_reply": false,         // true: phiên đang dừng ở ask_user, gửi câu trả lời vào /resume
  "final_answer": "…",             // giữ sạch, không ghép "Căn cứ:" hay lời miễn trừ
  "clarify_question": null,        // có khi outcome = clarify
  "citations": [{
    "passage_id": "139264:98:1", "doc_id": "139264", "doc_num": "45/2019/QH14",
    "citation": "Khoản 1 Điều 98 Bộ luật Lao động 45/2019/QH14",
    "article_number": "98", "clause_number": "1",
    "quote": "…", "source_url": "https://vbpl.vn/…", "verified": true
  }],
  "warnings": ["…"],               // giao diện hiển thị riêng, không nằm trong final_answer
  "related_docs": [],              // văn bản liên quan khi outcome = no_basis
  "latency_ms": 18250
}
```

Hai kiểu hỏi lại, cả hai `outcome = "clarify"` và `final_answer = clarify_question`:

- `awaiting_reply = true`: hết vòng truy xuất mà ngữ cảnh vẫn mơ hồ, graph dừng ở `ask_user`. Câu
  người dùng trả lời gửi vào `POST /resume`.
- `awaiting_reply = false`: intake thấy câu hỏi thiếu ý ngay từ đầu, graph đã kết thúc. Câu người
  dùng trả lời là một câu hỏi mới gửi vào `POST /invoke` (hoặc `/stream`) cùng `session_id`.

### Sự kiện của `/stream`

Mỗi sự kiện có `event` và `data` (JSON). Server gửi `ping` mỗi 15 giây để tunnel không cắt kết nối.

| `event` | `data` |
|---|---|
| `step` | `{"node": "<tên node>", ...}`, các trường theo node: `intake` (`route_label`, `standalone_question`, `sub_questions`, `as_of`), `agent_retrieve` (`tools`: tên, tham số, số đoạn, có lấy từ cache không; `tool_call_count`), `filter_validity` (`kept`), `rerank` (`top`: 5 đoạn đầu, chỉ `passage_id`, `citation`, `score`), `grade_context` (`retrieval_eval`, `grade_skipped`, `feedback`), `expand_or_rewrite` (`missing_kind`, `retrieval_tasks`), `ask_user` (`clarifications`), `generate` (`has_basis`, `citations`), `verify_citations` (`verified`, `rejected`), `self_critique` (`grounded`, `complete`), `finalize` (`outcome`). Không gửi nguyên văn đoạn luật hay cả state. |
| `result` | `Answer`, sự kiện cuối khi chạy xong hoặc dừng hỏi lại. |
| `error` | `ErrorOut`, sự kiện cuối khi lỗi giữa chừng (mã HTTP đã gửi là 200 nên mã lỗi nằm trong `status`). |

### Lỗi

Mọi lỗi (trừ 422 kiểm tra đầu vào của FastAPI) có thân `ErrorOut`:
`{"status": 503, "detail": "…", "retry_after_s": null}`.

| Mã | Khi nào |
|---|---|
| 401 | Thiếu hoặc sai mật khẩu quản trị. |
| 409 | `/resume` cho phiên không đang chờ câu trả lời. |
| 422 | Request sai dạng (câu hỏi rỗng, `session_id` có ký tự lạ, `reason` lạ). |
| 429 | Vượt rate limit; header `Retry-After` và `retry_after_s` là số giây phải chờ. |
| 502 | LLM trả lỗi HTTP (ví dụ sai `LLM_MODEL`). |
| 503 | Không gọi được LLM (GPU tắt), reranker, Qdrant hoặc PostgreSQL; chưa dựng được graph; chưa đặt `ADMIN_PASSWORD` (trang quản trị khóa). |
| 504 | LLM quá `LLM_TIMEOUT_S`. |

## Quyết định phải giữ

- **Khởi động được khi GPU tắt.** Import `main` không mở kết nối nào; graph (mô hình embedding,
  Qdrant, checkpointer) dựng lười ở request đầu. Lỗi lúc dựng trả 503 kèm lý do, request sau dựng
  lại. Endpoint LLM đọc từ `.env` qua `config.py`.
- **Checkpointer là `PostgresSaver`** trên PostgreSQL sẵn có, không dùng `SqliteSaver`
  (deviation #20): HITL `interrupt()` cần checkpoint bền giữa hai request. Mỗi phiên một `thread_id`
  (= `session_id`).
- **HITL bật mặc định** (`HITL_ENABLED=true`); chạy đánh giá thì tắt (`make agent-dev` tự tắt).
- **API stateless** (#22): tiến trình không giữ gì của phiên, chạy được nhiều bản sao. Redis chỉ
  giữ bộ đếm rate limit; Redis lỗi thì cho qua và log cảnh báo.
- **Rate limit đếm theo `session_id`, không có thì theo IP.** Sau Cloudflare Tunnel, IP kết nối là
  của `cloudflared`, nên đặt `API_TRUST_PROXY_HEADERS=true` để đọc `CF-Connecting-IP`; chỉ bật khi
  API không mở cổng ra mạng (`make api` nghe ở `127.0.0.1`), không thì ai cũng giả được IP.
- **`query_logs` ghi khi câu chạy xong.** Câu dừng ở `ask_user` được ghi khi `/resume` chạy xong;
  `latency_ms` và token của dòng đó chỉ tính lượt `/resume` (API không giữ số đo giữa hai request),
  còn `iterations` (số lần `grade_context` chấm) và `tool_calls` tính cả hai lượt. `trace_id` chưa
  điền. Câu không trả lời được thì node `record_escalation` của graph ghi `escalations`.
- **Trang quản trị cần mật khẩu** (`ADMIN_PASSWORD`, header `Authorization: Bearer <mật khẩu>`)
  vì demo mở ra Internet (#27). Mật khẩu chỉ gồm ký tự ASCII (header HTTP không mang được chữ có
  dấu). CSV xuất ra vô hiệu hóa ô bắt đầu bằng `= + - @` vì câu hỏi do người dùng gõ.
- **`final_answer` giữ sạch**, không ghép "Căn cứ:" hay disclaimer; giao diện tự render
  `citations`, `warnings`.

## Cách chạy

Cần `make up` (PostgreSQL, Qdrant, Redis), kho đã nạp (`make load-db`, index Qdrant) và vLLM ở
`LLM_BASE_URL` khi muốn hỏi thật. Thiếu các dịch vụ này API vẫn lên, request trả 503.

```bash
make api                         # uvicorn ở 127.0.0.1:8090
make api ARGS="--reload"         # tự nạp lại khi sửa code
make api API_PORT=8095
# dạng đầy đủ
.venv/bin/python -m uvicorn lawrag.api.main:app --host 127.0.0.1 --port 8090
```

Request đầu tiên chậm (nạp BGE-M3 và reranker trên CPU, dựng checkpointer). Thử nhanh:

```bash
curl -s localhost:8090/invoke -H 'Content-Type: application/json' \
  -d '{"question": "Làm thêm giờ vào ngày lễ được trả lương thế nào?"}'
curl -N localhost:8090/stream -H 'Content-Type: application/json' \
  -d '{"question": "Làm thêm giờ vào ngày lễ được trả lương thế nào?"}'
curl -s localhost:8090/admin/corpus-status -H "Authorization: Bearer $ADMIN_PASSWORD"
```

Biến `.env` riêng của API: `API_CORS_ORIGINS`, `ADMIN_PASSWORD`, `REDIS_URL`,
`RATE_LIMIT_QUESTIONS`, `RATE_LIMIT_WINDOW_S`, `API_TRUST_PROXY_HEADERS` (xem `.env.example`).

## Test

Test offline trong `tests/api/`: `TestClient`, graph agentic thật với LLM viết sẵn và retriever giả
của `tests/agent/`, SQLite trong bộ nhớ, rate limiter in-memory. Không cần GPU, Docker hay Redis.

```bash
make test
.venv/bin/pytest tests/api
```
