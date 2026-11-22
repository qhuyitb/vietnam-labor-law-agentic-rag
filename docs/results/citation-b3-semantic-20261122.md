# Citation evaluation: `b3-semantic-20261122.jsonl`

Split: `all` · độ phủ 150/150 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 25 | 25 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.788 | 0.920 | — | — | — | 1.000 | 17.240 | 37.690 |
| Nhóm 2: nhiều bước | 25 | 25 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.738 | 0.500 | — | — | — | 1.000 | 19.010 | 27.490 |
| Nhóm 3: hiệu lực | 35 | 35 | 0 | 0.943 | 0.000 | 0.000 | 0.057 | 0.304 | 0.318 | — | — | — | 1.000 | 18.450 | 60.300 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 25 | 25 | 0 | 0.480 | 0.000 | 0.000 | 0.520 | — | — | — | 0.462 | 0.000 | 1.000 | 21.300 | 54.440 |
| Nhóm 5: tính toán | 40 | 40 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.724 | 0.662 | 0.475 | — | — | 1.000 | 21.560 | 47.080 |
| Tổng | 150 | 150 | 0 | 0.900 | 0.000 | 0.000 | 0.100 | 0.644 | 0.573 | 0.475 | 0.462 | 0.000 | 1.000 | 19.010 | 47.080 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 25 | 1.000 | 0.920 | 0.000 | 0 | — | — |
| Nhóm 2: nhiều bước | 25 | 1.000 | 0.880 | 0.000 | 0 | — | — |
| Nhóm 3: hiệu lực | 35 | 0.943 | 0.394 | 0.057 | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 13 | 0.538 | 0.462 |
| Nhóm 5: tính toán | 40 | 1.000 | 0.900 | 0.000 | 0 | — | — |
| Tổng | 125 | 0.984 | 0.764 | 0.016 | 13 | 0.538 | 0.462 |

Loại câu × outcome: `answerable->answered` 123, `answerable->no_basis` 2, `out_of_scope->answered` 5, `out_of_scope->no_basis` 7, `unanswerable->answered` 7, `unanswerable->no_basis` 6.

Run này không có thông tin route (JSONL của graph baseline), nên không chấm route và tỷ lệ tách câu con.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
