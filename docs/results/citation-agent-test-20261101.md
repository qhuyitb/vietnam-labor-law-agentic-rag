# Citation evaluation: `agent-test-20261101.jsonl`

Split: `test` · độ phủ 129/129 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 28 | 28 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.750 | 0.929 | — | — | — | 1.000 | 24.820 | 44.690 |
| Nhóm 2: nhiều bước | 29 | 29 | 0 | 0.897 | 0.103 | 0.000 | 0.000 | 0.761 | 0.468 | — | — | — | 1.000 | 43.250 | 139.880 |
| Nhóm 3: hiệu lực | 29 | 29 | 0 | 0.828 | 0.103 | 0.000 | 0.069 | 0.500 | 0.611 | — | — | — | 1.000 | 43.880 | 84.090 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 18 | 18 | 0 | 0.000 | 0.222 | 0.611 | 0.167 | — | — | — | 0.375 | 1.000 | — | 3.830 | 73.940 |
| Nhóm 5: tính toán | 25 | 25 | 0 | 0.800 | 0.200 | 0.000 | 0.000 | 0.852 | 0.449 | 0.400 | — | — | 1.000 | 59.470 | 107.710 |
| Tổng | 129 | 129 | 0 | 0.760 | 0.116 | 0.085 | 0.039 | 0.701 | 0.566 | 0.400 | 0.375 | 1.000 | 1.000 | 38.240 | 104.310 |

### Route và cảnh báo

`route đúng` so `route_label` của run với `expected_route` của testset. `nhóm 2 tách ≥ 2 câu con` là tỷ lệ câu nhóm 2 có `sub_questions` từ hai câu trở lên. `answered có cảnh báo chưa đầy đủ` là số answered mang cảnh báo của self_critique chia số answered (deviation #48).

| Nhóm | route đúng | nhóm 2 tách ≥ 2 câu con | answered có cảnh báo chưa đầy đủ |
|---|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 1.000 | — | 0.000 |
| Nhóm 2: nhiều bước | 1.000 | 0.483 | 0.038 |
| Nhóm 3: hiệu lực | 1.000 | — | 0.000 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0.944 | — | — |
| Nhóm 5: tính toán | 1.000 | — | 0.050 |
| Tổng | 0.992 | 0.483 | 0.020 |

Ma trận nhầm lẫn (kỳ vọng->thực tế): `refuse->refuse` 10, `retrieve->refuse` 1, `retrieve->retrieve` 118.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
