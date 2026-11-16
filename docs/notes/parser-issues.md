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

## Đối chiếu 5 văn bản với Công báo (2026-10-28, issue #81 mục 1)

Năm văn bản, chọn để có cả luật, nghị định, thông tư, cả hai đường parse, và có trong nhãn của bộ kiểm thử:

| Văn bản | doc_id | Loại | Đường parse | Số Điều trong kho | Công báo |
|---|---|---|---|---:|---|
| 84/2015/QH13 (An toàn, vệ sinh lao động) | 70811 | Luật | `prov-*` | 93 | có |
| 58/2020/NĐ-CP | 142815 | Nghị định | `prov-*` | 17 | có |
| 88/2015/NĐ-CP | 85953 | Nghị định | **dự phòng (regex)** | 3 | có |
| 10/2020/TT-BLĐTBXH | 146696 | Thông tư | `prov-*` | 12 | **chưa tìm thấy PDF Công báo**; metadata VBPL để trống ngày đăng công báo |
| 18/2021/TT-BLĐTBXH | 153297 | Thông tư | `prov-*` | 10 | có |
| 19/2016/TT-BYT (**thay cho TT 10/2020 ở phần so chữ**) | 157059 | Thông tư | `prov-*` | 25 | có (Công báo số 1073 + 1074, ngày 05-10-2016) |

TT 10/2020 vẫn nằm trong năm văn bản kiểm cấu trúc với VBPL, nhưng không tìm được bản Công báo nên phần so chữ
với Công báo dùng TT 19/2016/TT-BYT (có trong nhãn của 5 câu hỏi). Đề bài ghi so chữ của chính năm văn bản, nên
đây là một chỗ khác với yêu cầu, cần @qhuyitb đồng ý.

**Cấu trúc (từ `chunks.jsonl`):** số Điều của cả 5 văn bản liên tục từ 1 tới N, N khớp `parser_report.jsonl`
(93, 17, 3, 12, 10), không có Điều trùng số. Điều dài được tách thành chunk theo Khoản nên không có chunk
cấp Điều (ví dụ Điều 6 và Điều 14 của Luật 84); đó là thiết kế, không phải thiếu Điều.

### Đối chiếu cấu trúc với VBPL (2026-10-28)

Đã so tên văn bản, chuỗi ngữ cảnh đầu, số/thứ tự Điều, tiêu đề Điều, Khoản và Chương/Mục trên nguồn VBPL
với năm bảng trong `.tmp/parser_check/`. Tổng cộng 131/135 dòng Điều khớp; 4 dòng để trống ô kiểm vì số
Khoản trong kho không phản ánh đúng cấu trúc nguồn. Các ô đã kiểm được đánh dấu `☑` trong từng bảng.

| Văn bản, vị trí | So với nguồn VBPL | Kết quả trong kho |
|---|---|---|
| TT 10/2020, Điều 3 | Có đoạn dẫn không đánh số, sau đó là Khoản 1–10 | Bảng đếm 11 và ghi `None,1,…,10`; đoạn dẫn không phải Khoản, nên số Khoản thực là 10. Nội dung vẫn có trong kho. |
| NĐ 88/2015, Điều 1 | Có dòng “3. Bổ sung Điều 4a vào sau Điều 4 như sau:” | Kho mất số 3; nội dung thêm Điều 4a bị nhập vào phần Khoản 2. |
| Luật 84/2015, Điều 33 | Có Khoản 1–4 | Chữ Khoản 1 có trong kho nhưng nằm ở đoạn không số (`None`); nhãn cấu trúc của kho thiếu số 1, tiếp đó là 2–4. |
| Luật 84/2015, Điều 38 | Có đoạn dẫn không đánh số, sau đó là Khoản 1–11 | Bảng đếm 12 và ghi `None,1,…,11`; đoạn dẫn không phải Khoản, nên số Khoản thực là 11. Nội dung vẫn có trong kho. |

