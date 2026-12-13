# Chấm câu trả lời bằng Qwen3-32B: node150-no-selfrag

Mô hình: `Qwen/Qwen3-32B-AWQ`, lời câu hỏi: `en`. 109 câu cần chấm, 109 đã chấm; mỗi ô là `trung bình (hợp lệ/đã hỏi)`, chỉ số None không tính vào trung bình.

| Chỉ số | tổng | nhóm 1 | nhóm 2 | nhóm 3 | nhóm 5 |
|---|---|---|---|---|---|
| faithfulness | 0.742 (109/109) | 0.889 (27/27) | 0.770 (29/29) | 0.676 (28/28) | 0.627 (25/25) |
| contradiction_rate | 0.190 (109/109) | 0.111 (27/27) | 0.184 (29/29) | 0.271 (28/28) | 0.190 (25/25) |
| context_recall | 0.847 (84/109) | 0.981 (27/27) | 0.839 (29/29) | 0.726 (28/28) | không áp dụng |
| context_precision | 0.760 (109/109) | 0.919 (27/27) | 0.807 (29/29) | 0.652 (28/28) | 0.651 (25/25) |
| answer_correctness | 0.537 (84/109) | 0.704 (27/27) | 0.556 (29/29) | 0.355 (28/28) | không áp dụng |
| ac_conclusion | 0.697 (109/109) | 0.889 (27/27) | 0.724 (29/29) | 0.607 (28/28) | 0.560 (25/25) |
| ac_no_contradiction | 0.881 (109/109) | 0.926 (27/27) | 0.966 (29/29) | 0.679 (28/28) | 0.960 (25/25) |
| correctness_expected | 0.610 (109/109) | 0.796 (27/27) | 0.603 (29/29) | 0.500 (28/28) | 0.540 (25/25) |
| answer_relevancy | 1.000 (109/109) | 1.000 (27/27) | 1.000 (29/29) | 1.000 (28/28) | 1.000 (25/25) |
| instability (TB) | - | - | - | - | - |
| câu lỗi | 0 | 0 | 0 | 0 | 0 |

Nhóm 5: context_recall và answer_correctness không áp dụng (đáp án là con số tự tính, không có nguyên văn trong điều luật); cột tổng của hai chỉ số này không gồm nhóm 5. Nhóm 5 đọc correctness_level, correctness_expected và `number_correct` của `eval-citations`.
Tổng input tokens: 779547.
Nguồn ngữ cảnh: {'chunks': 107, 'mixed': 2}; bị cắt: 0; log khác chunk: 0; đoạn generate đã bỏ vì ngân sách token: 0.
Câu bỏ qua theo lý do: group_4=3, not_answered=38.
