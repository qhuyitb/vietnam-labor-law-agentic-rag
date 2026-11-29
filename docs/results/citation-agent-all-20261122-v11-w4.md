# Citation evaluation: `agent-all-20261122-v11-w4.jsonl`

Split: `all` · độ phủ 178/178 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 40 | 40 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.754 | 0.975 | — | — | — | 1.000 | 53.450 | 96.660 |
| Nhóm 2: nhiều bước | 45 | 45 | 0 | 0.933 | 0.022 | 0.000 | 0.044 | 0.875 | 0.542 | — | — | — | 1.000 | 51.750 | 122.770 |
| Nhóm 3: hiệu lực | 35 | 35 | 0 | 0.943 | 0.000 | 0.000 | 0.057 | 0.679 | 0.795 | — | — | — | 1.000 | 48.810 | 150.690 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 25 | 25 | 0 | 0.160 | 0.000 | 0.520 | 0.320 | — | — | — | 0.615 | 1.000 | 1.000 | 9.030 | 177.720 |
| Nhóm 5: tính toán | 33 | 33 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.667 | 0.562 | 0.576 | — | — | 1.000 | 102.280 | 236.210 |
| Tổng | 178 | 178 | 0 | 0.854 | 0.006 | 0.073 | 0.067 | 0.753 | 0.664 | 0.576 | 0.615 | 1.000 | 1.000 | 54.460 | 177.720 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 40 | 1.000 | 0.975 | 0.000 | 0 | — | — |
| Nhóm 2: nhiều bước | 45 | 0.933 | 0.929 | 0.067 | 0 | — | — |
| Nhóm 3: hiệu lực | 35 | 0.943 | 0.970 | 0.057 | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 13 | 0.308 | 0.615 |
| Nhóm 5: tính toán | 33 | 1.000 | 0.909 | 0.000 | 0 | — | — |
| Tổng | 153 | 0.967 | 0.946 | 0.033 | 13 | 0.308 | 0.615 |

Loại câu × outcome: `answerable->answered` 148, `answerable->clarify` 1, `answerable->no_basis` 4, `out_of_scope->refused` 12, `unanswerable->answered` 4, `unanswerable->no_basis` 8, `unanswerable->refused` 1.

### Route và cảnh báo

`route đúng` so `route_label` của run với `expected_route` của testset. `nhóm 2 tách ≥ 2 câu con` là tỷ lệ câu nhóm 2 có `sub_questions` từ hai câu trở lên. `answered có cảnh báo chưa đầy đủ` là số answered mang cảnh báo của self_critique chia số answered (deviation #48).

| Nhóm | route đúng | nhóm 2 tách ≥ 2 câu con | answered có cảnh báo chưa đầy đủ |
|---|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 1.000 | — | 0.000 |
| Nhóm 2: nhiều bước | 1.000 | 0.356 | 0.071 |
| Nhóm 3: hiệu lực | 1.000 | — | 0.030 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0.960 | — | 0.000 |
| Nhóm 5: tính toán | 1.000 | — | 0.303 |
| Tổng | 0.994 | 0.356 | 0.092 |

Ma trận nhầm lẫn (kỳ vọng->thực tế): `refuse->refuse` 12, `retrieve->refuse` 1, `retrieve->retrieve` 165.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
