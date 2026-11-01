# Citation evaluation: `dev-20261101-verify.jsonl`

Split: `dev` · độ phủ 47/49 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 12 | 12 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.812 | 1.000 | — | — | — | 1.000 | 6.580 | 8.980 |
| Nhóm 2: nhiều bước | 16 | 16 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.885 | 0.471 | — | — | — | 1.000 | 7.590 | 16.290 |
| Nhóm 3: hiệu lực | 6 | 6 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.333 | 0.250 | — | — | — | 1.000 | 8.230 | 15.960 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 7 | 5 | 0 | 0.800 | 0.000 | 0.000 | 0.200 | — | — | — | 0.200 | — | 1.000 | 9.280 | 12.180 |
| Nhóm 5: tính toán | 8 | 8 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.867 | 0.600 | 0.250 | — | — | 1.000 | 8.390 | 13.070 |
| Tổng | 49 | 47 | 0 | 0.979 | 0.000 | 0.000 | 0.021 | 0.788 | 0.565 | 0.250 | 0.200 | — | 1.000 | 8.290 | 13.070 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 12 | 1.000 | 1.000 | 0.000 | 0 | — | — |
| Nhóm 2: nhiều bước | 16 | 1.000 | 1.000 | 0.000 | 0 | — | — |
| Nhóm 3: hiệu lực | 6 | 1.000 | 0.333 | 0.000 | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 5 | 0.800 | 0.200 |
| Nhóm 5: tính toán | 8 | 1.000 | 1.000 | 0.000 | 0 | — | — |
| Tổng | 42 | 1.000 | 0.905 | 0.000 | 5 | 0.800 | 0.200 |

Loại câu × outcome: `answerable->answered` 42, `unanswerable->answered` 4, `unanswerable->no_basis` 1.

Run này không có thông tin route (JSONL của graph baseline), nên không chấm route và tỷ lệ tách câu con.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: q4-02, q4-09.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
