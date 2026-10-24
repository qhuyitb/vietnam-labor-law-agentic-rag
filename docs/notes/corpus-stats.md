# Thống kê kho dữ liệu

Sinh bởi `make corpus-stats` từ `data/processed/chunks.jsonl`, `data/processed/scope.jsonl` và `data/raw/docs`. Snapshot: 2026-10-01. Không sửa tay: chạy lại lệnh sau mỗi lần `make process`.

Phiên bản dữ liệu: `chunks.jsonl` sha256 `8d8b6cac65ac`, index `index-2026-10-01-v8`.

## Phễu văn bản

| Bước | Số văn bản |
|---|---:|
| Đã tải về (`data/raw/docs`) | 2.313 |
| Có quyết định phạm vi (`scope.jsonl`) | 2.313 |
| Giữ lại theo phạm vi | 2.156 |
| **Có chunk trong kho** | **2.103** |
| Giữ lại nhưng không có chunk | 53 |

Văn bản giữ lại mà không có chunk, theo lý do (đo bằng số ký tự chữ của `documentContent`, ngưỡng 200):

| Lý do | Số lượng | Tỷ lệ |
|---|---:|---:|
| nguồn không có toàn văn | 53 | 100,0% |

"nguồn không có toàn văn": nguồn chỉ đăng khung HTML rỗng; toàn văn, nếu có, nằm trong file đính kèm nên pipeline không có chữ để tách (không phải lỗi parser).

