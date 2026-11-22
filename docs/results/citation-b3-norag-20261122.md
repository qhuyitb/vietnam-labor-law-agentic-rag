# Citation evaluation: `b3-norag-20261122.jsonl`

Split: `all` · độ phủ 150/150 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 25 | 25 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | 0.000 | 5.920 | 9.660 |
| Nhóm 2: nhiều bước | 25 | 25 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | 0.000 | 8.380 | 17.110 |
| Nhóm 3: hiệu lực | 35 | 35 | 0 | 0.771 | 0.000 | 0.000 | 0.229 | 0.000 | 0.000 | — | — | — | 0.000 | 8.530 | 17.830 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 25 | 25 | 0 | 0.640 | 0.000 | 0.000 | 0.360 | — | — | — | 0.154 | 0.000 | 0.000 | 4.440 | 9.040 |
| Nhóm 5: tính toán | 40 | 40 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.475 | — | — | 0.000 | 10.690 | 19.970 |
| Tổng | 150 | 150 | 0 | 0.887 | 0.000 | 0.000 | 0.113 | 0.000 | 0.000 | 0.475 | 0.154 | 0.000 | 0.000 | 7.830 | 17.250 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 25 | 1.000 | 0.000 | 0.000 | 0 | — | — |
| Nhóm 2: nhiều bước | 25 | 1.000 | 0.000 | 0.000 | 0 | — | — |
| Nhóm 3: hiệu lực | 35 | 0.771 | 0.000 | 0.229 | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 13 | 0.846 | 0.154 |
| Nhóm 5: tính toán | 40 | 1.000 | 0.000 | 0.000 | 0 | — | — |
| Tổng | 125 | 0.936 | 0.000 | 0.064 | 13 | 0.846 | 0.154 |

Loại câu × outcome: `answerable->answered` 117, `answerable->no_basis` 8, `out_of_scope->answered` 5, `out_of_scope->no_basis` 7, `unanswerable->answered` 11, `unanswerable->no_basis` 2.

Run này không có thông tin route (JSONL của graph baseline), nên không chấm route và tỷ lệ tách câu con.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
