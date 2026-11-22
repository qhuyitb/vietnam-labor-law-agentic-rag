# Citation evaluation: `agent-test-20261117-calc-table-w4.jsonl`

Split: `test` · độ phủ 129/129 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 28 | 28 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.762 | 0.964 | — | — | — | 1.000 | 30.520 | 56.950 |
| Nhóm 2: nhiều bước | 29 | 29 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.766 | 0.532 | — | — | — | 1.000 | 59.900 | 252.890 |
| Nhóm 3: hiệu lực | 29 | 29 | 0 | 0.966 | 0.000 | 0.000 | 0.035 | 0.575 | 0.750 | — | — | — | 1.000 | 45.210 | 76.660 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 18 | 18 | 0 | 0.056 | 0.000 | 0.611 | 0.333 | — | — | — | 0.750 | 1.000 | 1.000 | 7.690 | 128.490 |
| Nhóm 5: tính toán | 25 | 25 | 0 | 0.880 | 0.080 | 0.000 | 0.040 | 0.794 | 0.551 | 0.640 | — | — | 1.000 | 72.440 | 351.880 |
| Tổng | 129 | 129 | 0 | 0.837 | 0.015 | 0.085 | 0.062 | 0.718 | 0.651 | 0.640 | 0.750 | 1.000 | 1.000 | 47.580 | 200.270 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 28 | 1.000 | 0.964 | 0.000 | 0 | — | — |
| Nhóm 2: nhiều bước | 29 | 1.000 | 0.828 | 0.000 | 0 | — | — |
| Nhóm 3: hiệu lực | 29 | 0.966 | 0.857 | 0.035 | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 8 | 0.125 | 0.750 |
| Nhóm 5: tính toán | 25 | 0.880 | 0.955 | 0.120 | 0 | — | — |
| Tổng | 111 | 0.964 | 0.897 | 0.036 | 8 | 0.125 | 0.750 |

Loại câu × outcome: `answerable->answered` 107, `answerable->clarify` 2, `answerable->no_basis` 2, `out_of_scope->refused` 10, `unanswerable->answered` 1, `unanswerable->no_basis` 6, `unanswerable->refused` 1.

### Route và cảnh báo

`route đúng` so `route_label` của run với `expected_route` của testset. `nhóm 2 tách ≥ 2 câu con` là tỷ lệ câu nhóm 2 có `sub_questions` từ hai câu trở lên. `answered có cảnh báo chưa đầy đủ` là số answered mang cảnh báo của self_critique chia số answered (deviation #48).

| Nhóm | route đúng | nhóm 2 tách ≥ 2 câu con | answered có cảnh báo chưa đầy đủ |
|---|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 1.000 | — | 0.000 |
| Nhóm 2: nhiều bước | 1.000 | 0.414 | 0.138 |
| Nhóm 3: hiệu lực | 1.000 | — | 0.036 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0.944 | — | 0.000 |
| Nhóm 5: tính toán | 1.000 | — | 0.091 |
| Tổng | 0.992 | 0.414 | 0.065 |

Ma trận nhầm lẫn (kỳ vọng->thực tế): `refuse->refuse` 10, `retrieve->refuse` 1, `retrieve->retrieve` 118.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
