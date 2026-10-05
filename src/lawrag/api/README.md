# `api` — backend FastAPI

**Trạng thái: chưa cài đặt.** Thuộc GĐ 5 trong `TODO.md` (tuần 10–12).

Đóng gói graph đã compile thành service HTTP.

| Endpoint | Việc |
|---|---|
| `POST /invoke` | Hỏi một câu, chờ câu trả lời đầy đủ. |
| `POST /stream` | Trả về Server-Sent Events từng bước: đang truy xuất gì, chấm ngữ cảnh ra sao, đang sinh câu trả lời. |
| `POST /resume` | Gửi câu trả lời của người dùng cho một lượt hỏi lại (HITL) và chạy tiếp graph. |

Ba điều quan trọng:

- Endpoint LLM cấu hình qua `.env`, service **vẫn khởi động được khi GPU tắt** và báo lỗi rõ ràng
  khi có câu hỏi tới, thay vì chết lúc khởi động.
- Checkpointer dùng `PostgresSaver` trên PostgreSQL sẵn có ngay từ đầu, không dùng `SqliteSaver`
  (deviation #20): HITL `interrupt()` cần checkpoint bền giữa hai request.
- Mọi câu hỏi ghi một dòng vào bảng `query_logs`, câu không trả lời được ghi thêm vào
  `escalations`.

## Sẽ chạy thế nào

```bash
.venv/bin/uvicorn lawrag.api.main:app --reload --port 8080
```
