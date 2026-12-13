# Chấm câu trả lời bằng Qwen3-32B: node150-agent-s46

Mô hình: `Qwen/Qwen3-32B-AWQ`, lời câu hỏi: `en`. 104 câu cần chấm, 104 đã chấm; mỗi ô là `trung bình (hợp lệ/đã hỏi)`, chỉ số None không tính vào trung bình.

| Chỉ số | tổng | nhóm 1 | nhóm 2 | nhóm 3 | nhóm 5 |
|---|---|---|---|---|---|
| faithfulness | 0.782 (104/104) | 0.857 (28/28) | 0.820 (25/25) | 0.759 (29/29) | 0.674 (22/22) |
| contradiction_rate | 0.158 (104/104) | 0.143 (28/28) | 0.180 (25/25) | 0.147 (29/29) | 0.167 (22/22) |
| context_recall | 0.860 (82/104) | 0.964 (28/28) | 0.860 (25/25) | 0.759 (29/29) | không áp dụng |
| context_precision | 0.792 (104/104) | 0.918 (28/28) | 0.845 (25/25) | 0.683 (29/29) | 0.718 (22/22) |
| answer_correctness | 0.533 (82/104) | 0.679 (28/28) | 0.577 (25/25) | 0.354 (29/29) | không áp dụng |
| ac_conclusion | 0.712 (104/104) | 0.857 (28/28) | 0.760 (25/25) | 0.621 (29/29) | 0.591 (22/22) |
| ac_no_contradiction | 0.904 (104/104) | 0.893 (28/28) | 0.960 (25/25) | 0.828 (29/29) | 0.955 (22/22) |
| correctness_expected | 0.639 (104/104) | 0.768 (28/28) | 0.670 (25/25) | 0.560 (29/29) | 0.545 (22/22) |
| answer_relevancy | 1.000 (104/104) | 1.000 (28/28) | 1.000 (25/25) | 1.000 (29/29) | 1.000 (22/22) |
| instability (TB) | - | - | - | - | - |
| câu lỗi | 0 | 0 | 0 | 0 | 0 |

Nhóm 5: context_recall và answer_correctness không áp dụng (đáp án là con số tự tính, không có nguyên văn trong điều luật); cột tổng của hai chỉ số này không gồm nhóm 5. Nhóm 5 đọc correctness_level, correctness_expected và `number_correct` của `eval-citations`.
Tổng input tokens: 739833.
Nguồn ngữ cảnh: {'chunks': 103, 'mixed': 1}; bị cắt: 0; log khác chunk: 0; đoạn generate đã bỏ vì ngân sách token: 0.
Câu bỏ qua theo lý do: group_4=1, not_answered=45.
