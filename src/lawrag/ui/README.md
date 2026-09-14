# `ui` — giao diện Streamlit

**Trạng thái: chưa cài đặt.** Thuộc GĐ 5 trong `TODO.md` (tuần 10–12).

Chatbot đơn giản gọi backend FastAPI, không tự gọi LLM hay truy xuất.

## Hai trang

**Trang hỏi đáp.** Hiển thị streaming từng bước xử lý của Agent để minh bạch với người dùng.
Mỗi trích dẫn hiện kèm đoạn nguyên văn, liên kết tới văn bản trên vbpl.vn, và trạng thái hiệu lực
của văn bản được trích. Luôn có cảnh báo hệ thống không thay thế tư vấn pháp lý của luật sư.
Khi Agent hỏi lại (HITL), giao diện dừng chờ người dùng nhập thêm rồi gửi tiếp.

**Trang quản trị.** Xem hàng đợi leo thang: câu hỏi hệ thống không trả lời được, lọc theo lý do
(thiếu văn bản trong kho, truy xuất trượt, ngoài phạm vi), xuất CSV. Đây cũng là dữ liệu cho phần
phân tích lỗi ở GĐ 6.

## Sẽ chạy thế nào

```bash
.venv/bin/streamlit run src/lawrag/ui/app.py
```
