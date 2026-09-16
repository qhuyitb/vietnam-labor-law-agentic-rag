# `ui` — giao diện Streamlit

**Trạng thái: có, test offline** (GĐ 5 trong `TODO.md`). Chưa chạy thử với backend thật.

Chatbot đơn giản gọi backend FastAPI qua HTTP, không tự gọi LLM hay truy xuất.

## Các module

| Module | Việc |
|---|---|
| `client.py` | `BackendClient` (httpx): `invoke`, `stream` (đọc SSE, `parse_sse`), `resume`, `escalations`, `resolve`, `status`, `health`. |
| `render.py` | Hàm thuần dựng nội dung: `citation_blocks` (nguyên văn, quote tô đậm, link, nhãn hiệu lực), `step_line`, `status_lines`, `escalations_csv`, bảng nhãn tiếng Việt, `LEGAL_DISCLAIMER`. |
| `app.py` | Trang hỏi đáp: từng bước xử lý trong `st.status`, câu trả lời, trích dẫn mở rộng, cảnh báo, tool đã gọi; dừng chờ khi Agent hỏi lại và gửi `/resume`. |
| `pages/1_Quan_tri.py` | Trang quản trị: khối trạng thái kho, hàng đợi leo thang lọc theo lý do, xuất CSV, đánh dấu đã xem. |

## Hai trang

**Trang hỏi đáp.** Mỗi câu hỏi gửi kèm 6 lượt gần nhất làm lịch sử; một phiên trình duyệt là
một `thread_id` của checkpointer. Bật "Hiện từng bước xử lý" thì dùng `/stream`, tắt thì
`/invoke`. Mỗi trích dẫn hiện tiêu đề + nhãn hiệu lực, mở ra là nguyên văn (đoạn được dựa vào tô
đậm) và link vbpl.vn. Cảnh báo không thay thế tư vấn pháp lý ở đầu trang và sau mỗi câu trả lời.
Khi Agent hỏi lại, ô nhập đổi thành "Trả lời câu hỏi của Agent…" và lượt kế tiếp đi vào `/resume`.

**Trang quản trị.** Khối trạng thái kho (ngày snapshot, số văn bản / Điều, chunk trong Qdrant,
văn bản mâu thuẫn hiệu lực, leo thang chưa xử lý, LLM sẵn sàng chưa) rồi hàng đợi leo thang: lọc
theo lý do (thiếu văn bản / truy xuất trượt / ngoài phạm vi), hiện cả mục đã xử lý, xuất CSV, nút
đánh dấu đã xem. Đây cũng là dữ liệu cho phần phân tích lỗi ở GĐ 6.

## Cách chạy

```bash
make api                                   # backend :8080 trước
make ui                                    # http://localhost:8501
LAWRAG_API_URL=http://vps:8080 make ui     # trỏ sang backend khác
```

Backend tắt thì trang vẫn mở, thanh bên báo "Không nối được backend"; LLM chưa sẵn sàng thì báo
"LLM chưa sẵn sàng (lý do)".

## Test

```bash
.venv/bin/pytest tests/ui -q
```

Hàm dựng nội dung và `parse_sse` test thuần; hai trang chạy bằng `streamlit.testing.v1.AppTest`
với `FakeBackend` đặt sẵn vào `session_state["client"]`: trả lời có trích dẫn và cảnh báo, luồng
streaming, dừng chờ hỏi lại rồi resume, trang quản trị hiện trạng thái và đánh dấu đã xem.
