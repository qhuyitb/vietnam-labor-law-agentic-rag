# Citation evaluation: `agent-dev-20261101-r1.jsonl`

Split: `dev` · độ phủ 49/49 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 12 | 12 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.882 | 1.000 | — | — | — | 1.000 | 19.390 | 48.370 |
| Nhóm 2: nhiều bước | 16 | 16 | 0 | 0.938 | 0.062 | 0.000 | 0.000 | 0.870 | 0.441 | — | — | — | 1.000 | 24.290 | 48.200 |
| Nhóm 3: hiệu lực | 6 | 6 | 0 | 0.667 | 0.167 | 0.000 | 0.167 | 0.833 | 0.500 | — | — | — | 1.000 | 22.020 | 50.460 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 7 | 7 | 0 | 0.000 | 0.571 | 0.286 | 0.143 | — | — | — | 0.200 | 1.000 | — | 37.100 | 53.560 |
| Nhóm 5: tính toán | 8 | 8 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.917 | 0.533 | 0.625 | — | — | 1.000 | 18.830 | 50.690 |
| Tổng | 49 | 49 | 0 | 0.796 | 0.122 | 0.041 | 0.041 | 0.879 | 0.565 | 0.625 | 0.200 | 1.000 | 1.000 | 23.150 | 50.460 |

### Route và cảnh báo

`route đúng` so `route_label` của run với `expected_route` của testset. `nhóm 2 tách ≥ 2 câu con` là tỷ lệ câu nhóm 2 có `sub_questions` từ hai câu trở lên. `answered có cảnh báo chưa đầy đủ` là số answered mang cảnh báo của self_critique chia số answered (deviation #48).

| Nhóm | route đúng | nhóm 2 tách ≥ 2 câu con | answered có cảnh báo chưa đầy đủ |
|---|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 1.000 | — | 0.000 |
| Nhóm 2: nhiều bước | 1.000 | 0.188 | 0.000 |
| Nhóm 3: hiệu lực | 1.000 | — | 0.000 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 1.000 | — | — |
| Nhóm 5: tính toán | 1.000 | — | 0.000 |
| Tổng | 1.000 | 0.188 | 0.000 |

Ma trận nhầm lẫn (kỳ vọng->thực tế): `refuse->refuse` 2, `retrieve->retrieve` 47.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
