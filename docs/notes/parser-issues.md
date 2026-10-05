# Lỗi parser và dữ liệu nguồn phát hiện trên dữ liệu thật

Soát ngày 2026-09-24 trên `data/raw` crawl ngày 2026-09-23 (598 văn bản), chạy lại
`make process` và `make knowledge` bằng code ở commit `8982478` (127 văn bản trong phạm vi,
6.399 chunk). Cách soát: đếm tiêu đề "Điều N." thấy trong HTML nguồn (mọi thẻ khối, kể cả
`h1`–`h6`) so với số Điều có trong chunk; đo tỉ lệ ký tự chunk trên ký tự văn bản.

## Phần raw: không có lỗi

| Kiểm tra | Kết quả |
|---|---|
| id khớp giữa discovered / docs / history / manifest | 598 = 598 = 598 = 598 |
| diagram | 597, thiếu `70819` |
| `content_hash` tính lại khớp manifest | 598/598 |
| văn bản nguồn rỗng nội dung (HTML 83 ký tự) | 16, trong phạm vi có 2: `140564` 38/2019/QĐ-TTg, `97369` 59/2015/TT-BLĐTBXH |
| `snapshot_date` trong manifest | cả 598 ghi `2026-01-01` (mặc định trong `config.py`), ngày tải thật là 2026-09-23 |

## Lỗi của parser (đã sửa 2026-09-24, test ở `tests/processing/test_parser_source_defects.py`)

| # | Văn bản | Hiện tượng | Nguyên nhân |
|---|---|---|---|
| P1 | `103067` 33/2016/NĐ-CP (và mọi văn bản cũ để tiêu đề trong thẻ `h*`) | mất Điều 1, 2, 3, 8, 22, 23 cùng tiêu đề Chương/Mục | `parse_document` chỉ lấy khối `p/div/li`, bỏ `h1`–`h6` dù `cleaner.BLOCK_TAGS` có |
| P2 | `81cb78c0-…` 85/2026/NĐ-CP | mất toàn bộ Điều 27 và 32 | nguồn gắn tiêu đề Điều vào `class="prov-content"` với chữ hỏng ("ề 27. …"); Điều đứng ngay sau tiêu đề Mục nên `article is None`, các `prov-clause` sau đó bị bỏ im lặng, còn tiêu đề hỏng bị nối vào tên Mục |
| P3 | `175027` 41/2024/QH15 (Luật BHXH) | Điều 6 dính vào Điều 5 | nguồn gắn "Điều 6. Chính sách của Nhà nước…" vào `prov-clause` |
| P4 | `175027` 41/2024/QH15 | Điều 38 không có số | nguồn gõ nhầm "Điêu 38." |
| P5 | `85953` 88/2015/NĐ-CP | Điều 24b, 24c trích trong ngoặc kép bị coi là Điều của 88/2015; khoản 19–23 của Điều 1 dính vào "Điều 24c" | đường dự phòng regex không biết ngữ cảnh trích dẫn (cùng loại với Luật 35/2018 trong TODO) |
| P6 | `162453` 21/2021/TT-BLĐTBXH | chunk `162453:16:3` dài 46.354 ký tự: Phụ lục I (biểu mẫu) dính vào khoản 3 Điều 16 | không nhận ra "Phụ lục I. Các biểu mẫu…" |
| P7 | `19868` 10/2003/TT-BLĐTBXH, `9761` 09/TT-LB; trên kho 2026-09-24 là 356/1.392 văn bản (4,3 triệu ký tự) | 0 chunk dù có nội dung | văn bản cũ, chủ yếu thông tư và thông tư liên tịch, không có "Điều": 299 chia mục La Mã "I., II.", 44 chỉ đánh số "1., 2.", 13 văn xuôi |

## Lỗi chất lượng của nguồn (không sửa ở parser)

- `138058` 74/2019/NĐ-CP là văn bản OCR, nhiều lỗi chữ ("thảng", "sổ điều", "Ịcớng thông tin").
- `85953` 88/2015/NĐ-CP có khoảng trắng chen trong từ ("b i ện pháp", "Đ i ều").
- 229 chunk có `\n` trong `doc_title`/`context_string` vì tiêu đề nguồn có xuống dòng.

## Không phải lỗi

- 2.621 chunk Khoản có `parent_id` không trùng chunk nào: Điều bị tách xuống Khoản thì không
  sinh chunk Điều, `parent_id` trỏ tới Điều trong bảng `articles`.
- Luật 35/2018/QH14 thiếu Điều 35–42: là Điều được trích nguyên văn, đã có trong TODO.
- Đổi mốc `--today` từ 2026-01-01 sang 2026-09-23 không làm thay đổi `article_status.jsonl`
  và `validity_conflicts.txt`.