| Số hiệu | Năm | Hiệu lực | Số ký tự chữ | File đính kèm | Lý do |
|---|---:|---|---:|---|---|
| 19-TT-IP | 1956 | expired_total | 0 | không | nguồn không có toàn văn |
| 017-TT/LB | 1962 | in_force | 0 | 017-TT_LB.doc | nguồn không có toàn văn |
| 13-TC/HCVX | 1975 | in_force | 0 | 13-TC_HCVX.doc | nguồn không có toàn văn |
| 13 - TC/ CNXD | 1976 | expired_total | 0 | 13 - TC_ CNXD.doc | nguồn không có toàn văn |
| 17-TT/LB | 1980 | expired_total | 0 | không | nguồn không có toàn văn |
| 38 / TTLB | 1989 | expired_total | 0 | không | nguồn không có toàn văn |
| 24/TT-LB | 1990 | in_force | 0 | 24_TT-LB.doc | nguồn không có toàn văn |
| 15-TT/LB | 1991 | in_force | 0 | 15-TT_LB.doc | nguồn không có toàn văn |
| 1360-TC/KBNN | 1992 | in_force | 0 | 1360-TC_KBNN.doc | nguồn không có toàn văn |
| 12-TTLB | 1993 | in_force | 0 | 12-TTLB.doc | nguồn không có toàn văn |
| 6/TTLB | 1993 | in_force | 0 | 6_TTLB.doc | nguồn không có toàn văn |
| 64 - TC/NSNN | 1993 | expired_total | 0 | không | nguồn không có toàn văn |
| 86/TT-LB | 1993 | expired_total | 0 | không | nguồn không có toàn văn |
| 81 TC/ HCVX | 1994 | in_force | 0 | 81 TC_ HCVX.doc | nguồn không có toàn văn |
| 03/TTLB | 1995 | expired_total | 0 | không | nguồn không có toàn văn |
| 1058a-TC/CÐKT | 1995 | expired_total | 0 | 1058a-TC_CÐKT.doc | nguồn không có toàn văn |
| 58-TC/HCSN | 1995 | in_force | 0 | 58-TC_HCSN.doc | nguồn không có toàn văn |
| 1124-TC/QÐ/CÐKT | 1996 | expired_total | 0 | 1124-TC_QÐ_CÐKT.doc | nguồn không có toàn văn |
| 04/TTLT | 1997 | in_force | 0 | 04_TTLT.doc | nguồn không có toàn văn |
| 28-TC/TCT | 1997 | expired_total | 0 | 28-TC_TCT.doc | nguồn không có toàn văn |
| 18/1998/TTLT-BLÐTBXH-BTC | 1998 | expired_total | 0 | không | nguồn không có toàn văn |
| 13/1999/TTLT/BLÐXH-BTC-BKHÐT | 1999 | expired_total | 0 | không | nguồn không có toàn văn |
| 55/1999/TT-BTC | 1999 | expired_total | 0 | không | nguồn không có toàn văn |
| 07/2002/TTLT/BLÐTBXH-BTC-BTCCBCP-TCÐC | 2002 | expired_total | 0 | không | nguồn không có toàn văn |
| 85/2002/QÐ-BTC | 2002 | expired_total | 0 | không | nguồn không có toàn văn |
| 107/2003/TTLT-BTC-BLĐTBXH | 2003 | expired_total | 0 | không | nguồn không có toàn văn |
| 79/2004/TTLT-BNV-BLĐTBXH-BTC | 2004 | expired_total | 0 | 79_2004_TTLT-BNV-BLĐTBXH-BTC.doc | nguồn không có toàn văn |
| 105/2005/TTLT/BNV-BTC | 2005 | expired_total | 0 | không | nguồn không có toàn văn |
| 107/2005/TT- BTC | 2005 | expired_total | 0 | không | nguồn không có toàn văn |
| 16/2005/TTLT/BTC-UBDSGĐ&TE-BLĐTB&XH | 2005 | expired_total | 0 | 16_2005_TTLT_BTC-UBDSGĐ-TE-BLĐTB-XH.doc | nguồn không có toàn văn |
| 24/2005/TTLT/BNV-BTC | 2005 | expired_total | 0 | không | nguồn không có toàn văn |
| 59/2006/TTLT-BTC-BLĐTBXH | 2006 | expired_total | 0 | không | nguồn không có toàn văn |
| 845/QĐ-BHXH | 2007 | in_force | 0 | không | nguồn không có toàn văn |
| 01/2008/TTLT-BCA-BLĐTBXH-BTC-BNV | 2008 | expired_total | 0 | 01_2008_TTLT-BCA-BLĐTBXH-BTC-BNV.doc | nguồn không có toàn văn |
| 82/2008/TT-BTC | 2008 | expired_total | 0 | VanBanGoc_27145_1.PDF | nguồn không có toàn văn |
| 86/2008/TTLT/BTC-BLĐTBXH | 2008 | in_force | 94 | VanBanGoc_86-2008-TTLT-BTC-BLĐTBXH_Phu luc.pdf | nguồn không có toàn văn |
| 168/2010/TT-BTC | 2010 | expired_total | 0 | VanBanGoc_168-2010-TT-BTC_168-2010-TT-BTC.pdf | nguồn không có toàn văn |
| 129/2013/TT-BQP | 2013 | expired_total | 0 | không | nguồn không có toàn văn |
| 59/2015/TT-BLĐTBXH | 2015 | expired_total | 0 | VanBanGoc_59.2015.TT.BLĐTBXH.pdf | nguồn không có toàn văn |
| 35/2016/TT-BCT | 2016 | expired_total | 0 | VanBanGoc_1_TT_2016_35.pdf | nguồn không có toàn văn |
| 45/2016/TT-BLĐTBXH | 2016 | expired_total | 0 | VanBanGoc_TT 45 BLDTBXH.pdf | nguồn không có toàn văn |
| 86/2017/TT-BTC | 2017 | expired_total | 0 | không | nguồn không có toàn văn |
| 16/2018/TT-BLĐTBXH | 2018 | expired_total | 0 | VanBanGoc_TT 16 BLÐTBXH.pdf | nguồn không có toàn văn |
| 88/2018/NĐ-CP | 2018 | expired_total | 0 | VanBanGoc_NÐ 88 CP.pdf | nguồn không có toàn văn |
| 35/2019/TT-BLĐTBXH | 2019 | expired_total | 0 | VanBanGoc_434018 (1).pdf | nguồn không có toàn văn |
| 38/2019/QĐ-TTg | 2019 | expired_total | 0 | VanBanGoc_38.signed.pdf | nguồn không có toàn văn |
| 20/2020/NĐ-CP | 2020 | expired_total | 0 | VanBanGoc_20.signed.pdf | nguồn không có toàn văn |
| 50/2020/TT-BTC | 2020 | expired_total | 0 | VanBanGoc_50-2020-TT-BTC.pdf | nguồn không có toàn văn |
| 54/2020/TT-BTC | 2020 | expired_total | 0 | VanBanGoc_54-2020-TT-BTC.pdf | nguồn không có toàn văn |
| 02/2023/TT-BLĐTBXH | 2023 | expired_total | 0 | VanBanGoc_02-bldtbxh.pdf | nguồn không có toàn văn |
| 50/2023/TT-BTC | 2023 | expired_total | 0 | VanBanGoc_TT 50_2023_TT_BTC.pdf | nguồn không có toàn văn |
| 62/2024/TT-BTC | 2024 | expired_total | 0 | không | nguồn không có toàn văn |
| 107/2025/TT-BTC | 2025 | in_force | 0 | VanBanGoc_107-btc.pdf | nguồn không có toàn văn |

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
| theo văn bản | 32.386 | 98,9% |
| expired_total | 300 | 0,9% |
| expired_partial | 45 | 0,1% |

- Chunk có cờ mâu thuẫn hiệu lực (`validity_conflict`): 7.124 (21,8%); nguồn có lỗi hiệu lực, xem `validity_conflicts.txt`.
- Chunk thuộc văn bản đã bị thay thế (`superseded_by_doc_id`): 1.963 (6,0%).
