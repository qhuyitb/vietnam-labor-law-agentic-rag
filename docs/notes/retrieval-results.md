# Kết quả đánh chỉ mục và truy xuất

Số liệu chạy thật của GĐ 3. Cách chạy ở `docs/huong-dan-chay.md` mục 3.2.

## Đánh chỉ mục toàn kho (snapshot 2026-10-01)

| | |
|---|---|
| Ngày chạy | 2026-10-01 |
| Đầu vào | `data/processed/chunks.jsonl`, 32.715 chunk, sha256 `8b832428…5b2d` |
| Mô hình | `BAAI/bge-m3` (FlagEmbedding, fp16 trên GPU), dense 1024 chiều + sparse |
| Máy | Vast.ai, 1× RTX 3090 24 GB, Xeon E5 v4, Đài Loan; $0,25/giờ |
| Batch | 32 |
| Qdrant | 1.12.4 trên máy cá nhân, ghi qua SSH tunnel ngược (`ssh -C -R 6333:...`), mạng 4G |
| Thời gian embedding + upsert | 4 phút 30 giây cho 16.096 chunk ngắn đầu tiên, rồi 8 phút 41 giây cho 16.619 chunk còn lại (`--resume`); tổng khoảng 13 phút |
| Kết quả | 32.715 point, trạng thái `green`, 8 segment, đủ 8 payload index |

Kiểm tra sau khi nạp (ở máy cá nhân): mọi `chunk_id` trong `chunks.jsonl` đều có point với đúng
`point_id` (thiếu 0, sai 0); 200 point lấy ngẫu nhiên có vector dense 1024 chiều đã chuẩn hóa,
sparse khác rỗng, payload dựng lại được `Chunk`.

So với CPU trên máy cá nhân (Inspiron 16 5620): 50 chunk đầu tiên mất 51 giây, khoảng 1 chunk/giây,
toàn kho ước hơn 9 giờ.

Hai sự cố trong lần chạy, đã ghi cách tránh vào hướng dẫn:

- Lần đầu dừng ở 16.096 point vì Qdrant trên máy cá nhân báo `Too many open files` (RocksDB, giới
  hạn mặc định 1024 file của Docker). Đã nâng `ulimits.nofile` lên 65535 trong
  `docker/docker-compose.yml`, khởi động lại Qdrant, chạy tiếp bằng `--resume`; không mất point nào.
- Mạng công ty chặn SSH ở cổng khác 22 (treo ở `banner exchange`), nên ba máy Vast đầu tiên tưởng
  là hỏng. Chạy bằng 4G thì thông.

## Truy xuất thử trên CPU (2026-10-02)

Lệnh `make search` (`src/lawrag/retrieval/search.py`), cấu hình mặc định: top_k 20 mỗi nhánh, RRF
k 60, giữ 8 sau rerank, chỉ điều khoản còn hiệu lực. Máy cá nhân 16 nhân, 15 GB RAM, không GPU.
Ba câu chạy hai lần, kết quả và thứ tự giống hệt nhau.

| Chặng | Thời gian |
|---|---|
| Nạp BGE-M3 và bge-reranker-v2-m3 | 10–14 s, một lần |
| Dense (gồm embedding câu hỏi) | 0,26–0,35 s |
| Sparse (gồm embedding câu hỏi lần nữa) | 0,21–0,30 s |
| Rerank 29 ứng viên sau RRF | 83–118 s |

| Câu hỏi | Điều đúng | Hạng |
|---|---|---|
| làm thêm giờ vào ban đêm được trả lương thế nào | BLLĐ 45/2019 Điều 98 | 1 |
| người lao động nghỉ việc được trợ cấp thôi việc bao nhiêu | BLLĐ 45/2019 Điều 46 | 5 |
| lao động nữ được nghỉ thai sản mấy tháng | BLLĐ 45/2019 Điều 139 | 1 |

Nhận xét:

- Toàn bộ thời gian nằm ở rerank. `CrossEncoder` lấy độ dài tối đa của tokenizer là 8.192 token,
  nên chunk dài được chấm nguyên văn. Thử riêng câu đầu với `max_length=512`: rerank còn 43 s
  (từ 111 s), top 3 vẫn là BLLĐ Điều 98, NĐ 145/2020 Điều 57, NĐ 05/2015 Điều 25. Vẫn quá chậm cho
  hỏi đáp: bge-reranker-v2-m3 (568 triệu tham số) nặng với CPU. Chưa chọn hướng xử lý (TODO GĐ 3).
