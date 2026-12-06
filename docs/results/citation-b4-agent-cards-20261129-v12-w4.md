# Citation evaluation: `b4-agent-cards-20261129-v12-w4.jsonl`

Split: `all` · độ phủ 47/47 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 10 | 10 | 0 | 0.900 | 0.000 | 0.000 | 0.100 | 0.900 | 0.900 | — | — | — | 1.000 | 109.410 | 245.370 |
| Nhóm 2: nhiều bước | 5 | 5 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 1.000 | 0.917 | — | — | — | 1.000 | 572.450 | 762.750 |
| Nhóm 3: hiệu lực | 5 | 5 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.500 | 0.600 | — | — | — | 1.000 | 269.340 | 424.800 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 25 | 25 | 0 | 0.000 | 0.080 | 0.720 | 0.200 | — | — | — | 0.417 | 1.000 | — | 19.360 | 302.070 |
| Nhóm 5: tính toán | 2 | 2 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.500 | 0.500 | 1.000 | — | — | 1.000 | 547.140 | 566.610 |
| Tổng | 47 | 47 | 0 | 0.447 | 0.043 | 0.383 | 0.128 | 0.828 | 0.828 | 1.000 | 0.417 | 1.000 | 1.000 | 137.580 | 572.450 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 10 | 0.900 | 1.000 | 0.100 | 0 | — | — |
| Nhóm 2: nhiều bước | 5 | 1.000 | 1.000 | 0.000 | 0 | — | — |
| Nhóm 3: hiệu lực | 5 | 1.000 | 0.600 | 0.000 | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 12 | 0.000 | 0.583 |
| Nhóm 5: tính toán | 2 | 1.000 | 0.500 | 0.000 | 0 | — | — |
| Tổng | 22 | 0.955 | 0.857 | 0.045 | 12 | 0.000 | 0.583 |

Loại câu × outcome: `answerable->answered` 21, `answerable->no_basis` 1, `out_of_scope->refused` 13, `unanswerable->clarify` 2, `unanswerable->no_basis` 5, `unanswerable->refused` 5.

### Route và cảnh báo

`route đúng` so `route_label` của run với `expected_route` của testset. `nhóm 2 tách ≥ 2 câu con` là tỷ lệ câu nhóm 2 có `sub_questions` từ hai câu trở lên. `answered có cảnh báo chưa đầy đủ` là số answered mang cảnh báo của self_critique chia số answered (deviation #48).

| Nhóm | route đúng | nhóm 2 tách ≥ 2 câu con | answered có cảnh báo chưa đầy đủ |
|---|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 1.000 | — | 0.000 |
| Nhóm 2: nhiều bước | 1.000 | 0.800 | 0.000 |
| Nhóm 3: hiệu lực | 1.000 | — | 0.000 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0.800 | — | — |
| Nhóm 5: tính toán | 1.000 | — | 0.000 |
| Tổng | 0.894 | 0.800 | 0.000 |

Ma trận nhầm lẫn (kỳ vọng->thực tế): `refuse->refuse` 13, `retrieve->refuse` 5, `retrieve->retrieve` 29.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
