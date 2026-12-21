# Chấm câu trả lời bằng Qwen3-32B: node150-agent-s44

Mô hình: `Qwen/Qwen3-32B-AWQ`, lời câu hỏi: `en`. 106 câu cần chấm, 106 đã chấm; mỗi ô là `trung bình (hợp lệ/đã hỏi)`, chỉ số None không tính vào trung bình.

| Chỉ số | tổng | nhóm 1 | nhóm 2 | nhóm 3 | nhóm 5 |
|---|---|---|---|---|---|
| faithfulness | 0.842 (106/106) | 0.929 (28/28) | 0.914 (27/27) | 0.810 (28/28) | 0.692 (23/23) |
| contradiction_rate | 0.127 (106/106) | 0.071 (28/28) | 0.086 (27/27) | 0.149 (28/28) | 0.217 (23/23) |
| context_recall | 0.876 (83/106) | 0.982 (28/28) | 0.870 (27/27) | 0.774 (28/28) | không áp dụng |
| context_precision | 0.774 (106/106) | 0.922 (28/28) | 0.814 (27/27) | 0.651 (28/28) | 0.696 (23/23) |
| answer_correctness | 0.542 (83/106) | 0.699 (28/28) | 0.616 (27/27) | 0.313 (28/28) | không áp dụng |
| ac_conclusion | 0.745 (106/106) | 0.893 (28/28) | 0.815 (27/27) | 0.571 (28/28) | 0.696 (23/23) |
| ac_no_contradiction | 0.906 (106/106) | 0.964 (28/28) | 1.000 (27/27) | 0.750 (28/28) | 0.913 (23/23) |
| correctness_expected | 0.667 (106/106) | 0.795 (28/28) | 0.713 (27/27) | 0.527 (28/28) | 0.630 (23/23) |
| answer_relevancy | 1.000 (106/106) | 1.000 (28/28) | 1.000 (27/27) | 1.000 (28/28) | 1.000 (23/23) |
| instability (TB) | - | - | - | - | - |
| câu lỗi | 0 | 0 | 0 | 0 | 0 |

Nhóm 5: context_recall và answer_correctness không áp dụng (đáp án là con số tự tính, không có nguyên văn trong điều luật); cột tổng của hai chỉ số này không gồm nhóm 5. Nhóm 5 đọc correctness_level, correctness_expected và `number_correct` của `eval-citations`.
Tổng input tokens: 762324.
Nguồn ngữ cảnh: {'chunks': 106}; bị cắt: 0; log khác chunk: 0; đoạn generate đã bỏ vì ngân sách token: 0.
Câu bỏ qua theo lý do: group_4=2, not_answered=42.
