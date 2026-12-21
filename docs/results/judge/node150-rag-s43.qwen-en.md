# Chấm câu trả lời bằng Qwen3-32B: node150-rag-s43

Mô hình: `Qwen/Qwen3-32B-AWQ`, lời câu hỏi: `en`. 119 câu cần chấm, 119 đã chấm; mỗi ô là `trung bình (hợp lệ/đã hỏi)`, chỉ số None không tính vào trung bình.

| Chỉ số | tổng | nhóm 1 | nhóm 2 | nhóm 3 | nhóm 5 |
|---|---|---|---|---|---|
| faithfulness | 0.675 (119/119) | 0.867 (30/30) | 0.767 (30/30) | 0.597 (30/30) | 0.463 (29/29) |
| contradiction_rate | 0.292 (119/119) | 0.133 (30/30) | 0.183 (30/30) | 0.386 (30/30) | 0.471 (29/29) |
| context_recall | 0.785 (90/119) | 0.917 (30/30) | 0.844 (30/30) | 0.594 (30/30) | không áp dụng |
| context_precision | 0.737 (119/119) | 0.846 (30/30) | 0.783 (30/30) | 0.610 (30/30) | 0.707 (29/29) |
| answer_correctness | 0.517 (90/119) | 0.676 (30/30) | 0.540 (30/30) | 0.334 (30/30) | không áp dụng |
| ac_conclusion | 0.571 (119/119) | 0.833 (30/30) | 0.667 (30/30) | 0.467 (30/30) | 0.310 (29/29) |
| ac_no_contradiction | 0.891 (119/119) | 0.933 (30/30) | 0.967 (30/30) | 0.733 (30/30) | 0.931 (29/29) |
| correctness_expected | 0.550 (119/119) | 0.750 (30/30) | 0.642 (30/30) | 0.442 (30/30) | 0.362 (29/29) |
| answer_relevancy | 1.000 (119/119) | 1.000 (30/30) | 1.000 (30/30) | 1.000 (30/30) | 1.000 (29/29) |
| instability (TB) | - | - | - | - | - |
| câu lỗi | 0 | 0 | 0 | 0 | 0 |

Nhóm 5: context_recall và answer_correctness không áp dụng (đáp án là con số tự tính, không có nguyên văn trong điều luật); cột tổng của hai chỉ số này không gồm nhóm 5. Nhóm 5 đọc correctness_level, correctness_expected và `number_correct` của `eval-citations`.
Tổng input tokens: 916290.
Nguồn ngữ cảnh: {'chunks': 119}; bị cắt: 0; log khác chunk: 0; đoạn generate đã bỏ vì ngân sách token: 0.
Câu bỏ qua theo lý do: group_4=18, not_answered=13.