- Embedding câu hỏi hai lần (nhánh dense và nhánh sparse mỗi nhánh tự gọi) chỉ tốn khoảng 0,25 s,
  chưa đáng sửa.
- Câu trợ cấp thôi việc: hạng 1 là văn bản cũ `06 TC/HCVX` (thập niên 1960) mà nguồn ghi còn hiệu
  lực, hạng 2–3 là NĐ 178/2024 về chính sách nghỉ thôi việc của cán bộ, công chức. Văn bản rất cũ
  được nguồn để "còn hiệu lực" chen lên đầu là vấn đề cần đo bằng bộ kiểm thử trước khi sửa.
- Văn bản BLLĐ hiện ra với trạng thái `expired_partial` (hết hiệu lực một phần) là đúng nguồn;
  bộ lọc mặc định giữ loại này vì phần lớn Điều vẫn còn hiệu lực.

### Rerank xếp theo độ dài (2026-10-02, chiều)

Nguyên nhân chính của 83–118 s là đệm: sentence-transformers gửi cả 29 ứng viên trong một lô và
đệm mọi cặp tới cặp dài nhất. 29 ứng viên của câu làm thêm giờ ban đêm dài 132–1.193 token (đo bằng
tokenizer của reranker), nên cả lô bị tính như 29 × 1.193 token. Xếp cặp theo độ dài rồi chấm từng
cặp (lô 1) thì mỗi cặp chỉ tốn đúng độ dài của nó, không cắt chữ nào:

| Cách chấm (cùng 29 ứng viên câu 1) | Thời gian | Điểm | Top 8 |
|---|---|---|---|
| Lô 32, không xếp (cũ) | 116 s | | |
| Xếp theo độ dài, lô 4 | 48 s | chênh 0,0000 | trùng |
| Xếp theo độ dài, lô 1 (đang dùng) | 42 s | trùng | trùng |
| Cắt 512 token (thử, không dùng) | 43 s | đổi | top 3 đổi thứ tự |

Chạy lại ba câu với `make search` sau khi sửa: rerank 37,7 / 39,6 / 41,1 s (trước 117,9 / 92,8 /
82,7 s), 8 chunk mỗi câu trùng từng hạng với lần chạy cũ. Không cắt 512 token vì 18,1% chunk dài
hơn 512 token (trên 3.000 chunk mẫu: trung vị 253, p90 661, dài nhất 2.128 token; chỉ 1,2% dài hơn
1.024).

