# Kết quả đánh chỉ mục và truy xuất

Số liệu chạy thật của GĐ 3. Cách chạy ở `docs/huong-dan-chay.md` mục 3.2.

## Đánh chỉ mục toàn kho (snapshot 2026-10-01)

| | |
|---|---|
| Ngày chạy | 2026-10-01 |
| Đầu vào | `data/processed/chunks.jsonl`, 32.715 chunk, sha256 `8b832428…5b2d` |
| Mô hình | `BAAI/bge-m3` (FlagEmbedding, fp16 trên GPU), dense 1024 chiều + sparse |
| Máy | Vast.ai, 1× RTX 3090 24 GB, Xeon E5 v4, Đài Loan; $0,25/giờ; cả buổi kể cả thời gian cài đặt và xử lý sự cố khoảng 1 giờ, dưới $0,3 |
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

## Truy xuất

Chưa đo. Chạy thử `Retriever.from_settings()` với BGE-M3 và reranker thật trên kho này là việc kế
tiếp của GĐ 3 (TODO).
