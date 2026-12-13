# Chấm câu trả lời bằng Qwen3-32B: node150-no-calc

Mô hình: `Qwen/Qwen3-32B-AWQ`, lời câu hỏi: `en`. 17 câu cần chấm, 17 đã chấm; mỗi ô là `trung bình (hợp lệ/đã hỏi)`, chỉ số None không tính vào trung bình.

| Chỉ số | tổng | nhóm 5 |
|---|---|---|
| faithfulness | 0.433 (17/17) | 0.433 (17/17) |
| contradiction_rate | 0.520 (17/17) | 0.520 (17/17) |
| context_recall | - (0/17) | không áp dụng |
| context_precision | 0.785 (17/17) | 0.785 (17/17) |
| answer_correctness | - (0/17) | không áp dụng |
| ac_conclusion | 0.412 (17/17) | 0.412 (17/17) |
| ac_no_contradiction | 1.000 (17/17) | 1.000 (17/17) |
| correctness_expected | 0.412 (17/17) | 0.412 (17/17) |
| answer_relevancy | 1.000 (17/17) | 1.000 (17/17) |
| instability (TB) | - | - |
| câu lỗi | 0 | 0 |

Nhóm 5: context_recall và answer_correctness không áp dụng (đáp án là con số tự tính, không có nguyên văn trong điều luật); cột tổng của hai chỉ số này không gồm nhóm 5. Nhóm 5 đọc correctness_level, correctness_expected và `number_correct` của `eval-citations`.
Tổng input tokens: 144306.
Nguồn ngữ cảnh: {'chunks': 16, 'mixed': 1}; bị cắt: 0; log khác chunk: 0; đoạn generate đã bỏ vì ngân sách token: 0.
Câu bỏ qua theo lý do: not_answered=13.
