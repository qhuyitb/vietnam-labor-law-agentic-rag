# Chấm câu trả lời bằng Qwen3-32B: node150-rag-s46

Mô hình: `Qwen/Qwen3-32B-AWQ`, lời câu hỏi: `en`. 119 câu cần chấm, 119 đã chấm; mỗi ô là `trung bình (hợp lệ/đã hỏi)`, chỉ số None không tính vào trung bình.

| Chỉ số | tổng | nhóm 1 | nhóm 2 | nhóm 3 | nhóm 5 |
|---|---|---|---|---|---|
| faithfulness | 0.661 (119/119) | 0.833 (30/30) | 0.775 (30/30) | 0.575 (30/30) | 0.454 (29/29) |
| contradiction_rate | 0.286 (119/119) | 0.133 (30/30) | 0.175 (30/30) | 0.397 (30/30) | 0.445 (29/29) |
| context_recall | 0.785 (90/119) | 0.917 (30/30) | 0.833 (30/30) | 0.606 (30/30) | không áp dụng |
| context_precision | 0.741 (119/119) | 0.851 (30/30) | 0.785 (30/30) | 0.638 (30/30) | 0.689 (29/29) |
| answer_correctness | 0.503 (90/119) | 0.659 (30/30) | 0.537 (30/30) | 0.312 (30/30) | không áp dụng |
| ac_conclusion | 0.588 (119/119) | 0.833 (30/30) | 0.667 (30/30) | 0.467 (30/30) | 0.379 (29/29) |
| ac_no_contradiction | 0.908 (119/119) | 0.933 (30/30) | 0.967 (30/30) | 0.767 (30/30) | 0.966 (29/29) |
| correctness_expected | 0.569 (119/119) | 0.733 (30/30) | 0.658 (30/30) | 0.433 (30/30) | 0.448 (29/29) |
| answer_relevancy | 1.000 (119/119) | 1.000 (30/30) | 1.000 (30/30) | 1.000 (30/30) | 1.000 (29/29) |
| instability (TB) | - | - | - | - | - |
| câu lỗi | 0 | 0 | 0 | 0 | 0 |

Nhóm 5: context_recall và answer_correctness không áp dụng (đáp án là con số tự tính, không có nguyên văn trong điều luật); cột tổng của hai chỉ số này không gồm nhóm 5. Nhóm 5 đọc correctness_level, correctness_expected và `number_correct` của `eval-citations`.
Tổng input tokens: 918098.
Nguồn ngữ cảnh: {'chunks': 119}; bị cắt: 0; log khác chunk: 0; đoạn generate đã bỏ vì ngân sách token: 0.
Câu bỏ qua theo lý do: group_4=19, not_answered=12.
