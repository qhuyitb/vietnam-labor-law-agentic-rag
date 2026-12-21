# Chấm câu trả lời bằng Qwen3-32B: node150-agent-s42

Mô hình: `Qwen/Qwen3-32B-AWQ`, lời câu hỏi: `en`. 107 câu cần chấm, 107 đã chấm; mỗi ô là `trung bình (hợp lệ/đã hỏi)`, chỉ số None không tính vào trung bình.

| Chỉ số | tổng | nhóm 1 | nhóm 2 | nhóm 3 | nhóm 5 |
|---|---|---|---|---|---|
| faithfulness | 0.806 (107/107) | 0.893 (28/28) | 0.833 (28/28) | 0.795 (28/28) | 0.681 (23/23) |
| contradiction_rate | 0.151 (107/107) | 0.107 (28/28) | 0.167 (28/28) | 0.161 (28/28) | 0.174 (23/23) |
| context_recall | 0.887 (84/107) | 0.982 (28/28) | 0.857 (28/28) | 0.821 (28/28) | không áp dụng |
| context_precision | 0.813 (107/107) | 0.954 (28/28) | 0.820 (28/28) | 0.738 (28/28) | 0.722 (23/23) |
| answer_correctness | 0.573 (84/107) | 0.687 (28/28) | 0.637 (28/28) | 0.394 (28/28) | không áp dụng |
| ac_conclusion | 0.720 (107/107) | 0.893 (28/28) | 0.750 (28/28) | 0.607 (28/28) | 0.609 (23/23) |
| ac_no_contradiction | 0.907 (107/107) | 0.929 (28/28) | 0.964 (28/28) | 0.786 (28/28) | 0.957 (23/23) |
| correctness_expected | 0.647 (107/107) | 0.777 (28/28) | 0.688 (28/28) | 0.554 (28/28) | 0.554 (23/23) |
| answer_relevancy | 1.000 (107/107) | 1.000 (28/28) | 1.000 (28/28) | 1.000 (28/28) | 1.000 (23/23) |
| instability (TB) | - | - | - | - | - |
| câu lỗi | 0 | 0 | 0 | 0 | 0 |

Nhóm 5: context_recall và answer_correctness không áp dụng (đáp án là con số tự tính, không có nguyên văn trong điều luật); cột tổng của hai chỉ số này không gồm nhóm 5. Nhóm 5 đọc correctness_level, correctness_expected và `number_correct` của `eval-citations`.
Tổng input tokens: 753064.
Nguồn ngữ cảnh: {'chunks': 104, 'mixed': 3}; bị cắt: 0; log khác chunk: 0; đoạn generate đã bỏ vì ngân sách token: 0.
Câu bỏ qua theo lý do: group_4=1, not_answered=42.
