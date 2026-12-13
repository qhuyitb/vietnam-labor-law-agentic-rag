# Chấm câu trả lời bằng Qwen3-32B: node150-agent-s43

Mô hình: `Qwen/Qwen3-32B-AWQ`, lời câu hỏi: `en`. 104 câu cần chấm, 104 đã chấm; mỗi ô là `trung bình (hợp lệ/đã hỏi)`, chỉ số None không tính vào trung bình.

| Chỉ số | tổng | nhóm 1 | nhóm 2 | nhóm 3 | nhóm 5 |
|---|---|---|---|---|---|
| faithfulness | 0.819 (104/104) | 0.857 (28/28) | 0.914 (27/27) | 0.750 (26/26) | 0.739 (23/23) |
| contradiction_rate | 0.148 (104/104) | 0.143 (28/28) | 0.086 (27/27) | 0.189 (26/26) | 0.181 (23/23) |
| context_recall | 0.881 (81/104) | 0.964 (28/28) | 0.870 (27/27) | 0.801 (26/26) | không áp dụng |
| context_precision | 0.797 (104/104) | 0.925 (28/28) | 0.809 (27/27) | 0.736 (26/26) | 0.694 (23/23) |
| answer_correctness | 0.599 (81/104) | 0.679 (28/28) | 0.653 (27/27) | 0.456 (26/26) | không áp dụng |
| ac_conclusion | 0.740 (104/104) | 0.857 (28/28) | 0.815 (27/27) | 0.692 (26/26) | 0.565 (23/23) |
| ac_no_contradiction | 0.913 (104/104) | 0.893 (28/28) | 1.000 (27/27) | 0.808 (26/26) | 0.957 (23/23) |
| correctness_expected | 0.666 (104/104) | 0.768 (28/28) | 0.731 (27/27) | 0.567 (26/26) | 0.576 (23/23) |
| answer_relevancy | 1.000 (104/104) | 1.000 (28/28) | 1.000 (27/27) | 1.000 (26/26) | 1.000 (23/23) |
| instability (TB) | - | - | - | - | - |
| câu lỗi | 0 | 0 | 0 | 0 | 0 |

Nhóm 5: context_recall và answer_correctness không áp dụng (đáp án là con số tự tính, không có nguyên văn trong điều luật); cột tổng của hai chỉ số này không gồm nhóm 5. Nhóm 5 đọc correctness_level, correctness_expected và `number_correct` của `eval-citations`.
Tổng input tokens: 732759.
Nguồn ngữ cảnh: {'chunks': 101, 'mixed': 3}; bị cắt: 1; log khác chunk: 0; đoạn generate đã bỏ vì ngân sách token: 0.
Câu bỏ qua theo lý do: group_4=1, not_answered=45.