Khoảng 40 s còn lại là giới hạn tính toán: khoảng 12 nghìn token mỗi câu qua mô hình 568 triệu tham
số. TEI bản CPU không chạy được mô hình này trên máy 15 GB (OOM ở warm-up, deviation #30). Nhanh hơn
nữa chỉ còn bớt ứng viên, đổi mô hình nhỏ hơn, hoặc chạy trên GPU.

## Đo truy xuất trên bộ kiểm thử đợt 1 (2026-10-02)

Bộ kiểm thử: `data/testset/questions_draft1.csv`, 50 câu do một thành viên viết (deviation #29).
Lượt rà soát đầu là rà soát bằng AI (chỉnh 13/50 câu); sau đó Tô Quang Huy và Nguyễn Văn Quang duyệt
lại cả 50 câu, thống nhất cả 50/50 câu và không đổi nhãn nào (người dùng xác nhận 2026-10-02), nên
nhãn dùng để đo là nhãn do người duyệt (deviation #31). Đồng thuận này là khi duyệt lại nhãn có sẵn,
không phải hai người gán nhãn độc lập, nên chưa tính Cohen's kappa. Chuyển bằng `make testset` sang `questions.jsonl`; mọi nhãn đều có
trong kho. 42 câu có điều khoản đúng được dùng để đo (8 câu nhóm 4 thuộc độ đo từ chối, đo khi có agent);
dev 12, test 30. Chưa tinh chỉnh tham số nào (top_k 20, RRF k 60, giữ 8), nên số dưới đây là đường
cơ sở, đo trên cả 42 câu. Lệnh: `make eval-retrieval`; kết quả từng câu ở
`docs/results/retrieval/2026-10-02T1737-all.json` (semantic, no-rerank) và
`docs/results/retrieval/2026-10-02T1810-all.json` (hybrid); hình ở `docs/results/figures/`.

| Cấu hình | Recall@1 | Recall@3 | Recall@5 | Recall@8 | MRR | nDCG@5 | Giây/câu |
|---|---|---|---|---|---|---|---|
| Semantic (cấu hình so sánh 2) | 0,393 | 0,607 | 0,726 | 0,786 | 0,604 | 0,613 | 0,25 |
| Hybrid RRF, không rerank | 0,429 | 0,619 | 0,714 | 0,750 | 0,639 | 0,633 | 0,68 |
| Hybrid + rerank (cấu hình 3) | 0,440 | 0,595 | 0,726 | 0,821 | 0,659 | 0,628 | 46,5 |

Recall@5 theo nhóm:

| Nhóm | n | Semantic | Hybrid RRF | Hybrid + rerank |
|---|---|---|---|---|
| 1 tra cứu trực tiếp | 15 | 0,93 | 1,00 | 1,00 |
| 2 nhiều bước | 10 | 0,80 | 0,75 | 0,60 |
| 3 hiệu lực | 10 | 0,20 | 0,10 | 0,40 |
| 5 tính toán | 7 | 0,93 | 0,93 | 0,79 |

Nhận xét:

- **Chưa đạt mục tiêu Recall@5 ≥ 0,85 của đề cương** (mục 6): cả ba cấu hình quanh 0,71–0,73. Nhóm
  1 và 5 đã tốt; điểm chung bị kéo xuống bởi nhóm 3 và nhóm 2.
- **Nhóm 3 (hiệu lực):** 8/10 câu hỏi mức lương tối thiểu vùng tại một ngày cụ thể. Các nghị định
  157/2018, 90/2019, 38/2022, 74/2024, 293/2025 gần như cùng nội dung, nên truy xuất thuần không chọn
  được đúng năm: ở cấp văn bản, top 5 chỉ chứa đúng nghị định ở 30–35% câu (semantic, RRF), và khoảng
  1/3 chunk top 5 là phụ lục danh mục địa bàn thay vì Điều 3 nêu mức lương. Rerank kéo được 3 câu lên
  (q3-01, q3-02, q3-10). Chọn văn bản theo thời điểm là việc của node `filter_validity` với `as_of`,
  chưa có trong truy xuất.
- **Rerank không làm tốt lên tổng thể** (Recall@5 bằng semantic) mà đổi chỗ: tốt lên ở nhóm 3, kém đi
  ở 5 câu nhiều nhãn (q2-02, q2-03, q2-04, q5-02, q5-07). Ở các câu này rerank đẩy văn bản cũ cùng chủ
  đề (NĐ 05/2015, TT 23/2015) lên trên, làm một trong hai điều khoản đúng (thường của BLLĐ hoặc NĐ
  145/2020) rơi khỏi top 5. Cross-encoder chấm từng chunk độc lập nên không giữ được độ phủ cả hai văn
  bản mà câu nhiều bước cần.
- Hybrid RRF không hơn semantic trên bộ này; nhánh sparse giúp ở Recall@1 (0,43 so với 0,39) nhưng
  thua ở Recall@8.
- Bộ câu hỏi còn hẹp: 27/42 nhãn rơi vào BLLĐ 45/2019/QH14, nhóm 3 tập trung vào lương tối thiểu,
  nhóm 2 và 5 phần lớn là cặp BLLĐ Điều 98 + NĐ 145/2020. Các kết luận trên cần kiểm lại khi bộ kiểm
  thử đủ 150–200 câu.

Hình cho báo cáo: `docs/results/figures/recall-by-group.png` (Recall@5 theo nhóm, ba cấu hình) và
`docs/results/figures/recall-at-k.png` (Recall@k, k = 1, 3, 5, 8). Thời gian chạy để ở bảng vì ba
cấu hình chênh nhau hai bậc độ lớn.
