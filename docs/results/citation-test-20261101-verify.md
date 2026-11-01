# Citation evaluation: `test-20261101-verify.jsonl`

Split: `test` · độ phủ 119/129 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 28 | 28 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.737 | 0.929 | — | — | — | 1.000 | 12.140 | 28.860 |
| Nhóm 2: nhiều bước | 29 | 29 | 0 | 0.931 | 0.000 | 0.000 | 0.069 | 0.822 | 0.548 | — | — | — | 1.000 | 17.720 | 27.630 |
| Nhóm 3: hiệu lực | 29 | 29 | 0 | 0.966 | 0.000 | 0.000 | 0.035 | 0.357 | 0.389 | — | — | — | 1.000 | 13.020 | 22.850 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 18 | 8 | 0 | 0.250 | 0.000 | 0.000 | 0.750 | — | — | — | 0.750 | — | 1.000 | 11.360 | 15.620 |
| Nhóm 5: tính toán | 25 | 25 | 1 | 1.000 | 0.000 | 0.000 | 0.000 | 0.644 | 0.553 | 0.375 | — | — | 1.000 | 21.620 | 32.030 |
| Tổng | 129 | 119 | 1 | 0.924 | 0.000 | 0.000 | 0.076 | 0.641 | 0.578 | 0.375 | 0.750 | — | 1.000 | 15.530 | 29.480 |

Run này không có thông tin route (JSONL của graph baseline), nên không chấm route và tỷ lệ tách câu con.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: q4-01, q4-03, q4-04, q4-10, q4-11, q4-12, q4-13, q4-14, q4-15, q4-16.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
