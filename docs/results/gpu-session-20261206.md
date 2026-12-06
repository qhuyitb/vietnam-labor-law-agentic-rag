# Buổi GPU 06/12/2026: số chính trên kho mới, độ trễ, đo tải

**Điều kiện đo chung**

- Code: `main` tại `5ceb987` (có #171, #172, #176), bật bảng tính (`CALC_TABLE_ENABLED`) và thẻ công
  thức (`FORMULA_CARDS_ENABLED`), tắt HITL, cache truy xuất và Langfuse (trừ các dòng ghi "có cache").
- Kho: `INDEX_ID=2026-12-06-v2`, 33.325 point.
- Mô hình: Qwen3-14B-AWQ trên vLLM 0.11.0, reranker bge-reranker-v2-m3 cũng chạy bằng vLLM trên cùng
  card (`RERANKER_BACKEND=vllm`; lượt 29/11 dùng TEI). `rerank-check` khớp trên mọi card đã dùng.

## 1. Số chính: kiểm tra chéo 5-fold, 375 câu

Thay lượt 29/11 (`cv-20261129-final.md`, xem trong lịch sử git, cách mở ở `README.md`). Bảng đầy đủ: `cv-20261206-final.md`.

| Đúng tổng hợp (%) | Agent | Bản cơ sở | Agent 29/11 | Cơ sở 29/11 |
|---|---:|---:|---:|---:|
| **Tất cả (375)** | **85,9** [82,4–89,3] | **57,1** [52,3–62,1] | 85,3 | 57,6 |
| 1. Tra cứu trực tiếp | 93,3 | 89,3 | 94,7 | 93,3 |
| 2. Nhiều bước | 92,0 | 93,3 | 89,3 | 94,7 |
| 3. Hiệu lực | 82,7 | 45,3 | 81,3 | 46,7 |
| 4. Ngoài phạm vi / không căn cứ | 92,0 | 20,0 | 92,0 | 18,7 |
| 5. Tính toán | 69,3 | 37,3 | 69,3 | 34,7 |

- McNemar: agent thắng 121 câu, thua 13, p < 0,001. Nhóm 3, 4, 5 hơn có ý nghĩa; **nhóm 1 và 2 không
  khác biệt có ý nghĩa** so với bản cơ sở.
- Đúng căn cứ 89,7 so với 80,3. Số đúng ở nhóm 5: 70,7 so với 37,3.
- Chênh với lượt 29/11 dưới 1 điểm, nằm trong khoảng tin cậy: kho mới và #171, #172, #176 không làm đổi
  kết quả chung.

**Route** (375 câu): đúng nhãn 368 (98,1%). 6 câu không căn cứ bị xếp thành từ chối, 1 câu ngoài phạm vi
(q4-46) được đem đi truy xuất rồi kết thúc `no_basis`. Nhóm 2 có 28/75 câu được tách từ 2 câu con.

## 2. Độ đo vận hành

49 câu dev, hỏi lần lượt từng câu (`--workers 1`), kèm thời gian theo node.

| | vLLM mặc định | vLLM + ngram |
|---|---:|---:|
| Độ trễ p50 (s) | 22,7 | **20,1** |
| Độ trễ p95 (s) | 63,4 | 44,9 |
| Độ trễ trung bình (s) | 29,6 | 23,2 |
| Token vào mỗi câu, trung bình / p95 | 51.025 / 110.751 | 48.257 / 94.954 |
| Token ra mỗi câu, trung bình / p95 | 869 / 2.361 | 783 / 1.525 |
| Lượt gọi LLM mỗi câu, trung bình | 10,3 | 9,8 |
| Trúng nhãn trích dẫn | 42 | 42 |

Token vào là tổng qua mọi lượt gọi LLM của một câu, gồm cả phần vLLM lấy lại từ prefix cache.

Trên 375 câu: số lượt tool trung bình 4,63, p95 12, tối đa 12; số vòng truy xuất thêm trung bình 0,59,
p95 2.

Thời gian theo node khi không bật ngram: `agent_retrieve` 34,7%, `generate` 29,1%, `self_critique` 10,7%,
`rerank` 8,1%, `intake` 7,4%, `grade_context` 5,8%, `expand_or_rewrite` 4,2%. LLM chiếm 26,1 trong 29,6 s.

**Ngram** (`--speculative-config '{"method": "ngram", "num_speculative_tokens": 4, "prompt_lookup_min": 2,
"prompt_lookup_max": 5}'`): nhanh hơn ở 47/49 câu, `outcome` và trúng nhãn giống hệt từng câu.
Mức lợi nên lấy là **khoảng 14%**: tính trên 29 câu có câu trả lời và số lượt tool y hệt ở hai lượt
(21,7 → 18,7 s). Trung bình chung giảm nhiều hơn (29,6 → 23,2 s) một phần vì q5-28 ở lượt không ngram sinh
dài bất thường (122,6 s so với 31,6 s). Đề xuất bật khi demo; chưa đo ngram với nhiều người hỏi cùng lúc.
Số chính ở mục 1 đo không bật ngram.

## 3. Đo tải bằng Locust

Mỗi mức 5 phút, 1 card RTX 3090 Ti. Bảng sinh tự động: `loadtest/summary.md`.

| Cache truy xuất | Người hỏi cùng lúc | Câu xong | Lỗi | Câu/phút | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|
| tắt | 1 | 13 | 0 | 2,8 | 18 | 37 |
| tắt | 2 | 21 | 0 | 4,3 | 23 | 51 |
| tắt | 4 | 21 | 0 | 4,5 | 36 | 103 |
| tắt | 8 | 18 | 0 | 3,8 | 85 | 253 |
| bật | 1 | 11 | 0 | 2,2 | 25 | 71 |
| bật | 4 | 23 | 0 | 4,7 | 40 | 94 |

- **Một card phục vụ khoảng 4 câu mỗi phút, bão hòa từ 2–4 người hỏi cùng lúc.** Thêm người thì chỉ chờ
  lâu hơn, không có câu nào lỗi. Không chạy mức 16 vì mức 8 đã không tăng throughput.
- **Nghẽn ở GPU**, không ở API: tiến trình API dùng dưới 1 core, GPU chạy 100%. Từ mức 2 lên mức 8, thời
  gian mỗi token ra tăng từ 0,021 lên 0,103 s. Mỗi câu đọc khoảng 50.000 token nên phần đọc prompt chiếm
  nhiều công suất.
- **Cache truy xuất không cho lợi đo được** (4 người: 4,7 so với 4,5 câu/phút): cache chỉ bớt phần truy xuất,
  còn phần lớn thời gian nằm ở LLM.
- Prometheus thu được cả API và vLLM; 13/13 truy vấn của dashboard Grafana có số liệu.

**Giới hạn của số đo tải:** mỗi mức chỉ 11–21 câu nên p95 dao động mạnh, chênh vài phần mười câu/phút
không kết luận được. Card bị chủ máy đặt trần 300 W (mặc định 450 W). Lượt đo độ trễ ở mục 2 chạy cùng
lúc trên card khác nhưng chung máy cá nhân.

## 4. Kiểm hội thoại nhiều lượt và hiệu lực

- **Lỗi "câu nối tiếp lặp lại câu 1"** (#172): không tái hiện được, cả trên `4f860a5` (trước #172) lẫn
  `5ceb987`, với 2 cặp câu, mỗi cặp chạy 1 lần. `standalone_question` của câu thứ hai đúng và giống nhau ở
  hai bản, nên chưa kết luận được nguyên nhân và chưa có bằng chứng `session_context` là cần thiết.
- **Route với `intake` mới**: nhóm 1 không đổi so với 29/11; nhóm 4 có 3/75 câu đổi từ từ chối sang truy
  xuất (q4-46, q4-67, q4-72), cả ba kết thúc `no_basis`, không câu nào trả lời bừa.
- **#176**: ngữ cảnh có Luật 69/2020/QH14 (Điều 24, 25) và NĐ 338/2025 (Điều 5), không bị gắn cờ, câu trả
  lời không nói luật có thể đã hết hiệu lực. Hạn chế: câu về tiền ký quỹ chỉ trả lời "Chính phủ quy định mức
  trần", không ra con số vì ngữ cảnh thiếu văn bản hướng dẫn.

## 5. Chưa làm

- Diễn tập `make demo-fallback`: chưa có khóa API của provider dự phòng.
