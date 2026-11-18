# Citation evaluation: `agent-test-20261107-qwen32b-w4.jsonl`

Split: `test` · độ phủ 129/129 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 28 | 28 | 0 | 0.964 | 0.000 | 0.000 | 0.036 | 0.596 | 0.929 | — | — | — | 1.000 | 64.140 | 123.290 |
| Nhóm 2: nhiều bước | 29 | 29 | 0 | 0.897 | 0.000 | 0.000 | 0.103 | 0.712 | 0.597 | — | — | — | 1.000 | 93.030 | 223.490 |
| Nhóm 3: hiệu lực | 29 | 29 | 0 | 0.931 | 0.000 | 0.000 | 0.069 | 0.617 | 0.750 | — | — | — | 1.000 | 87.750 | 222.220 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 18 | 18 | 0 | 0.000 | 0.000 | 0.722 | 0.278 | — | — | — | 0.625 | 1.000 | — | 8.940 | 193.280 |
| Nhóm 5: tính toán | 25 | 25 | 0 | 0.960 | 0.000 | 0.000 | 0.040 | 0.617 | 0.551 | 0.640 | — | — | 1.000 | 131.420 | 240.100 |
| Tổng | 129 | 129 | 0 | 0.806 | 0.000 | 0.101 | 0.093 | 0.642 | 0.669 | 0.640 | 0.625 | 1.000 | 1.000 | 86.600 | 222.220 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 28 | 0.964 | 0.926 | 0.036 | 0 | — | — |
| Nhóm 2: nhiều bước | 29 | 0.897 | 0.962 | 0.103 | 0 | — | — |
| Nhóm 3: hiệu lực | 29 | 0.931 | 0.926 | 0.069 | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 8 | 0.000 | 0.625 |
| Nhóm 5: tính toán | 25 | 0.960 | 0.875 | 0.040 | 0 | — | — |
| Tổng | 111 | 0.937 | 0.923 | 0.063 | 8 | 0.000 | 0.625 |

Loại câu × outcome: `answerable->answered` 104, `answerable->no_basis` 7, `out_of_scope->refused` 10, `unanswerable->no_basis` 5, `unanswerable->refused` 3.

### Route và cảnh báo

`route đúng` so `route_label` của run với `expected_route` của testset. `nhóm 2 tách ≥ 2 câu con` là tỷ lệ câu nhóm 2 có `sub_questions` từ hai câu trở lên. `answered có cảnh báo chưa đầy đủ` là số answered mang cảnh báo của self_critique chia số answered (deviation #48).

| Nhóm | route đúng | nhóm 2 tách ≥ 2 câu con | answered có cảnh báo chưa đầy đủ |
|---|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 1.000 | — | 0.000 |
| Nhóm 2: nhiều bước | 1.000 | 0.552 | 0.038 |
| Nhóm 3: hiệu lực | 1.000 | — | 0.000 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0.833 | — | — |
| Nhóm 5: tính toán | 1.000 | — | 0.125 |
| Tổng | 0.977 | 0.552 | 0.038 |

Ma trận nhầm lẫn (kỳ vọng->thực tế): `refuse->refuse` 10, `retrieve->refuse` 3, `retrieve->retrieve` 116.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
