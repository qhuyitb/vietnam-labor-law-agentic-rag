# Thống kê kho dữ liệu

Sinh bởi `make corpus-stats` từ `data/processed/chunks.jsonl`, `data/processed/scope.jsonl` và `data/raw/docs`. Snapshot: 2026-10-01. Không sửa tay: chạy lại lệnh sau mỗi lần `make process`.

## Phễu văn bản

| Bước | Số văn bản |
|---|---:|
| Đã tải về (`data/raw/docs`) | 2.313 |
| Có quyết định phạm vi (`scope.jsonl`) | 2.313 |
| Giữ lại theo phạm vi | 2.156 |
| **Có chunk trong kho** | **2.103** |
| Giữ lại nhưng không có chunk | 53 |

Văn bản giữ lại mà không có chunk là văn bản parser không tách được Điều, Khoản hay phụ lục nào (`chunks = 0` trong `parser_report.jsonl`).

Văn bản bị loại theo luật phạm vi:

| Luật | Số lượng | Tỷ lệ |
|---|---:|---:|
| basis_review | 100 | 63,7% |
| local | 39 | 24,8% |
| not_normative | 18 | 11,5% |

## Văn bản theo loại

| Loại | Số lượng | Tỷ lệ |
|---|---:|---:|
| Thông tư | 916 | 43,6% |
| Quyết định | 393 | 18,7% |
| Nghị định | 374 | 17,8% |
| Thông tư liên tịch | 302 | 14,4% |
| Chỉ thị | 49 | 2,3% |
| Nghị quyết | 31 | 1,5% |
| Luật | 24 | 1,1% |
| Lệnh | 6 | 0,3% |
| Bộ luật | 4 | 0,2% |
| Pháp lệnh | 3 | 0,1% |
| Nghị quyết liên tịch | 1 | 0,0% |

## Văn bản theo thập kỷ ban hành

| Thập kỷ | Số lượng | Tỷ lệ |
|---|---:|---:|
| (không rõ) | 1 | 0,0% |
| 1940–1949 | 3 | 0,1% |
| 1950–1959 | 22 | 1,0% |
| 1960–1969 | 36 | 1,7% |
| 1970–1979 | 34 | 1,6% |
| 1980–1989 | 102 | 4,9% |
| 1990–1999 | 376 | 17,9% |
| 2000–2009 | 595 | 28,3% |
| 2010–2019 | 630 | 30,0% |
| 2020–2029 | 304 | 14,5% |

## Điều và chunk

- Số Điều (khác nhau theo văn bản và số Điều, không tính phụ lục): **19.314**
- Số chunk: **32.731**

| Cấp chunk | Số lượng | Tỷ lệ |
|---|---:|---:|
| Điều | 18.021 | 55,1% |
| Khoản | 12.415 | 37,9% |
| phụ lục | 2.295 | 7,0% |

## Độ dài chunk

`text` là nguyên văn; `embedding_text` là chuỗi thật sự đem đi embedding (ngữ cảnh + nguyên văn). Token là ước lượng 3 ký tự một token.

| Đại lượng | Nhỏ nhất | Trung vị | p90 | p99 | Lớn nhất |
|---|---:|---:|---:|---:|---:|
| `text`, ký tự | 6 | 671 | 2.420 | 3.975 | 8.938 |
| `text`, token ước lượng | 2 | 223 | 806 | 1.325 | 2.979 |
| `embedding_text`, ký tự | 118 | 960 | 2.720 | 4.320 | 9.432 |
| `embedding_text`, token ước lượng | 39 | 320 | 906 | 1.440 | 3.144 |

## Tiêu đề do máy sinh

Chỉ cho Điều mà parser báo không có tiêu đề; dùng cho embedding, không dùng làm trích dẫn.

| Đối tượng | Có `generated_title` | Tổng | Tỷ lệ |
|---|---:|---:|---:|
| Chunk | 701 | 32.731 | 2,1% |
| Điều | 661 | 19.314 | 3,4% |

## Hiệu lực

Văn bản theo `eff_effect` cấp văn bản:

| Hiệu lực | Số lượng | Tỷ lệ |
|---|---:|---:|
| in_force | 1.124 | 53,4% |
| expired_total | 820 | 39,0% |
| expired_partial | 125 | 5,9% |
| suspended | 24 | 1,1% |
| obsolete | 6 | 0,3% |
| (không rõ) | 3 | 0,1% |
| not_yet_in_force | 1 | 0,0% |

Chunk theo `eff_effect`:

| Hiệu lực | Số lượng | Tỷ lệ |
|---|---:|---:|
| in_force | 14.512 | 44,3% |
| expired_total | 12.390 | 37,9% |
| expired_partial | 5.535 | 16,9% |
| suspended | 222 | 0,7% |
| not_yet_in_force | 29 | 0,1% |
| obsolete | 25 | 0,1% |
| (không rõ) | 18 | 0,1% |

Chunk theo hiệu lực cấp Điều (`article_eff_effect`; "theo văn bản" là không có hiệu lực riêng):

| Cấp Điều | Số lượng | Tỷ lệ |
|---|---:|---:|
| theo văn bản | 32.440 | 99,1% |
| expired_total | 244 | 0,7% |
| expired_partial | 47 | 0,1% |

- Chunk có cờ mâu thuẫn hiệu lực (`validity_conflict`): 7.124 (21,8%); nguồn có lỗi hiệu lực, xem `validity_conflicts.txt`.
- Chunk thuộc văn bản đã bị thay thế (`superseded_by_doc_id`): 1.124 (3,4%).
