# Citation evaluation: `agent-cards-all-20261129-v12-w4.jsonl`

Split: `all` · độ phủ 178/178 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 40 | 40 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.754 | 0.975 | — | — | — | 1.000 | 55.360 | 113.810 |
| Nhóm 2: nhiều bước | 45 | 45 | 0 | 0.956 | 0.000 | 0.000 | 0.044 | 0.873 | 0.552 | — | — | — | 1.000 | 88.070 | 314.240 |
| Nhóm 3: hiệu lực | 35 | 35 | 0 | 0.971 | 0.000 | 0.000 | 0.029 | 0.645 | 0.841 | — | — | — | 1.000 | 80.810 | 189.930 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 25 | 25 | 0 | 0.120 | 0.000 | 0.520 | 0.360 | — | — | — | 0.692 | 1.000 | 1.000 | 8.840 | 146.210 |
| Nhóm 5: tính toán | 33 | 33 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.861 | 0.578 | 0.849 | — | — | 1.000 | 264.810 | 675.930 |
| Tổng | 178 | 178 | 0 | 0.860 | 0.000 | 0.073 | 0.067 | 0.781 | 0.680 | 0.849 | 0.692 | 1.000 | 1.000 | 88.160 | 351.700 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 40 | 1.000 | 0.975 | 0.000 | 0 | — | — |
| Nhóm 2: nhiều bước | 45 | 0.956 | 0.930 | 0.044 | 0 | — | — |
| Nhóm 3: hiệu lực | 35 | 0.971 | 0.971 | 0.029 | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 13 | 0.231 | 0.692 |
| Nhóm 5: tính toán | 33 | 1.000 | 1.000 | 0.000 | 0 | — | — |
| Tổng | 153 | 0.980 | 0.967 | 0.020 | 13 | 0.231 | 0.692 |

Loại câu × outcome: `answerable->answered` 150, `answerable->no_basis` 3, `out_of_scope->refused` 12, `unanswerable->answered` 3, `unanswerable->no_basis` 9, `unanswerable->refused` 1.

### Route và cảnh báo

`route đúng` so `route_label` của run với `expected_route` của testset. `nhóm 2 tách ≥ 2 câu con` là tỷ lệ câu nhóm 2 có `sub_questions` từ hai câu trở lên. `answered có cảnh báo chưa đầy đủ` là số answered mang cảnh báo của self_critique chia số answered (deviation #48).

| Nhóm | route đúng | nhóm 2 tách ≥ 2 câu con | answered có cảnh báo chưa đầy đủ |
|---|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 1.000 | — | 0.000 |
| Nhóm 2: nhiều bước | 1.000 | 0.356 | 0.093 |
| Nhóm 3: hiệu lực | 1.000 | — | 0.059 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0.960 | — | 0.000 |
| Nhóm 5: tính toán | 1.000 | — | 0.061 |
| Tổng | 0.994 | 0.356 | 0.052 |

Ma trận nhầm lẫn (kỳ vọng->thực tế): `refuse->refuse` 12, `retrieve->refuse` 1, `retrieve->retrieve` 165.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