Các tiêu đề Điều và Chương/Mục còn lại, cùng các Khoản được đánh số, khớp nguồn VBPL. TT 18 có 10 Điều;
NĐ 58 có 17 Điều; TT 10 có 12 Điều; NĐ 88 có 3 Điều; Luật 84 có 93 Điều. Các chuỗi ngữ cảnh đầu
khớp tiêu đề văn bản và Điều 1. NĐ 88 không có nhãn cấu trúc `prov-*`; kiểm Điều/Khoản dựa trên nội dung
toàn văn, đúng với việc văn bản này đi qua parser dự phòng.

**Công báo TT 10/2020:** đã tìm theo số hiệu trên cổng Công báo điện tử nhưng không tìm thấy trang văn bản
hay PDF tương ứng. Người dùng đã thêm `.tmp/parser_check/VanBanGoc_TT 10 2020 BLĐTBXH.pdf`; đây là PDF
văn bản gốc VBPL (19 trang, metadata tạo bằng Word 2016), không có đầu trang/số Công báo. Đã trích chữ
riêng thành `.tmp/parser_check/vbpl-tt-10-text.txt`; bản này có 12 Điều và 5 Chương, phù hợp cấu trúc
chính của bảng. Thuộc tính VBPL vẫn để trống ngày/số đăng Công báo. Không đổi tên bản gốc thành Công báo;
phần so chữ TT 10 với Công báo vẫn chờ tìm được bản Công báo.

**Cách đối chiếu chữ:** bản Công báo (PDF) tách thành chữ, bỏ khoảng trắng (PDF tách chữ chèn khoảng trắng giữa
từ, ví dụ "Th ủ tướng"), bỏ tiêu đề trang "CÔNG BÁO/Số...". Mỗi chunk của kho được tìm như chuỗi con của văn bản
Công báo: khớp nguyên văn, chỉ lệch hoa/thường hoặc dấu câu hoặc cách viết "hằng/hàng", hoặc lệch chữ.

| Văn bản | Chunk | Khớp nguyên văn | Chỉ lệch hoa/thường, dấu câu, "hằng/hàng" | Lệch chữ |
|---|---:|---:|---:|---:|
| Luật 84/2015/QH13 | 138 | 96 | 40 | 2 (Điều 87, Điều 88) |
| NĐ 58/2020/NĐ-CP | 21 | 14 | 5 | 2 |
| NĐ 88/2015/NĐ-CP | 28 | 24 | 2 | 2 |
| TT 18/2021/TT-BLĐTBXH | 14 | 11 | 0 | 3 (đều là phụ lục, xem dưới) |
| TT 19/2016/TT-BYT | 25 | 15 | 10 | 0 |

**TT 19/2016/TT-BYT: không có chỗ lệch chữ nào.** Mười chunk lệch nhẹ gồm 5 chỗ "hằng" và "hàng" (Điều 1, 9, 10, 11,
12), 3 chỗ hoa/thường ("trung ương" và "Trung ương" ở Điều 17, "Y tế" và "y tế" ở Điều 19, "cổng" và "Cổng" ở
Điều 21) và 2 chỗ dấu câu (Điều 3 thiếu dấu chấm sau "(nếu có)"; Điều 13 thừa dấu phẩy sau "rà soát").

### Bảy chỗ lệch chữ, đã đối chiếu trên bản Công báo

