# Citation evaluation: `agent-test-g5-20261107-haiku55-w4.jsonl`

Split: `test` · độ phủ 25/129 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 28 | 0 | 0 | — | — | — | — | — | — | — | — | — | — | — | — |
| Nhóm 2: nhiều bước | 29 | 0 | 0 | — | — | — | — | — | — | — | — | — | — | — | — |
| Nhóm 3: hiệu lực | 29 | 0 | 0 | — | — | — | — | — | — | — | — | — | — | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 18 | 0 | 0 | — | — | — | — | — | — | — | — | — | — | — | — |
| Nhóm 5: tính toán | 25 | 25 | 0 | 0.960 | 0.000 | 0.000 | 0.040 | 0.860 | 0.755 | 0.920 | — | — | 1.000 | 23.160 | 48.050 |
| Tổng | 129 | 25 | 0 | 0.960 | 0.000 | 0.000 | 0.040 | 0.860 | 0.755 | 0.920 | — | — | 1.000 | 23.160 | 48.050 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 0 | — | — | — | 0 | — | — |
| Nhóm 2: nhiều bước | 0 | — | — | — | 0 | — | — |
| Nhóm 3: hiệu lực | 0 | — | — | — | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 0 | — | — |
| Nhóm 5: tính toán | 25 | 0.960 | 1.000 | 0.040 | 0 | — | — |
| Tổng | 25 | 0.960 | 1.000 | 0.040 | 0 | — | — |

Loại câu × outcome: `answerable->answered` 24, `answerable->no_basis` 1.

### Route và cảnh báo

`route đúng` so `route_label` của run với `expected_route` của testset. `nhóm 2 tách ≥ 2 câu con` là tỷ lệ câu nhóm 2 có `sub_questions` từ hai câu trở lên. `answered có cảnh báo chưa đầy đủ` là số answered mang cảnh báo của self_critique chia số answered (deviation #48).

| Nhóm | route đúng | nhóm 2 tách ≥ 2 câu con | answered có cảnh báo chưa đầy đủ |
|---|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | — | — | — |
| Nhóm 2: nhiều bước | — | — | — |
| Nhóm 3: hiệu lực | — | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | — | — | — |
| Nhóm 5: tính toán | 1.000 | — | 0.333 |
| Tổng | 1.000 | — | 0.333 |

Ma trận nhầm lẫn (kỳ vọng->thực tế): `retrieve->retrieve` 25.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: q1-03, q1-04, q1-05, q1-07, q1-08, q1-10, q1-11, q1-12, q1-13, q1-14, q1-15, q1-17, q1-18, q1-20, q1-21, q1-22, q1-23, q1-24, q1-26, q1-27, q1-29, q1-31, q1-32, q1-33, q1-37, q1-38, q1-39, q1-40, q2-03, q2-04, q2-06, q2-07, q2-08, q2-09, q2-11, q2-12, q2-15, q2-17, q2-19, q2-22, q2-24, q2-26, q2-27, q2-29, q2-30, q2-32, q2-33, q2-34, q2-35, q2-37, q2-39, q2-40, q2-42, q2-43, q2-44, q2-45, q2-46, q3-01, q3-02, q3-03, q3-04, q3-05, q3-07, q3-08, q3-09, q3-11, q3-13, q3-14, q3-15, q3-16, q3-17, q3-19, q3-20, q3-23, q3-24, q3-25, q3-26, q3-27, q3-28, q3-29, q3-30, q3-31, q3-32, q3-33, q3-34, q3-35, q4-01, q4-03, q4-04, q4-06, q4-07, q4-10, q4-11, q4-12, q4-13, q4-14, q4-15, q4-16, q4-18, q4-19, q4-20, q4-22, q4-23, q4-24.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
