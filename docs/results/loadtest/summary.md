# Đo tải API bằng Locust

Sinh bởi `python -m lawrag.eval.loadtest_report`. Độ trễ tính bằng giây, throughput là số
câu hỏi xong mỗi phút (gồm cả câu lỗi). Cách chạy ở `docs/huong-dan-chay.md`.

| Nhãn | User | Câu | Lỗi | Câu/phút | p50 (s) | p95 (s) | Max (s) |
|---|---:|---:|---:|---:|---:|---:|---:|
| 20261206-invoke-cache-false | 1 | 13 | 0 | 2.8 | 18.0 | 37.0 | 37.1 |
| 20261206-invoke-cache-false | 2 | 21 | 0 | 4.3 | 23.0 | 51.0 | 90.1 |
| 20261206-invoke-cache-false | 4 | 21 | 0 | 4.5 | 36.0 | 103.0 | 125.0 |
| 20261206-invoke-cache-false | 8 | 18 | 0 | 3.8 | 85.0 | 253.0 | 252.5 |
| 20261206-invoke-cache-true | 1 | 11 | 0 | 2.2 | 25.0 | 71.0 | 70.7 |
| 20261206-invoke-cache-true | 4 | 23 | 0 | 4.7 | 40.0 | 94.0 | 129.1 |