| # | Văn bản, vị trí | Kho (vbpl) | Công báo |
|---|---|---|---|
| 1 | Luật 84, Điều 87 khoản 3 | dừng ở "…quy chuẩn kỹ thuật quốc gia báo cáo" | "báo cáo Thủ tướng Chính phủ xem xét, quyết định." và đoạn "Việc thẩm định tiêu chuẩn quốc gia, quy chuẩn kỹ thuật quốc gia…" |
| 2 | Luật 84, Điều 87 khoản 4 | dừng ở "…các bộ, cơ quan ngang bộ trình" | "trình Thủ tướng Chính phủ quyết định phân công…" |
| 3 | Luật 84, Điều 88 khoản 1 | dừng ở "Hội đồng do" | "Hội đồng do Thủ tướng Chính phủ thành lập, bao gồm đại diện…" |
| 4 | NĐ 58, Điều 8 | "đế tổ chức thực hiện" | "để tổ chức thực hiện" |
| 5 | NĐ 58, Điều 10 khoản 5 điểm a | "tổ chức đánh an toàn" (thiếu "giá") | "tổ chức đánh giá an toàn" |
| 6 | NĐ 88, Điều 1 | dòng "Bổ sung Điều 4a vào sau Điều 4 như sau:" không có số "3." nên Điều 4a nằm trong chunk Khoản 2 và không có Khoản 3 | "3. Bổ sung Điều 4a vào sau Điều 4 như sau:" |
| 7 | NĐ 88, Điều 1 khoản 7 | "không trao đối với tổ chức đại diện" | "không trao đổi với tổ chức đại diện" |

**Cả bảy chỗ đã có sẵn trong HTML thô của vbpl** (`data/raw/docs/<id>.json`; ví dụ mục 3 kết thúc đúng ở
"…Hội đồng do</p>"), nên parser sao chép trung thực nguồn: đây là lỗi chất lượng của nguồn, không phải lỗi parser.
Hai điều cần chú ý:

- Mục 1 đến 3 là **đoạn bị cắt giữa câu ngay trước cụm "Thủ tướng Chính phủ"**, nặng hơn lỗi chính tả vì câu
  mất chủ thể. Quét thử toàn kho: 155 dòng (trong 150.590 dòng của chunk Điều và Khoản) kết thúc bằng từ không thể
  là cuối câu ("của" 57 lần, "trình" 23 lần, "được", "hoặc", "do"…) ở 91 văn bản. Đây là cận dưới, chưa kiểm từng
  dòng nên chưa kết luận nguyên nhân chung. Các Điều của hai văn bản này dùng làm nhãn trong
  `questions_draft1.csv` (Luật 84: Điều 21, 23, 27, 38, 46, 73; NĐ 58: Điều 4) không nằm trong danh sách lệch chữ
  (khớp nguyên văn hoặc chỉ lệch hoa/thường, dấu câu, "hằng/hàng"); Điều 87 và 88 Luật 84 không phải nhãn. 91 văn
  bản còn lại chưa kiểm xem có Điều nào là nhãn không.
- NĐ 88/2015 là văn bản đi đường dự phòng, nên mục 6 làm số Khoản trong kho không khớp văn bản gốc: trích dẫn
  "khoản 3 Điều 1" sẽ không có chunk nào tương ứng.

### Không phải lỗi

- "hằng năm" (vbpl) và "hàng năm" (Công báo): hai cách viết đều đúng; chiếm phần lớn số chunk "chỉ lệch" của Luật 84.
- Lệch hoa/thường ("trung ương" và "Trung ương", "bộ" và "Bộ") và dấu câu cuối câu: bản vbpl và Công báo khác
  nhau, nội dung giống.

### Chưa làm

- Đối chiếu **TT 10/2020/TT-BLĐTBXH** với Công báo khi tìm được bản PDF chính thức; cổng Công báo hiện không có kết quả theo số hiệu
  (đã thay bằng TT 19/2016/TT-BYT cho phần so chữ, xem trên).
- Phụ lục TT 18/2021 (3 chunk): biểu mẫu và bảng không so tự động được; Công báo tách chữ từ PDF lẫn thứ tự các ví dụ
  (HTML vbpl có cả "2320 giờ" của ví dụ công ty X và "2296 giờ" của ví dụ công nhân A, hai ví dụ khác nhau).

Đề xuất: lỗi nguồn ở mục 1 đến 7 có vá từ Công báo hay không do @qhuyitb quyết; chưa sửa dữ liệu.
