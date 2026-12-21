# Chấm câu trả lời bằng Qwen3-32B: node150-agent-s45

Mô hình: `Qwen/Qwen3-32B-AWQ`, lời câu hỏi: `en`. 102 câu cần chấm, 102 đã chấm; mỗi ô là `trung bình (hợp lệ/đã hỏi)`, chỉ số None không tính vào trung bình.

| Chỉ số | tổng | nhóm 1 | nhóm 2 | nhóm 3 | nhóm 5 |
|---|---|---|---|---|---|
| faithfulness | 0.810 (102/102) | 0.889 (27/27) | 0.872 (26/26) | 0.773 (25/25) | 0.694 (24/24) |
| contradiction_rate | 0.130 (102/102) | 0.099 (27/27) | 0.109 (26/26) | 0.157 (25/25) | 0.160 (24/24) |
| context_recall | 0.900 (78/102) | 1.000 (27/27) | 0.929 (26/26) | 0.760 (25/25) | không áp dụng |
| context_precision | 0.794 (102/102) | 0.947 (27/27) | 0.833 (26/26) | 0.717 (25/25) | 0.660 (24/24) |
| answer_correctness | 0.565 (78/102) | 0.679 (27/27) | 0.614 (26/26) | 0.392 (25/25) | không áp dụng |
| ac_conclusion | 0.775 (102/102) | 0.889 (27/27) | 0.808 (26/26) | 0.680 (25/25) | 0.708 (24/24) |
| ac_no_contradiction | 0.922 (102/102) | 0.889 (27/27) | 1.000 (26/26) | 0.880 (25/25) | 0.917 (24/24) |
| correctness_expected | 0.681 (102/102) | 0.787 (27/27) | 0.721 (26/26) | 0.580 (25/25) | 0.625 (24/24) |
| answer_relevancy | 1.000 (102/102) | 1.000 (27/27) | 1.000 (26/26) | 1.000 (25/25) | 1.000 (24/24) |
| instability (TB) | - | - | - | - | - |
| câu lỗi | 0 | 0 | 0 | 0 | 0 |

Nhóm 5: context_recall và answer_correctness không áp dụng (đáp án là con số tự tính, không có nguyên văn trong điều luật); cột tổng của hai chỉ số này không gồm nhóm 5. Nhóm 5 đọc correctness_level, correctness_expected và `number_correct` của `eval-citations`.
Tổng input tokens: 725372.
Nguồn ngữ cảnh: {'chunks': 100, 'mixed': 2}; bị cắt: 0; log khác chunk: 0; đoạn generate đã bỏ vì ngân sách token: 0.
Câu bỏ qua theo lý do: group_4=2, not_answered=46.
