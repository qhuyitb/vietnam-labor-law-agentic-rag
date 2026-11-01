# Citation evaluation: `agent-test-20261101-final-patched.jsonl`

Split: `test` · độ phủ 129/129 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 28 | 28 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.682 | 0.964 | — | — | — | 1.000 | 19.870 | 36.640 |
| Nhóm 2: nhiều bước | 29 | 29 | 0 | 0.897 | 0.069 | 0.000 | 0.035 | 0.756 | 0.468 | — | — | — | 1.000 | 26.800 | 79.460 |
| Nhóm 3: hiệu lực | 29 | 29 | 0 | 0.931 | 0.000 | 0.000 | 0.069 | 0.636 | 0.694 | — | — | — | 1.000 | 27.280 | 73.840 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 18 | 18 | 0 | 0.000 | 0.056 | 0.611 | 0.333 | — | — | — | 0.750 | 1.000 | — | 1.850 | 79.990 |
| Nhóm 5: tính toán | 25 | 25 | 0 | 0.840 | 0.120 | 0.000 | 0.040 | 0.833 | 0.449 | 0.280 | — | — | 1.000 | 42.810 | 71.870 |
| Tổng | 129 | 129 | 0 | 0.791 | 0.046 | 0.085 | 0.077 | 0.718 | 0.589 | 0.280 | 0.750 | 1.000 | 1.000 | 26.800 | 74.340 |

### Route và cảnh báo

`route đúng` so `route_label` của run với `expected_route` của testset. `nhóm 2 tách ≥ 2 câu con` là tỷ lệ câu nhóm 2 có `sub_questions` từ hai câu trở lên. `answered có cảnh báo chưa đầy đủ` là số answered mang cảnh báo của self_critique chia số answered (deviation #48).

| Nhóm | route đúng | nhóm 2 tách ≥ 2 câu con | answered có cảnh báo chưa đầy đủ |
|---|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 1.000 | — | 0.036 |
| Nhóm 2: nhiều bước | 1.000 | 0.552 | 0.077 |
| Nhóm 3: hiệu lực | 1.000 | — | 0.037 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0.944 | — | — |
| Nhóm 5: tính toán | 1.000 | — | 0.048 |
| Tổng | 0.992 | 0.552 | 0.049 |

Ma trận nhầm lẫn (kỳ vọng->thực tế): `refuse->refuse` 10, `retrieve->refuse` 1, `retrieve->retrieve` 118.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
