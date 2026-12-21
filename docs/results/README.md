# Kết quả đánh giá

Chỉ giữ kết quả dùng cho báo cáo:

| File | Nội dung |
|---|---|
| `gpu-session-20261206.md` | **Số chính** và độ trễ, đo tải, điều kiện đo của bản cuối (06/12) |
| `latency-dev125-20261215.md` | Độ trễ trên dev 125 câu của `node_split`, thử IDF bật/tắt (15/12) |
| `repeats-20261208-balanced.md` | Đo lặp 5 lượt trên tập kiểm thử cân bằng 150 câu, ablation trên bản cuối (08/12) |
| `cv-20261206-final.md` | Bảng đầy đủ của số chính: 375 câu, 5-fold, agent so với bản cơ sở |
| `agent-eval-20261122-batch3.md` | Lần đo trên 150 câu đợt 3 ngay sau khi khóa hệ thống (22/11), gồm các cấu hình ablation và phân tích câu sai |
| `freeze-20261122.md` | Bản khóa dùng cho lần đo 22/11 |
| `loadtest/` | Số liệu đo tải bằng Locust (06/12) |
| `figures/` | Biểu đồ Recall@k của truy xuất |

Kết quả các lượt trước (30/10–29/11) đã bỏ khỏi thư mục, vẫn còn trong lịch sử git. `TODO.md` và
`docs/notes/deviations.md` còn nhắc tên một số file đó; xem lại bằng:

```bash
git ls-tree --name-only 5ceb987 docs/results/             # danh sách file cũ
git show 5ceb987:docs/results/agent-eval-20261107.md      # mở một file
```
