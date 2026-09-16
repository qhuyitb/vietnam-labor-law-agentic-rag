# `api` — backend FastAPI

**Trạng thái: có, test offline** (GĐ 5 trong `TODO.md`). Chưa chạy với LLM thật; Langfuse chỉ
được gắn khi có khóa trong `.env`, chưa kiểm trên máy có Langfuse.

Đóng gói graph đã compile thành service HTTP, và cùng một service cho CLI.

## Các module

| Module | Việc |
|---|---|
| `service.py` | `AgentService`: dựng graph lười (app khởi động được khi GPU tắt), checkpointer `SqliteSaver` ở `data/checkpoints.sqlite`, `ask` / `resume` / `stream`, ghi `query_logs` mỗi câu và `escalations` khi `no_basis` (nối `query_log_id`), gắn tracer Langfuse khi có khóa. |
| `tracing.py` | `LangfuseTracer`: callback `langchain_core` ghi mỗi lần chạy graph thành một trace Langfuse v2 (span theo node, generation theo lượt LLM kèm token, event theo tool), bọc lỗi để tracing hỏng không làm hỏng câu trả lời. Tự viết vì bộ tích hợp LangChain của SDK v2 không chạy với LangChain 1.x (deviations #16). |
| `main.py` | `create_app(service)`; endpoint bên dưới. `app = create_app()` cho uvicorn. |
| `schemas.py` | `AskRequest`, `ResumeRequest`, `AnswerResponse` (trích dẫn kèm nguyên văn, link, hiệu lực, `trace` các bước, `interrupt`), `EscalationOut`, `CorpusStatus`. |
| `cli.py` | `make ask Q="..."`: hỏi một câu từ dòng lệnh, in từng bước; `--resume <thread_id>` trả lời câu hỏi lại; `--baseline`; `--json`. |

## Endpoint

| Endpoint | Việc |
|---|---|
| `GET /health` | `llm_ready`, `llm_error`. |
| `POST /invoke` | `{question, thread_id?, chat_history?}` → `AnswerResponse`. `interrupt` khác null nghĩa là Agent đang hỏi lại. |
| `POST /stream` | Cùng body; Server-Sent Events: `start` → nhiều `step` (`node`, `label`, tóm tắt) → `answer` (toàn bộ `AnswerResponse`). |
| `POST /resume` | `{thread_id, answer}`: trả lời câu hỏi lại và chạy tiếp graph (HITL). |
| `GET /escalations?reason=&resolved=&limit=` | Hàng đợi leo thang cho trang quản trị. |
| `POST /escalations/{id}/resolve` | Đánh dấu đã xem. |
| `GET /status` | Khối trạng thái kho: ngày snapshot, số văn bản / Điều / Khoản, số point Qdrant, số văn bản mâu thuẫn hiệu lực, số leo thang chưa xử lý, LLM sẵn sàng chưa. |

Ba điều giữ nguyên từ thiết kế:

- Endpoint LLM cấu hình qua `.env`; service **khởi động được khi GPU tắt**. `/invoke`, `/stream`,
  `/resume` trả 503 kèm thông báo lỗi dựng Agent; `/escalations`, `/status` chỉ cần PostgreSQL.
- Checkpointer `SqliteSaver` cho dev và demo (một kết nối `check_same_thread=False`); nâng cấp
  là thay `open_checkpointer` bằng `PostgresSaver`.
- Mọi câu hỏi hoàn tất ghi một dòng `query_logs` (`trace_id` = `thread_id`, kèm số lượt LLM và
  token vào/ra đếm bằng `UsageCounter`); lượt dừng ở interrupt chưa ghi, ghi khi resume xong.

## Cách chạy

```bash
make api                                    # uvicorn :8080, tài liệu tại /docs
make ask Q="Làm thêm giờ ngày lễ được trả bao nhiêu?"
.venv/bin/python -m lawrag.api.cli --resume <thread_id> "hợp đồng không xác định thời hạn"
curl -s localhost:8080/invoke -H 'content-type: application/json' \
  -d '{"question": "Trợ cấp thôi việc tính thế nào?"}' | jq .outcome
curl -N localhost:8080/stream -H 'content-type: application/json' -d '{"question": "..."}'
```

Cần: `.env` có `LLM_*` trỏ vào provider hoặc vLLM, Qdrant đã `make index`, PostgreSQL đã
`make migrate` và `make load-db`, nhóm phụ thuộc `models`.

## Test

```bash
.venv/bin/pytest tests/api -q
```

`TestClient` với service dựng từ LLM giả (`tests/agent/fakes.py`), tool giả, SQLite đủ 10 bảng
và `InMemorySaver`. Kiểm: `/invoke` ghi `query_logs`; `no_basis` ghi `escalations` nối
`query_log_id`; `/stream` phát `start` / `step` / `answer`; `/resume` sau interrupt; `/status`;
503 khi không dựng được Agent mà `/status` vẫn chạy.
