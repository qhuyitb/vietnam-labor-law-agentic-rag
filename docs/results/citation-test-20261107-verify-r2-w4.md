# Citation evaluation: `test-20261107-verify-r2-w4.jsonl`

Split: `test` · độ phủ 129/129 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 28 | 28 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.750 | 0.964 | — | — | — | 1.000 | 12.430 | 23.220 |
| Nhóm 2: nhiều bước | 29 | 29 | 0 | 0.966 | 0.000 | 0.000 | 0.035 | 0.841 | 0.581 | — | — | — | 1.000 | 15.330 | 29.830 |
| Nhóm 3: hiệu lực | 29 | 29 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.341 | 0.361 | — | — | — | 1.000 | 13.110 | 34.480 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 18 | 18 | 0 | 0.500 | 0.000 | 0.000 | 0.500 | — | — | — | 0.625 | 0.000 | 1.000 | 12.670 | 32.470 |
| Nhóm 5: tính toán | 25 | 25 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.667 | 0.592 | 0.360 | — | — | 1.000 | 19.380 | 29.390 |
| Tổng | 129 | 129 | 0 | 0.922 | 0.000 | 0.000 | 0.077 | 0.648 | 0.600 | 0.360 | 0.625 | 0.000 | 1.000 | 14.140 | 29.830 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 28 | 1.000 | 0.964 | 0.000 | 0 | — | — |
| Nhóm 2: nhiều bước | 29 | 0.966 | 0.964 | 0.035 | 0 | — | — |
| Nhóm 3: hiệu lực | 29 | 1.000 | 0.414 | 0.000 | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 8 | 0.375 | 0.625 |
| Nhóm 5: tính toán | 25 | 1.000 | 0.880 | 0.000 | 0 | — | — |
| Tổng | 111 | 0.991 | 0.800 | 0.009 | 8 | 0.375 | 0.625 |

Loại câu × outcome: `answerable->answered` 110, `answerable->no_basis` 1, `out_of_scope->answered` 6, `out_of_scope->no_basis` 4, `unanswerable->answered` 3, `unanswerable->no_basis` 5.

Run này không có thông tin route (JSONL của graph baseline), nên không chấm route và tỷ lệ tách câu con.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
