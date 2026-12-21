# Chấm câu trả lời bằng Qwen3-32B: node150-rag-s45

Mô hình: `Qwen/Qwen3-32B-AWQ`, lời câu hỏi: `en`. 119 câu cần chấm, 119 đã chấm; mỗi ô là `trung bình (hợp lệ/đã hỏi)`, chỉ số None không tính vào trung bình.

| Chỉ số | tổng | nhóm 1 | nhóm 2 | nhóm 3 | nhóm 5 |
|---|---|---|---|---|---|
| faithfulness | 0.665 (119/119) | 0.833 (30/30) | 0.778 (30/30) | 0.581 (30/30) | 0.460 (29/29) |
| contradiction_rate | 0.284 (119/119) | 0.133 (30/30) | 0.172 (30/30) | 0.386 (30/30) | 0.448 (29/29) |
| context_recall | 0.772 (90/119) | 0.900 (30/30) | 0.844 (30/30) | 0.572 (30/30) | không áp dụng |
| context_precision | 0.733 (119/119) | 0.851 (30/30) | 0.786 (30/30) | 0.611 (30/30) | 0.683 (29/29) |
| answer_correctness | 0.504 (90/119) | 0.663 (30/30) | 0.540 (30/30) | 0.308 (30/30) | không áp dụng |
| ac_conclusion | 0.597 (119/119) | 0.833 (30/30) | 0.700 (30/30) | 0.467 (30/30) | 0.379 (29/29) |
| ac_no_contradiction | 0.874 (119/119) | 0.933 (30/30) | 0.933 (30/30) | 0.733 (30/30) | 0.897 (29/29) |
| correctness_expected | 0.567 (119/119) | 0.725 (30/30) | 0.642 (30/30) | 0.433 (30/30) | 0.466 (29/29) |
| answer_relevancy | 1.000 (119/119) | 1.000 (30/30) | 1.000 (30/30) | 1.000 (30/30) | 1.000 (29/29) |
| instability (TB) | - | - | - | - | - |
| câu lỗi | 0 | 0 | 0 | 0 | 0 |

Nhóm 5: context_recall và answer_correctness không áp dụng (đáp án là con số tự tính, không có nguyên văn trong điều luật); cột tổng của hai chỉ số này không gồm nhóm 5. Nhóm 5 đọc correctness_level, correctness_expected và `number_correct` của `eval-citations`.
Tổng input tokens: 918972.
Nguồn ngữ cảnh: {'chunks': 119}; bị cắt: 0; log khác chunk: 0; đoạn generate đã bỏ vì ngân sách token: 0.
Câu bỏ qua theo lý do: group_4=19, not_answered=12.
