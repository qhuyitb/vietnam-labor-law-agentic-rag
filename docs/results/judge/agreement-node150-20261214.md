# Độ đồng thuận Jev và người gán nhãn

Ngưỡng cố định trước khi xem nhãn: faithfulness == 1,0 là có; relevancy >= 0,5 là có; độ đúng của Jev lấy mức có xác suất cao nhất (argmax) của `correctness_level`. Khoảng trong ngoặc vuông là CI 95% bootstrap (1000 lần, seed 42). Nhãn người dùng để so là bản `--labels`.

## node150-agent-s43.qwen-en

### Độ đúng (người 0–4)

n = 30 (chưa gán nhãn: 0, Jev lỗi hoặc thiếu điểm: 0)

- Level argmax, kappa trọng số tuyến tính: 0,62 [0,44; 0,75]
- Level argmax, Spearman: 0,86 [0,74; 0,93]

Answer Correctness (F1):

n = 23 (chưa gán nhãn: 0, Jev lỗi hoặc thiếu điểm: 7)

- Spearman: 0,63 [0,33; 0,83]

### Faithfulness (== 1,0) so với human_faithful

n = 30 (chưa gán nhãn: 0, Jev lỗi hoặc thiếu điểm: 0)

- Kappa Cohen: 0,68 [0,37; 0,93]
- Độ chính xác: 0,87 [0,73; 0,97]
- Tỉ lệ chấp nhận sai (người nói không, Jev nói có): 12,5% (1/8)

### Relevancy (>= 0,5) so với human_relevant

n = 30 (chưa gán nhãn: 0, Jev lỗi hoặc thiếu điểm: 0)

- Kappa Cohen: 0,00 [0,00; 0,00]
- Độ chính xác: 0,97 [0,90; 1,00]
- Tỉ lệ chấp nhận sai (người nói không, Jev nói có): 100,0% (1/1)
