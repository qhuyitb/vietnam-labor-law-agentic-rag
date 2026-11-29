# Citation evaluation: `agent-dev-20261122-v11-b4flag-w4.jsonl`

Split: `dev` · độ phủ 49/49 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 12 | 12 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.824 | 1.000 | — | — | — | 1.000 | 49.970 | 82.630 |
| Nhóm 2: nhiều bước | 16 | 16 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.880 | 0.471 | — | — | — | 1.000 | 74.460 | 213.930 |
| Nhóm 3: hiệu lực | 6 | 6 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.600 | 0.875 | — | — | — | 1.000 | 56.550 | 282.890 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 7 | 7 | 0 | 0.143 | 0.000 | 0.286 | 0.571 | — | — | — | 0.800 | 1.000 | 1.000 | 53.340 | 82.890 |
| Nhóm 5: tính toán | 8 | 8 | 2 | 1.000 | 0.000 | 0.000 | 0.000 | 1.000 | 0.636 | 0.667 | — | — | 1.000 | 188.730 | 514.310 |
| Tổng | 49 | 49 | 2 | 0.872 | 0.000 | 0.043 | 0.085 | 0.812 | 0.646 | 0.667 | 0.800 | 1.000 | 1.000 | 67.550 | 386.430 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 12 | 1.000 | 1.000 | 0.000 | 0 | — | — |
| Nhóm 2: nhiều bước | 16 | 1.000 | 0.938 | 0.000 | 0 | — | — |
| Nhóm 3: hiệu lực | 6 | 1.000 | 1.000 | 0.000 | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 5 | 0.200 | 0.800 |
| Nhóm 5: tính toán | 6 | 1.000 | 1.000 | 0.000 | 0 | — | — |
| Tổng | 40 | 1.000 | 0.975 | 0.000 | 5 | 0.200 | 0.800 |

Loại câu × outcome: `answerable->answered` 40, `out_of_scope->refused` 2, `unanswerable->answered` 1, `unanswerable->no_basis` 4.

### Route và cảnh báo

`route đúng` so `route_label` của run với `expected_route` của testset. `nhóm 2 tách ≥ 2 câu con` là tỷ lệ câu nhóm 2 có `sub_questions` từ hai câu trở lên. `answered có cảnh báo chưa đầy đủ` là số answered mang cảnh báo của self_critique chia số answered (deviation #48).

| Nhóm | route đúng | nhóm 2 tách ≥ 2 câu con | answered có cảnh báo chưa đầy đủ |
|---|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 1.000 | — | 0.000 |
| Nhóm 2: nhiều bước | 1.000 | 0.250 | 0.000 |
| Nhóm 3: hiệu lực | 1.000 | — | 0.167 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 1.000 | — | 0.000 |
| Nhóm 5: tính toán | 1.000 | — | 0.333 |
| Tổng | 1.000 | 0.250 | 0.073 |

Ma trận nhầm lẫn (kỳ vọng->thực tế): `refuse->refuse` 2, `retrieve->retrieve` 45.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
