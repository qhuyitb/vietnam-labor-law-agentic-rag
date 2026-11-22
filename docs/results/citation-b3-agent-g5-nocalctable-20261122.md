# Citation evaluation: `b3-agent-g5-nocalctable-20261122.jsonl`

Split: `all` · độ phủ 40/150 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 25 | 0 | 0 | — | — | — | — | — | — | — | — | — | — | — | — |
| Nhóm 2: nhiều bước | 25 | 0 | 0 | — | — | — | — | — | — | — | — | — | — | — | — |
| Nhóm 3: hiệu lực | 35 | 0 | 0 | — | — | — | — | — | — | — | — | — | — | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 25 | 0 | 0 | — | — | — | — | — | — | — | — | — | — | — | — |
| Nhóm 5: tính toán | 40 | 40 | 0 | 0.675 | 0.200 | 0.000 | 0.125 | 0.698 | 0.408 | 0.300 | — | — | 1.000 | 142.800 | 280.590 |
| Tổng | 150 | 40 | 0 | 0.675 | 0.200 | 0.000 | 0.125 | 0.698 | 0.408 | 0.300 | — | — | 1.000 | 142.800 | 280.590 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 0 | — | — | — | 0 | — | — |
| Nhóm 2: nhiều bước | 0 | — | — | — | 0 | — | — |
| Nhóm 3: hiệu lực | 0 | — | — | — | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 0 | — | — |
| Nhóm 5: tính toán | 40 | 0.675 | 0.852 | 0.325 | 0 | — | — |
| Tổng | 40 | 0.675 | 0.852 | 0.325 | 0 | — | — |

Loại câu × outcome: `answerable->answered` 27, `answerable->clarify` 8, `answerable->no_basis` 5.

### Route và cảnh báo

`route đúng` so `route_label` của run với `expected_route` của testset. `nhóm 2 tách ≥ 2 câu con` là tỷ lệ câu nhóm 2 có `sub_questions` từ hai câu trở lên. `answered có cảnh báo chưa đầy đủ` là số answered mang cảnh báo của self_critique chia số answered (deviation #48).

| Nhóm | route đúng | nhóm 2 tách ≥ 2 câu con | answered có cảnh báo chưa đầy đủ |
|---|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | — | — | — |
| Nhóm 2: nhiều bước | — | — | — |
| Nhóm 3: hiệu lực | — | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | — | — | — |
| Nhóm 5: tính toán | 1.000 | — | 0.370 |
| Tổng | 1.000 | — | 0.370 |

Ma trận nhầm lẫn (kỳ vọng->thực tế): `retrieve->retrieve` 40.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: q1-41, q1-42, q1-43, q1-44, q1-45, q1-46, q1-47, q1-48, q1-49, q1-50, q1-51, q1-52, q1-53, q1-54, q1-55, q1-56, q1-57, q1-58, q1-59, q1-60, q1-61, q1-62, q1-63, q1-64, q1-65, q2-47, q2-48, q2-49, q2-50, q2-51, q2-52, q2-53, q2-54, q2-55, q2-56, q2-57, q2-58, q2-59, q2-60, q2-61, q2-62, q2-63, q2-64, q2-65, q2-66, q2-67, q2-68, q2-69, q2-70, q2-71, q3-36, q3-37, q3-38, q3-39, q3-40, q3-41, q3-42, q3-43, q3-44, q3-45, q3-46, q3-47, q3-48, q3-49, q3-50, q3-51, q3-52, q3-53, q3-54, q3-55, q3-56, q3-57, q3-58, q3-59, q3-60, q3-61, q3-62, q3-63, q3-64, q3-65, q3-66, q3-67, q3-68, q3-69, q3-70, q4-26, q4-27, q4-28, q4-29, q4-30, q4-31, q4-32, q4-33, q4-34, q4-35, q4-36, q4-37, q4-38, q4-39, q4-40, q4-41, q4-42, q4-43, q4-44, q4-45, q4-46, q4-47, q4-48, q4-49, q4-50.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
