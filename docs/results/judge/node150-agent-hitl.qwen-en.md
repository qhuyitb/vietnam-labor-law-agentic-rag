# Chấm câu trả lời bằng Qwen3-32B: node150-agent-hitl

Mô hình: `Qwen/Qwen3-32B-AWQ`, lời câu hỏi: `en`. 14 câu cần chấm, 14 đã chấm; mỗi ô là `trung bình (hợp lệ/đã hỏi)`, chỉ số None không tính vào trung bình.

| Chỉ số | tổng | nhóm 1 | nhóm 2 | nhóm 3 | nhóm 5 |
|---|---|---|---|---|---|
| faithfulness | 0.714 (14/14) | 0.571 (7/7) | 1.000 (2/2) | 1.000 (2/2) | 0.667 (3/3) |
| contradiction_rate | 0.286 (14/14) | 0.429 (7/7) | 0.000 (2/2) | 0.000 (2/2) | 0.333 (3/3) |
| context_recall | 0.727 (11/14) | 0.714 (7/7) | 0.500 (2/2) | 1.000 (2/2) | không áp dụng |
| context_precision | 0.785 (14/14) | 0.718 (7/7) | 0.917 (2/2) | 0.750 (2/2) | 0.875 (3/3) |
| answer_correctness | 0.324 (11/14) | 0.200 (7/7) | 0.333 (2/2) | 0.750 (2/2) | không áp dụng |
| ac_conclusion | 0.357 (14/14) | 0.286 (7/7) | 0.500 (2/2) | 1.000 (2/2) | 0.000 (3/3) |
| ac_no_contradiction | 0.786 (14/14) | 0.571 (7/7) | 1.000 (2/2) | 1.000 (2/2) | 1.000 (3/3) |
| correctness_expected | 0.411 (14/14) | 0.357 (7/7) | 0.500 (2/2) | 0.625 (2/2) | 0.333 (3/3) |
| answer_relevancy | 1.000 (14/14) | 1.000 (7/7) | 1.000 (2/2) | 1.000 (2/2) | 1.000 (3/3) |
| instability (TB) | - | - | - | - | - |
| câu lỗi | 0 | 0 | 0 | 0 | 0 |

Nhóm 5: context_recall và answer_correctness không áp dụng (đáp án là con số tự tính, không có nguyên văn trong điều luật); cột tổng của hai chỉ số này không gồm nhóm 5. Nhóm 5 đọc correctness_level, correctness_expected và `number_correct` của `eval-citations`.
Tổng input tokens: 100243.
Nguồn ngữ cảnh: {'chunks': 14}; bị cắt: 0; log khác chunk: 0; đoạn generate đã bỏ vì ngân sách token: 0.
Câu bỏ qua theo lý do: không.
