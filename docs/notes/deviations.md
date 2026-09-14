# Khác biệt giữa thực tế và đề cương

Mỗi khi cài đặt hoặc khảo sát cho kết quả khác với `docs/De_cuong_so_bo_v2.docx`, ghi một dòng
ở đây. Đây là danh sách chờ quyết định của người làm đề tài: sửa docx, hoặc đổi cách làm.
Không tự sửa docx và không tự đổi thiết kế khi chưa có quyết định.

Trạng thái: `chờ` (chưa quyết), `sửa docx` (đã sửa đề cương theo thực tế), `giữ docx` (đổi cách
làm cho khớp đề cương), `ghi nhận` (không cần sửa, chỉ cần biết).

| # | Ngày | Mục đề cương | Đề cương viết | Thực tế | Đề xuất | Trạng thái |
|---|---|---|---|---|---|---|
| 1 | 2026-09-14 | 3.1 Thu thập; 4.3 dòng "Thu thập dữ liệu" | Crawler requests/BeautifulSoup hoặc Playwright tải HTML gốc từ vbpl.vn | vbpl.vn mới là Next.js, HTML trang không có nội dung. Dữ liệu lấy qua gateway JSON công khai `vbpl-bientap-gateway.moj.gov.vn/api/qtdc/public/doc/{id}` (+`/history`, `/diagram`), không cần token | Sửa docx: "thu thập qua API JSON của CSDLQG (gateway), lưu raw JSON; Playwright chỉ dự phòng cho cây điều khoản" | chờ |
| 2 | 2026-09-14 | 3.1 Phân tích cấu trúc | Tách Phần/Chương/Mục/Điều/Khoản/Điểm bằng regex theo thể thức VBQPPL | HTML toàn văn của văn bản mới đã gắn class `prov-chapter/article/clause/item` và id UUID cho từng đoạn. Văn bản cũ là HTML thường, không class | Sửa docx: "đọc cấu trúc từ class có sẵn, regex là đường dự phòng cho văn bản cũ, vẫn kiểm tra số Điều liên tục" | chờ |
| 3 | 2026-09-14 | 3.1 Metadata, quan hệ văn bản | Quan hệ lấy từ mục "Lược đồ" của từng văn bản | Quan hệ lấy từ `references[]` và endpoint `/diagram` (hai chiều). Loại quan hệ là mã số `referenceType` không có nhãn, phải dùng bảng tra 13 mã đã kiểm chứng tay (vbpl-survey.md mục 5) | Sửa docx: thay "Lược đồ" bằng "endpoint quan hệ của gateway, bảng mã quan hệ" | chờ |
| 4 | 2026-09-14 | 3.1 Metadata; 4.4 Rủi ro "Hiệu lực văn bản thay đổi" | Trạng thái hiệu lực lấy từ nguồn ở cấp văn bản và cấp Điều | Nguồn có lỗi thật: Luật BHXH 41/2024 bị ghi hết hiệu lực toàn bộ và "thay thế" bởi Luật Việc làm 2025; history BLLĐ từng ghi sai rồi sửa. Hiệu lực cấp Điều (`expiryProvisions`) rỗng ở ~71% văn bản hết hiệu lực một phần | Sửa docx 4.4: thêm rủi ro "metadata hiệu lực của nguồn sai"; filter_validity đối chiếu effStatus với cạnh 1/10/12 và nội dung văn bản sửa đổi, gắn cờ mâu thuẫn, có duyệt tay | chờ |
| 5 | 2026-09-14 | 3.1 Nguồn dữ liệu | Ưu tiên dùng văn bản hợp nhất khi có | Trên gateway ~85% văn bản hợp nhất không có text (chỉ PDF, endpoint file trả 401) | Sửa docx: "dùng văn bản hợp nhất khi có text; nếu không thì bản gốc + áp dụng văn bản sửa đổi theo cạnh 10" | chờ |
| 6 | 2026-09-14 | 3.1 Quy mô "vài chục văn bản, vài nghìn điều/khoản" | Vài chục văn bản | Diagram của BLLĐ chiều vào mã 9 có hàng chục nghị định/thông tư, cộng 4 luật khác và văn bản sửa đổi; tổng có thể tới ~100–150. Chưa đo | Đo sau khi chạy discover; sửa số trong docx nếu lệch nhiều | chờ |
| 7 | 2026-09-14 | 2.3 Phạm vi "chỉ text/HTML, không xử lý ảnh scan" | Đúng | Một số văn bản cũ trên gateway không có text, chỉ có PDF gốc (endpoint tải file 401) | Không sửa; ghi vào hạn chế nếu văn bản đó thuộc kho | ghi nhận |
| 9 | 2026-09-14 | 3.1 Metadata | Metadata liệt kê 10 trường | Nguồn còn 6 trường chưa lấy: người ký, chức danh, ngành, lĩnh vực, phạm vi, ngày đăng công báo. Lĩnh vực và phạm vi dùng làm bộ lọc được | Lấy thêm ở bước crawl, bổ sung vào danh sách metadata mục 3.1 | chờ |
| 10 | 2026-09-14 | 3.1 Chunking; 3.5 Bộ kiểm thử; 4.4 Rủi ro | Không nhắc tới việc dùng LLM ở khâu dữ liệu | Công trình cùng lĩnh vực cho thấy hai bước LLM ở khâu dữ liệu có lợi rõ: sinh tiêu đề cho Điều thiếu tiêu đề (Precision 0,43 lên 0,80) và sinh câu hỏi nháp theo khía cạnh (tỷ lệ trúng 8% lên 82%). Chi tiết ở `related-work-data.md` | Đã thêm bullet vào 3.1, viết lại bullet bộ kiểm thử ở 3.5, thêm rủi ro ở 4.4 với hai ranh giới: tiêu đề máy sinh không dùng làm trích dẫn, câu hỏi máy sinh chỉ là bản nháp | **sửa docx** |
| 8 | 2026-09-14 | 3.5 Bộ kiểm thử tham khảo Zalo AI Challenge 2021, ALQAC | Nêu như nguồn bổ sung | Chưa kiểm tra hai bộ này có câu hỏi lao động dùng được không | Kiểm tra khi làm bộ kiểm thử đợt 1 | chờ |
