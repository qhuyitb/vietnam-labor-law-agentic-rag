# Citation evaluation: `agent-dev-20261107.jsonl`

Split: `dev` · độ phủ 49/49 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 12 | 12 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.750 | 1.000 | — | — | — | 1.000 | 21.940 | 29.540 |
| Nhóm 2: nhiều bước | 16 | 16 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.808 | 0.471 | — | — | — | 1.000 | 22.880 | 85.080 |
| Nhóm 3: hiệu lực | 6 | 6 | 0 | 0.833 | 0.000 | 0.000 | 0.167 | 0.556 | 0.500 | — | — | — | 1.000 | 28.950 | 45.560 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 7 | 7 | 0 | 0.143 | 0.000 | 0.286 | 0.571 | — | — | — | 0.800 | 1.000 | 1.000 | 33.040 | 45.790 |
| Nhóm 5: tính toán | 8 | 8 | 0 | 0.875 | 0.125 | 0.000 | 0.000 | 0.778 | 0.467 | 0.375 | — | — | 1.000 | 36.760 | 70.100 |
| Tổng | 49 | 49 | 0 | 0.837 | 0.020 | 0.041 | 0.102 | 0.750 | 0.565 | 0.375 | 0.800 | 1.000 | 1.000 | 26.450 | 56.390 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 12 | 1.000 | 1.000 | 0.000 | 0 | — | — |
| Nhóm 2: nhiều bước | 16 | 1.000 | 1.000 | 0.000 | 0 | — | — |
| Nhóm 3: hiệu lực | 6 | 0.833 | 0.800 | 0.167 | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 5 | 0.200 | 0.800 |
| Nhóm 5: tính toán | 8 | 0.875 | 1.000 | 0.125 | 0 | — | — |
| Tổng | 42 | 0.952 | 0.975 | 0.048 | 5 | 0.200 | 0.800 |

Loại câu × outcome: `answerable->answered` 40, `answerable->clarify` 1, `answerable->no_basis` 1, `out_of_scope->refused` 2, `unanswerable->answered` 1, `unanswerable->no_basis` 4.

### Route và cảnh báo

`route đúng` so `route_label` của run với `expected_route` của testset. `nhóm 2 tách ≥ 2 câu con` là tỷ lệ câu nhóm 2 có `sub_questions` từ hai câu trở lên. `answered có cảnh báo chưa đầy đủ` là số answered mang cảnh báo của self_critique chia số answered (deviation #48).

| Nhóm | route đúng | nhóm 2 tách ≥ 2 câu con | answered có cảnh báo chưa đầy đủ |
|---|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 1.000 | — | 0.000 |
| Nhóm 2: nhiều bước | 1.000 | 0.250 | 0.062 |
| Nhóm 3: hiệu lực | 1.000 | — | 0.000 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 1.000 | — | 0.000 |
| Nhóm 5: tính toán | 1.000 | — | 0.143 |
| Tổng | 1.000 | 0.250 | 0.049 |

Ma trận nhầm lẫn (kỳ vọng->thực tế): `refuse->refuse` 2, `retrieve->retrieve` 47.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
