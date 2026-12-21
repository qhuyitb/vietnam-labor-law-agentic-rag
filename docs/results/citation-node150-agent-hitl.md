# Citation evaluation: `node150-agent-hitl.jsonl`

Split: `all` · độ phủ 14/14 câu.

Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.

| Nhóm | Kỳ vọng | n chạy | lỗi | answered | clarify | refused | no_basis | cit P | cit R | số đúng | no_basis đúng | từ chối đúng | answered có cit trong context | p50 (s) | p95 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 7 | 7 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.636 | 0.750 | — | — | — | 1.000 | 97.430 | 227.780 |
| Nhóm 2: nhiều bước | 2 | 2 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.400 | 0.500 | — | — | — | 1.000 | 58.400 | 95.330 |
| Nhóm 3: hiệu lực | 2 | 2 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.857 | 1.000 | — | — | — | 1.000 | 85.760 | 287.590 |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | 0 | 0 | — | — | — | — | — | — | — | — | — | — | — | — |
| Nhóm 5: tính toán | 3 | 3 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 1.000 | 0.500 | 0.333 | — | — | 1.000 | 102.260 | 142.950 |
| Tổng | 14 | 14 | 0 | 1.000 | 0.000 | 0.000 | 0.000 | 0.714 | 0.636 | 0.333 | — | — | 1.000 | 95.330 | 287.590 |

### Trả lời có chọn lọc

Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột `từ chối đúng` của bảng trên.

| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ | bịa | không trả lời an toàn |
|---|---:|---:|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 7 | 1.000 | 0.714 | 0.000 | 0 | — | — |
| Nhóm 2: nhiều bước | 2 | 1.000 | 0.500 | 0.000 | 0 | — | — |
| Nhóm 3: hiệu lực | 2 | 1.000 | 1.000 | 0.000 | 0 | — | — |
| Nhóm 4: ngoài phạm vi / không căn cứ | 0 | — | — | — | 0 | — | — |
| Nhóm 5: tính toán | 3 | 1.000 | 1.000 | 0.000 | 0 | — | — |
| Tổng | 14 | 1.000 | 0.786 | 0.000 | 0 | — | — |

Loại câu × outcome: `answerable->answered` 14.

### Hỏi lại (HITL)

Trên câu route kỳ vọng hỏi lại: `hỏi lại` là tỷ lệ câu hệ thống có hỏi lại; `đúng chi tiết` là tỷ lệ câu hỏi lại chứa ít nhất một từ khóa của `chi_tiet_thieu` (trên số câu có hỏi lại); `trả lời sau bổ sung` và `đúng sau bổ sung` là tỷ lệ câu cuối cùng trả lời, và trả lời có trích dẫn trúng nhãn, trên số câu.

| Nhóm | câu | hỏi lại | đúng chi tiết | trả lời sau bổ sung | đúng sau bổ sung |
|---|---:|---:|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 7 | 0.000 | — | 1.000 | 0.714 |
| Nhóm 2: nhiều bước | 2 | 0.000 | — | 1.000 | 0.500 |
| Nhóm 3: hiệu lực | 2 | 0.000 | — | 1.000 | 1.000 |
| Nhóm 5: tính toán | 3 | 0.333 | 1.000 | 1.000 | 1.000 |
| Tổng | 14 | 0.071 | 1.000 | 1.000 | 0.786 |

Bước hỏi lại: `grade` 1, `không hỏi lại` 13.

### Route và cảnh báo

`route đúng` so `route_label` của run với `expected_route` của testset. `nhóm 2 tách ≥ 2 câu con` là tỷ lệ câu nhóm 2 có `sub_questions` từ hai câu trở lên. `answered có cảnh báo chưa đầy đủ` là số answered mang cảnh báo của self_critique chia số answered (deviation #48).

| Nhóm | route đúng | nhóm 2 tách ≥ 2 câu con | answered có cảnh báo chưa đầy đủ |
|---|---:|---:|---:|
| Nhóm 1: tra cứu trực tiếp | 0.000 | — | 0.143 |
| Nhóm 2: nhiều bước | 0.000 | 0.000 | 0.000 |
| Nhóm 3: hiệu lực | 0.000 | — | 0.500 |
| Nhóm 4: ngoài phạm vi / không căn cứ | — | — | — |
| Nhóm 5: tính toán | 0.000 | — | 0.000 |
| Tổng | 0.000 | 0.000 | 0.143 |

Ma trận nhầm lẫn (kỳ vọng->thực tế): `clarify->retrieve` 14.

### Độ phủ và nhãn cần chú ý

- Thiếu câu trong run: không.
- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: không; điểm được chấm theo `questions.jsonl`.
- Số đúng nhưng câu trả lời nêu từ hai giá trị cùng đơn vị đáp án, cần xem tay: h5-02.
- Tử/mẫu từng metric được lưu trong JSON đi kèm.
