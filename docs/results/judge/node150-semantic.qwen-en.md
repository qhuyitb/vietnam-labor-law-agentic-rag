# Chấm câu trả lời bằng Qwen3-32B: node150-semantic

Mô hình: `Qwen/Qwen3-32B-AWQ`, lời câu hỏi: `en`. 120 câu cần chấm, 120 đã chấm; mỗi ô là `trung bình (hợp lệ/đã hỏi)`, chỉ số None không tính vào trung bình.

| Chỉ số | tổng | nhóm 1 | nhóm 2 | nhóm 3 | nhóm 5 |
|---|---|---|---|---|---|
| faithfulness | 0.667 (120/120) | 0.850 (30/30) | 0.842 (30/30) | 0.492 (30/30) | 0.486 (30/30) |
| contradiction_rate | 0.261 (120/120) | 0.083 (30/30) | 0.133 (30/30) | 0.386 (30/30) | 0.443 (30/30) |
| context_recall | 0.797 (90/120) | 0.900 (30/30) | 0.894 (30/30) | 0.597 (30/30) | không áp dụng |
| context_precision | 0.646 (120/120) | 0.726 (30/30) | 0.665 (30/30) | 0.538 (30/30) | 0.656 (30/30) |
| answer_correctness | 0.461 (90/120) | 0.558 (30/30) | 0.594 (30/30) | 0.231 (30/30) | không áp dụng |
| ac_conclusion | 0.608 (120/120) | 0.833 (30/30) | 0.733 (30/30) | 0.433 (30/30) | 0.433 (30/30) |
| ac_no_contradiction | 0.833 (120/120) | 0.900 (30/30) | 0.933 (30/30) | 0.667 (30/30) | 0.833 (30/30) |
| correctness_expected | 0.569 (120/120) | 0.708 (30/30) | 0.667 (30/30) | 0.408 (30/30) | 0.492 (30/30) |
| answer_relevancy | 1.000 (120/120) | 1.000 (30/30) | 1.000 (30/30) | 1.000 (30/30) | 1.000 (30/30) |
| instability (TB) | - | - | - | - | - |
| câu lỗi | 0 | 0 | 0 | 0 | 0 |

Nhóm 5: context_recall và answer_correctness không áp dụng (đáp án là con số tự tính, không có nguyên văn trong điều luật); cột tổng của hai chỉ số này không gồm nhóm 5. Nhóm 5 đọc correctness_level, correctness_expected và `number_correct` của `eval-citations`.
Tổng input tokens: 803256.
Nguồn ngữ cảnh: {'chunks': 120}; bị cắt: 0; log khác chunk: 0; đoạn generate đã bỏ vì ngân sách token: 0.
Câu bỏ qua theo lý do: group_4=15, not_answered=15.
