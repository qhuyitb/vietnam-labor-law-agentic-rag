# Nhật ký công việc

Mỗi phiên làm việc một mục, mới nhất ở trên. Ghi ngắn: đã làm gì, quyết định gì, còn gì dở.
Chi tiết kỹ thuật để ở file riêng trong `docs/notes/`, tiến độ theo checkbox ở `TODO.md`.

---

## 2026-09-14

### Đề cương (`docs/De_cuong_so_bo_v2.docx`)

- Rà soát toàn bộ đề cương, kết luận ổn, chỉ ra phần LLM chưa chốt và vài lỗ hổng phương pháp
  (chưa tách dev/test, chưa có độ đo đồng thuận gán nhãn, chưa có mục tiêu độ trễ).
- Thêm tool `calculate(expression, variables)`: LLM trích công thức từ điều luật, tool tính,
  không dùng eval. Thêm đoạn nói rõ tool thiết kế theo cấu trúc văn bản pháp luật nói chung,
  tính đặc thù lao động nằm ở dữ liệu, prompt, bộ kiểm thử. Bộ kiểm thử thêm nhóm (5) tính toán,
  ablation thêm cấu hình bỏ calculate, mục tiêu độ chính xác kết quả số ≥ 90%.
- Thêm tool `check_source(ref)`: chỉ gọi khi kho không có văn bản, tìm trên vbpl.vn, không nạp
  ngay lúc chạy. Thay cho nhánh web search của CRAG. Không có web search.
- Thêm HITL dạng nhẹ: hỏi lại người dùng bằng `interrupt()` khi ngữ cảnh vẫn mơ hồ sau vòng
  cuối, và hàng đợi leo thang lưu câu không trả lời được vào PostgreSQL có trang quản trị.
  Không cài vòng chuyên gia, ghi vào hướng phát triển. Tắt HITL khi chạy đánh giá. Kết quả đầu ra
  tách 4 loại: trả lời, hỏi lại, từ chối ngoài phạm vi, không đủ căn cứ.
- Chốt LLM: Qwen3-14B ở mọi môi trường. Dev gọi bản gốc qua provider host mô hình mã nguồn mở
  (OpenRouter/DeepInfra) vì máy cá nhân yếu. Đánh giá và demo self-host Qwen3-14B AWQ int4 bằng
  vLLM trên GPU thuê theo buổi, card 24GB. Mọi số liệu báo cáo đo trên bản self-host.
- Bỏ hẳn API thương mại ở mọi khâu. Judge chấm điểm là Qwen3-32B AWQ tự host trên card 48GB
  vài giờ; độ đo tất định là bằng chứng chính, LLM-as-judge chỉ bổ trợ.
- Dự phòng ngày demo: pod thứ hai ở datacenter khác, nếu vẫn lỗi thì đổi `.env` sang endpoint
  Qwen3-14B host sẵn của provider (cùng mô hình dùng khi dev), nêu rõ với hội đồng.
- Hạ tầng: GPU box chỉ chạy vLLM, tạo từ template + network volume trên RunPod để bật trong
  3–8 phút, terminate khi xong. Phần ứng dụng chạy Docker Compose trên máy cá nhân hoặc VPS.
  Chi phí ước tính cả đồ án dưới 70 USD.
- Cập nhật drawio Hình 2 (thêm calculate, check_source vào hộp tool). Ảnh trong docx chưa thay,
  người dùng tự xuất. Xóa `Hinh2a_tongquan.drawio` không dùng.

### Repo

- Tạo `CLAUDE.md` (quyết định đã chốt, quy ước code, quy ước git, nguồn dữ liệu) và `TODO.md`
  (khoảng 120 việc theo 6 giai đoạn, checkbox).
- Quy ước git: mỗi đầu việc một branch `feature/<slug>` hoặc `fix/<slug>` từ main; commit toàn
  tiếng Anh theo Conventional Commits; lint và test pass trước khi commit.
- Scaffold trên branch `feature/project-scaffold`: `pyproject.toml`, `src/lawrag/` với
  `config.py` (pydantic-settings) và các package rỗng, `tests/` (3 test pass), `Makefile`,
  `.env.example` hai chế độ, `docker/docker-compose.yml` (Qdrant, PostgreSQL, Langfuse v2, chưa
  chạy thử vì máy không có docker), CI GitHub Actions. Docx và drawio chuyển vào `docs/`.
- Máy công ty không có `uv`, `docker`, và Bash bị chặn mạng ra ngoài (curl bị từ chối). Dùng
  `.venv` + pip, khảo sát web bằng WebFetch.

### Khảo sát vbpl.vn (GĐ 1) — branch `feature/vbpl-survey`

- vbpl.vn mới (từ 23/4/2026) là Next.js, trang không có nội dung. Kế hoạch cào HTML trong đề
  cương không dùng được.
- Tìm ra gateway JSON công khai không cần token
  `vbpl-bientap-gateway.moj.gov.vn/api/qtdc/public/doc/{id}` (+ `/history`, `/diagram`),
  gọi thử thành công. Toàn văn HTML có class `prov-chapter/article/clause/item` và id UUID.
- Lấy được bảng 13 mã `referenceType` và bảng mã `effStatus` từ dự án
  `cmtri2005/graphrag-legal-thesis` (đã kiểm chứng tay trên giao diện).
- Xác nhận ID gateway của 5 luật gốc: BLLĐ 2019 (139264), Luật BHXH 2024 (175027), Luật Việc
  làm 2025 (179273), Luật ATVSLĐ 2015 (70811), Luật Công đoàn 2024 (172553).
- Phát hiện lỗi dữ liệu hiệu lực của nguồn: Luật BHXH 41/2024 bị ghi hết hiệu lực toàn bộ và
  "thay thế" bởi Luật Việc làm 2025 (sai). History BLLĐ từng bị ghi hết hiệu lực rồi sửa lại.
  Kết luận: `filter_validity` phải đối chiếu nhiều nguồn, không tin một trường.
- Ghi `docs/notes/vbpl-survey.md`, tạo `data/testset/document_list.csv` (5 luật + 2 nghị định),
  viết lại khối "Thu thập" GĐ 2 trong TODO.md theo gateway và mở rộng qua phả hệ.

### Còn dở / việc kế tiếp

- Merge `feature/project-scaffold` rồi `feature/vbpl-survey` vào main, push, xem CI xanh.
- Ở nhà: xác nhận `POST /doc/all` và header bắt buộc bằng Python; xem payload đầy đủ
  `/doc/139264`; kiểm tra lỗi Luật BHXH trên giao diện; cài docker chạy `make up`.
- Sửa đề cương mục 3.1 và bảng 4.3 dòng "Thu thập dữ liệu": kênh lấy là API gateway, Playwright
  chỉ dự phòng. Thêm lỗi dữ liệu hiệu lực vào mục 4.4. Chưa làm, chờ người dùng bảo.
- Xuất lại Hình 2 và thay ảnh trong docx. Điền tên phân công.
- Việc code kế tiếp theo TODO.md: GĐ 1 chốt danh sách văn bản, schema PostgreSQL, schema chunk;
  rồi GĐ 2 `api_client.py`, `discover.py`, `crawler.py`.
