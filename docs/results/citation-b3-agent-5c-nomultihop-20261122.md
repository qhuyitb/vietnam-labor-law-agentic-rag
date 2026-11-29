# Citation evaluation: `b3-agent-5c-nomultihop-20261122.jsonl`

Split: `all` · độ phủ 150/150 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 25 | 25 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.821 | 0.960 | — | — | — | 1.000 | 36.050 | 58.730 |
| Nhóm 2: nhiều bước | 25 | 25 | 0 | 0.960 | 0.000 | 0.000 | 0.040 | 0.786 | 0.519 | — | — | — | 1.000 | 44.840 | 97.440 |
| Nhóm 3: hiệu lực | 35 | 35 | 0 | 0.914 | 0.000 | 0.000 | 0.086 | 0.528 | 0.614 | — | — | — | 1.000 | 38.640 | 132.390 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 25 | 25 | 0 | 0.040 | 0.080 | 0.560 | 0.320 | — | — | — | 0.615 | 1.000 | 1.000 | 4.340 | 92.100 |
| Nhóm 5: tính toán | 40 | 40 | 0 | 0.825 | 0.150 | 0.000 | 0.025 | 0.704 | 0.479 | 0.500 | — | — | 1.000 | 112.820 | 214.550 |
| Tổng | 150 | 150 | 0 | 0.767 | 0.053 | 0.093 | 0.087 | 0.697 | 0.583 | 0.500 | 0.615 | 1.000 | 1.000 | 48.030 | 155.800 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 25 | 1.000 | 0.960 | 0.000 | 0 | — | — |
| Nhóm 2: nhiều bước | 25 | 0.960 | 0.917 | 0.040 | 0 | — | — |
| Nhóm 3: hiệu lực | 35 | 0.914 | 0.781 | 0.086 | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 13 | 0.077 | 0.769 |
| Nhóm 5: tính toán | 40 | 0.825 | 0.849 | 0.175 | 0 | — | — |
| Tổng | 125 | 0.912 | 0.868 | 0.088 | 13 | 0.077 | 0.769 |

Loại câu × outcome: `answerable->answered` 114, `answerable->clarify` 6, `answerable->no_basis` 5, `out_of_scope->refused` 12, `unanswerable->answered` 1, `unanswerable->clarify` 2, `unanswerable->no_basis` 8, `unanswerable->refused` 2.

### Route và cảnh báo

`route đúng` so `route_label` của run với `expected_route` của testset. `nhóm 2 tách ≥ 2 câu con` là tỷ lệ câu nhóm 2 có `sub_questions` từ hai câu trở lên. `answered có cảnh báo chưa đầy đủ` là số answered mang cảnh báo của self_critique chia số answered (deviation #48).

| Nhóm | route đúng | nhóm 2 tách ≥ 2 câu con | answered có cảnh báo chưa đầy đủ |
|---|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 1.000 | — | 0.000 |
| Nhóm 2: nhiều bước | 1.000 | 0.000 | 0.042 |
| Nhóm 3: hiệu lực | 1.000 | — | 0.031 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0.920 | — | 0.000 |
| Nhóm 5: tính toán | 1.000 | — | 0.333 |
| Tổng | 0.987 | 0.000 | 0.113 |

Ma trận nhầm lẫn (kỳ vọng->thực tế): `refuse->refuse` 12, `retrieve->refuse` 2, `retrieve->retrieve` 136.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
