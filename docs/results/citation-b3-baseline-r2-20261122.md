# Citation evaluation: `b3-baseline-r2-20261122.jsonl`

Split: `all` · độ phủ 150/150 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 25 | 25 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.771 | 0.920 | — | — | — | 1.000 | 21.140 | 42.070 |
| Nhóm 2: nhiều bước | 25 | 25 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.833 | 0.558 | — | — | — | 1.000 | 23.120 | 39.500 |
| Nhóm 3: hiệu lực | 35 | 35 | 0 | 0.943 | 0.000 | 0.000 | 0.057 | 0.333 | 0.318 | — | — | — | 1.000 | 20.430 | 50.110 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 25 | 25 | 0 | 0.760 | 0.000 | 0.000 | 0.240 | — | — | — | 0.077 | 0.000 | 1.000 | 31.550 | 69.670 |
| Nhóm 5: tính toán | 40 | 40 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.770 | 0.718 | 0.350 | — | — | 1.000 | 31.190 | 58.420 |
| Tổng | 150 | 150 | 0 | 0.947 | 0.000 | 0.000 | 0.053 | 0.694 | 0.609 | 0.350 | 0.077 | 0.000 | 1.000 | 24.100 | 58.420 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 25 | 1.000 | 0.920 | 0.000 | 0 | — | — |
| Nhóm 2: nhiều bước | 25 | 1.000 | 0.920 | 0.000 | 0 | — | — |
| Nhóm 3: hiệu lực | 35 | 0.943 | 0.424 | 0.057 | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 13 | 0.923 | 0.077 |
| Nhóm 5: tính toán | 40 | 1.000 | 0.925 | 0.000 | 0 | — | — |
| Tổng | 125 | 0.984 | 0.789 | 0.016 | 13 | 0.923 | 0.077 |

Loại câu × outcome: `answerable->answered` 123, `answerable->no_basis` 2, `out_of_scope->answered` 7, `out_of_scope->no_basis` 5, `unanswerable->answered` 12, `unanswerable->no_basis` 1.

Run này không có thông tin route (JSONL của graph baseline), nên không chấm route và tỷ lệ tách câu con.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
