# Citation evaluation: `agent-test-20261107-r2-w4.jsonl`

Split: `test` · độ phủ 129/129 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 28 | 28 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.756 | 0.964 | — | — | — | 1.000 | 28.390 | 55.120 |
| Nhóm 2: nhiều bước | 29 | 29 | 0 | 0.966 | 0.035 | 0.000 | 0.000 | 0.735 | 0.484 | — | — | — | 1.000 | 45.150 | 160.400 |
| Nhóm 3: hiệu lực | 29 | 29 | 0 | 0.966 | 0.000 | 0.000 | 0.035 | 0.542 | 0.750 | — | — | — | 1.000 | 46.240 | 122.290 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 18 | 18 | 0 | 0.000 | 0.056 | 0.611 | 0.333 | — | — | — | 0.750 | 1.000 | — | 6.340 | 109.060 |
| Nhóm 5: tính toán | 25 | 25 | 0 | 0.920 | 0.080 | 0.000 | 0.000 | 0.737 | 0.531 | 0.400 | — | — | 1.000 | 51.290 | 109.900 |
| Tổng | 129 | 129 | 0 | 0.830 | 0.031 | 0.085 | 0.054 | 0.688 | 0.629 | 0.400 | 0.750 | 1.000 | 1.000 | 40.130 | 110.830 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 28 | 1.000 | 0.964 | 0.000 | 0 | — | — |
| Nhóm 2: nhiều bước | 29 | 0.966 | 0.857 | 0.035 | 0 | — | — |
| Nhóm 3: hiệu lực | 29 | 0.966 | 0.857 | 0.035 | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 8 | 0.000 | 0.875 |
| Nhóm 5: tính toán | 25 | 0.920 | 0.870 | 0.080 | 0 | — | — |
| Tổng | 111 | 0.964 | 0.888 | 0.036 | 8 | 0.000 | 0.875 |

Loại câu × outcome: `answerable->answered` 107, `answerable->clarify` 3, `answerable->no_basis` 1, `out_of_scope->refused` 10, `unanswerable->clarify` 1, `unanswerable->no_basis` 6, `unanswerable->refused` 1.

### Route và cảnh báo

`route đúng` so `route_label` của run với `expected_route` của testset. `nhóm 2 tách ≥ 2 câu con` là tỷ lệ câu nhóm 2 có `sub_questions` từ hai câu trở lên. `answered có cảnh báo chưa đầy đủ` là số answered mang cảnh báo của self_critique chia số answered (deviation #48).

| Nhóm | route đúng | nhóm 2 tách ≥ 2 câu con | answered có cảnh báo chưa đầy đủ |
|---|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 1.000 | — | 0.000 |
| Nhóm 2: nhiều bước | 1.000 | 0.414 | 0.143 |
| Nhóm 3: hiệu lực | 1.000 | — | 0.036 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0.944 | — | — |
| Nhóm 5: tính toán | 1.000 | — | 0.087 |
| Tổng | 0.992 | 0.414 | 0.065 |

Ma trận nhầm lẫn (kỳ vọng->thực tế): `refuse->refuse` 10, `retrieve->refuse` 1, `retrieve->retrieve` 118.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
