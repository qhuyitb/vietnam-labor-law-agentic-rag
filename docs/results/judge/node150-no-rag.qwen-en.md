# Chấm câu trả lời bằng Qwen3-32B: node150-no-rag

Mô hình: `Qwen/Qwen3-32B-AWQ`, lời câu hỏi: `en`. 118 câu cần chấm, 118 đã chấm; mỗi ô là `trung bình (hợp lệ/đã hỏi)`, chỉ số None không tính vào trung bình.

| Chỉ số | tổng | nhóm 1 | nhóm 2 | nhóm 3 | nhóm 5 |
|---|---|---|---|---|---|
| faithfulness | - (0/118) | - (0/30) | - (0/30) | - (0/28) | - (0/30) |
| contradiction_rate | - (0/118) | - (0/30) | - (0/30) | - (0/28) | - (0/30) |
| context_recall | - (0/118) | - (0/30) | - (0/30) | - (0/28) | không áp dụng |
| context_precision | - (0/118) | - (0/30) | - (0/30) | - (0/28) | - (0/30) |
| answer_correctness | 0.191 (88/118) | 0.219 (30/30) | 0.151 (30/30) | 0.204 (28/28) | không áp dụng |
| ac_conclusion | 0.347 (118/118) | 0.467 (30/30) | 0.333 (30/30) | 0.286 (28/28) | 0.300 (30/30) |
| ac_no_contradiction | 0.788 (118/118) | 0.867 (30/30) | 0.833 (30/30) | 0.607 (28/28) | 0.833 (30/30) |
| correctness_expected | 0.339 (118/118) | 0.392 (30/30) | 0.342 (30/30) | 0.268 (28/28) | 0.350 (30/30) |
| answer_relevancy | 1.000 (118/118) | 1.000 (30/30) | 1.000 (30/30) | 1.000 (28/28) | 1.000 (30/30) |
| instability (TB) | - | - | - | - | - |
| câu lỗi | 0 | 0 | 0 | 0 | 0 |

Nhóm 5: context_recall và answer_correctness không áp dụng (đáp án là con số tự tính, không có nguyên văn trong điều luật); cột tổng của hai chỉ số này không gồm nhóm 5. Nhóm 5 đọc correctness_level, correctness_expected và `number_correct` của `eval-citations`.
Tổng input tokens: 123945.
Nguồn ngữ cảnh: {'none': 118}; bị cắt: 0; log khác chunk: 0; đoạn generate đã bỏ vì ngân sách token: 0.
Câu bỏ qua theo lý do: group_4=16, not_answered=16.
