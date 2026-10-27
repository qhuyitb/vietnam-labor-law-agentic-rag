# `ui` — giao diện chatbot (Next.js)

**Trạng thái: chưa cài đặt.** Thuộc GĐ 5 trong `TODO.md` (tuần 10–12). Phụ trách: Nguyễn Văn Quang.

Từ 2026-10-27 giao diện làm bằng **Next.js (React)**, không dùng Streamlit nữa (deviation #65).
App Node nằm ngoài `src/lawrag` (đề xuất thư mục `web/` ở gốc repo); package Python `ui` này chỉ
còn giữ README cho tới khi app có thư mục riêng, lúc đó xóa package và sửa bản đồ mã nguồn.

Giao diện chỉ gọi backend FastAPI (`api/`), không tự gọi LLM, truy xuất hay cơ sở dữ liệu.

## Hai trang

**Trang hỏi đáp.** Gọi `/stream` và đọc SSE để hiển thị từng bước xử lý của Agent (đang truy xuất
gì, đánh giá ra sao). Trích dẫn render từ `state.citations` (số hiệu, Điều/Khoản, đoạn nguyên văn,
`source_url` tới vbpl.vn, trạng thái hiệu lực, `verified`) và `state.warnings`; `final_answer` giữ
sạch. Luôn có cảnh báo hệ thống không thay thế tư vấn pháp lý của luật sư. Khi Agent hỏi lại (HITL,
`interrupt()`), giao diện dừng chờ người dùng nhập thêm rồi gửi để resume graph.

**Trang quản trị.** Xem hàng đợi leo thang qua endpoint admin của FastAPI: câu hỏi hệ thống không
trả lời được, lọc theo lý do (thiếu văn bản trong kho, truy xuất trượt, ngoài phạm vi), xuất CSV;
đầu trang có khối trạng thái kho. Có mật khẩu khi demo mở ra Internet. Đây cũng là dữ liệu cho phần
phân tích lỗi ở GĐ 6.

## Sẽ chạy thế nào

Người phụ trách bổ sung khi có app: lệnh dev (`npm run dev`), biến môi trường trỏ URL của API,
image Docker build Next.js và service trong `docker-compose.yml`, cách chạy test.