## Kết quả sau khi sửa (2026-09-24, kho 1.325 văn bản)

| Lỗi | Cách sửa | Kết quả trên dữ liệu thật |
|---|---|---|
| P1 | đọc cả khối `h1`–`h6` | NĐ 33/2016 đủ Điều 1, 2, 3, 8, 22, 23 |
| P2 | nhận "ề 27." gắn class `prov-content` khi số liền sau; khoản mồ côi giữ trong Điều không số kèm cảnh báo | NĐ 85/2026 có Điều 27; Điều 32 (nguồn không có tiêu đề) giữ đủ khoản, báo "1 Điều không có số" |
| P3, P4 | nhận "Điều N." / "Điêu N." ở class `prov-clause`/`prov-content` khi số liền sau | Luật BHXH 41/2024 hết cảnh báo |
| P5 | đường regex: sau câu dẫn sửa đổi "...như sau:" thì "Điều N." là nội dung trích tới dấu đóng ngoặc kép, trừ Điều mang số liền sau | NĐ 88/2015 còn Điều 1, 2, 3 |
| P6 | nhận "Phụ lục I. Tên viết thường"; nhận chú thích "(Ban hành kèm theo ...)" ở cuối dòng tên | TT 21/2021 chunk dài nhất còn 5 nghìn ký tự; QĐ 488/QĐ-BHXH Điều 3 còn 263 ký tự, quy định kèm theo thành phụ lục (cảnh báo 34 Điều chưa tách) |
| P7 | văn bản không có Điều chia theo mục La Mã, rồi theo mục "1.", "1-", "1/", rồi cả văn bản | văn bản 0 chunk từ 376 xuống 20 (đều rỗng hoặc gần rỗng ở nguồn); 3.458 chunk `section`, 455 chunk `body` |
| (mới) | cắt an toàn chunk > 9000 ký tự | chunk dài nhất 16 nghìn ký tự (một đoạn đơn), trước là 126 nghìn |

## Sửa đợt 2026-10-05 (kho snapshot 01/10/2026, trước khi đánh chỉ mục lại)

| # | Lỗi | Sửa | Kết quả trên kho |
|---|---|---|---|
| P8 | khoản được trích trong văn bản sửa đổi (`“2. Khi người sử dụng lao động…`, NĐ 148/2018; `1. Căn cứ…` của 33-LĐ/TT) bị nhận là tiêu đề Điều hỏng như "ề 27." | `BROKEN_ARTICLE_RE` chỉ nhận 1–3 chữ cái bị cắt, không nhận dấu ngoặc kép hay chuỗi rỗng | văn bản có cảnh báo 143 → 101; Điều 18.154 → 18.021; "ề 27." của NĐ 85/2026 vẫn là Điều 27 |
| P9 | đường regex nhận số tiền đầu dòng là Khoản ("375.000 đồng" thành Khoản 375, "305. 621 đồng x 192%" thành Khoản 305), đề mục con "2.1." thành Khoản 2 lặp, ngày "15/4/2003" mở phần thân | `_plausible_clause`: không nhận khi chữ số dính sau dấu; nội dung mở đầu bằng chữ số thì số phải bằng Khoản trước + 1; số không vượt số lớn nhất đã gặp quá 3 | chunk Khoản mở đầu bằng số tiền 345 → 1, số Khoản > 60 từ 297 → 98 (còn lại là danh mục dài thật), chunk Khoản mở đầu "N.N" 1.398 → 15; 4 đoạn mở đầu bằng chữ bị từ chối (đều nối vào Khoản trước) |
| P10 | chunker bỏ chữ đứng trước Khoản đầu tiên khi tách Điều xuống Khoản | chunk riêng `<article_id>:dau`, không có số Khoản | 318 chunk đoạn dẫn ở 230 văn bản, 113 nghìn ký tự được đưa vào chỉ mục |

Tổng: 33.844 → 32.731 chunk. So từng văn bản với bản trước: không mất dòng nội dung nào, trừ phần
tên và lời dẫn của 2 thông tư cũ (17852, 18318) mà trước đây lọt vào chunk chỉ vì một ngày tháng bị
nhận nhầm là Khoản; 59/59 căn cứ "số hiệu + Điều" trong `data/testset/questions_draft1.csv` vẫn có
chunk. Cùng đợt: embedding truyền `max_length` (FlagEmbedding mặc định cắt ở 512 token, 18,5% chunk
mất phần cuối khi embedding).

Còn lại: 117 văn bản "số Điều nhảy cóc" (phần lớn là văn bản sửa đổi và trích dẫn ở đường class,
cùng loại Luật 35/2018 trong TODO), văn bản kèm theo có Điều chưa tách (TODO GĐ 2).
