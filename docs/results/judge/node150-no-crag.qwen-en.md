# Chấm câu trả lời bằng Qwen3-32B: node150-no-crag

Mô hình: `Qwen/Qwen3-32B-AWQ`, lời câu hỏi: `en`. 106 câu cần chấm, 106 đã chấm; mỗi ô là `trung bình (hợp lệ/đã hỏi)`, chỉ số None không tính vào trung bình.

| Chỉ số | tổng | nhóm 1 | nhóm 2 | nhóm 3 | nhóm 5 |
|---|---|---|---|---|---|
| faithfulness | 0.798 (106/106) | 0.889 (27/27) | 0.875 (28/28) | 0.785 (24/24) | 0.639 (27/27) |
| contradiction_rate | 0.140 (106/106) | 0.099 (27/27) | 0.125 (28/28) | 0.194 (24/24) | 0.148 (27/27) |
| context_recall | 0.865 (79/106) | 0.981 (27/27) | 0.875 (28/28) | 0.722 (24/24) | không áp dụng |
| context_precision | 0.793 (106/106) | 0.938 (27/27) | 0.843 (28/28) | 0.663 (24/24) | 0.714 (27/27) |
| answer_correctness | 0.520 (79/106) | 0.700 (27/27) | 0.544 (28/28) | 0.288 (24/24) | không áp dụng |
| ac_conclusion | 0.660 (106/106) | 0.889 (27/27) | 0.714 (28/28) | 0.583 (24/24) | 0.444 (27/27) |
| ac_no_contradiction | 0.906 (106/106) | 0.926 (27/27) | 0.964 (28/28) | 0.792 (24/24) | 0.926 (27/27) |
| correctness_expected | 0.604 (106/106) | 0.787 (27/27) | 0.661 (28/28) | 0.490 (24/24) | 0.463 (27/27) |
| answer_relevancy | 1.000 (106/106) | 1.000 (27/27) | 1.000 (28/28) | 1.000 (24/24) | 1.000 (27/27) |
| instability (TB) | - | - | - | - | - |
| câu lỗi | 0 | 0 | 0 | 0 | 0 |

Nhóm 5: context_recall và answer_correctness không áp dụng (đáp án là con số tự tính, không có nguyên văn trong điều luật); cột tổng của hai chỉ số này không gồm nhóm 5. Nhóm 5 đọc correctness_level, correctness_expected và `number_correct` của `eval-citations`.
Tổng input tokens: 762780.
Nguồn ngữ cảnh: {'chunks': 106}; bị cắt: 0; log khác chunk: 0; đoạn generate đã bỏ vì ngân sách token: 0.
Câu bỏ qua theo lý do: group_4=3, not_answered=41.
