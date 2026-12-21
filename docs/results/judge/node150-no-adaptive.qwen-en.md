# Chấm câu trả lời bằng Qwen3-32B: node150-no-adaptive

Mô hình: `Qwen/Qwen3-32B-AWQ`, lời câu hỏi: `en`. 103 câu cần chấm, 103 đã chấm; mỗi ô là `trung bình (hợp lệ/đã hỏi)`, chỉ số None không tính vào trung bình.

| Chỉ số | tổng | nhóm 1 | nhóm 2 | nhóm 3 | nhóm 5 |
|---|---|---|---|---|---|
| faithfulness | 0.826 (103/103) | 0.889 (27/27) | 0.833 (28/28) | 0.792 (26/26) | 0.780 (22/22) |
| contradiction_rate | 0.131 (103/103) | 0.099 (27/27) | 0.167 (28/28) | 0.122 (26/26) | 0.136 (22/22) |
| context_recall | 0.874 (81/103) | 1.000 (27/27) | 0.875 (28/28) | 0.744 (26/26) | không áp dụng |
| context_precision | 0.803 (103/103) | 0.956 (27/27) | 0.866 (28/28) | 0.717 (26/26) | 0.638 (22/22) |
| answer_correctness | 0.528 (81/103) | 0.704 (27/27) | 0.521 (28/28) | 0.351 (26/26) | không áp dụng |
| ac_conclusion | 0.777 (103/103) | 0.889 (27/27) | 0.750 (28/28) | 0.731 (26/26) | 0.727 (22/22) |
| ac_no_contradiction | 0.913 (103/103) | 0.926 (27/27) | 0.964 (28/28) | 0.846 (26/26) | 0.909 (22/22) |
| correctness_expected | 0.665 (103/103) | 0.787 (27/27) | 0.652 (28/28) | 0.548 (26/26) | 0.670 (22/22) |
| answer_relevancy | 1.000 (103/103) | 1.000 (27/27) | 1.000 (28/28) | 1.000 (26/26) | 1.000 (22/22) |
| instability (TB) | - | - | - | - | - |
| câu lỗi | 0 | 0 | 0 | 0 | 0 |

Nhóm 5: context_recall và answer_correctness không áp dụng (đáp án là con số tự tính, không có nguyên văn trong điều luật); cột tổng của hai chỉ số này không gồm nhóm 5. Nhóm 5 đọc correctness_level, correctness_expected và `number_correct` của `eval-citations`.
Tổng input tokens: 712673.
Nguồn ngữ cảnh: {'chunks': 101, 'mixed': 2}; bị cắt: 0; log khác chunk: 0; đoạn generate đã bỏ vì ngân sách token: 0.
Câu bỏ qua theo lý do: group_4=2, not_answered=45.
