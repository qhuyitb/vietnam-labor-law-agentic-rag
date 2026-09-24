# Thu thập và xử lý dữ liệu pháp luật lao động: tài liệu để review

Tài liệu này mô tả cách hệ thống gom, tải và lọc văn bản pháp luật lao động từ vbpl.vn, kèm số liệu
lần chạy thật và những chỗ còn chưa chắc. Mục đích: nhờ người đọc soi xem **có sót văn bản, có lấy
nhầm văn bản, và có xử lý sai nội dung** hay không.

Trạng thái ngày 2026-09-24, branch `fix/discover-recall`, sau lần chạy thật đầy đủ. Code nằm ở `src/lawrag/vbpl/`
(thu thập) và `src/lawrag/processing/` (lọc, tách cấu trúc, chunk).

Câu hỏi cụ thể cần người review trả lời nằm ở **mục 8**.

---

## 1. Nguồn dữ liệu

- vbpl.vn (Cơ sở dữ liệu quốc gia về văn bản pháp luật, Bộ Tư pháp). Trang web là Next.js, HTML
  không chứa nội dung, nên **không cào HTML**. Dữ liệu lấy qua gateway JSON công khai, không cần token:
  - `GET /doc/{id}`: metadata và toàn văn (HTML trong `documentContent.content`);
  - `GET /doc/{id}/history`: lịch sử hiệu lực;
  - `GET /doc/{id}/diagram`: "lược đồ", tức danh sách văn bản có quan hệ với văn bản này, ở cả hai
    chiều, **kèm tiêu đề** và mã quan hệ.
- Văn bản mới có sẵn cấu trúc trong HTML (`class="prov-article"`, `prov-clause`...). Văn bản cũ là
  HTML thường, phải tách bằng regex.
- Chỉ lấy văn bản **trung ương** (Quốc hội, Chính phủ, Thủ tướng, các Bộ). Văn bản của HĐND/UBND
  tỉnh bị loại.

Mã quan hệ trong diagram (bảng đóng băng ở `vbpl/vocab.py`, gặp mã lạ thì dừng cả lần chạy):

| Mã | Nghĩa | Mã | Nghĩa |
|---|---|---|---|
| 1 | bị bãi bỏ | 8 | được hướng dẫn áp dụng |
| 2 | được công bố | 9 | được quy định chi tiết, hướng dẫn thi hành |
| 3 | căn cứ ban hành | 10 | được sửa đổi bổ sung |
| 4 | được dẫn chiếu | 11 | bị tạm ngưng hiệu lực |
| 5 | bị đình chỉ thi hành | 12 | được thay thế |
| 6 | được đính chính | 14 | được giải thích |
| 7 | được hợp nhất | | |

Nhóm **tác động hiệu lực**: 1, 5, 6, 10, 11, 12.

---

## 2. Tổng quan ba bước

```
document_list.csv ──► (1) discover ──► discovered.jsonl ──► (2) crawl ──► data/raw/docs, history
  23 văn bản gốc        đi theo diagram     danh sách id                         │
                                                                               ▼
                                   (3) make process: lọc phạm vi lúc đọc, tách cấu trúc, chunk
```

- Bước 1 và 2 gọi mạng. Bước 3 chỉ đọc file đã tải, chạy lại thoải mái.
- **Raw không bao giờ bị xóa.** Mọi quyết định giữ hay loại áp dụng lúc đọc (bước 3), nên đổi luật
  lọc thì không phải tải lại.

---

## 3. Bước 1: gom danh sách văn bản (`vbpl/discover.py`)

### Điểm xuất phát

23 văn bản trong `data/testset/document_list.csv`, do người chọn. 8 văn bản ban đầu:

| Số hiệu | Tên | Vai trò |
|---|---|---|
| 45/2019/QH14 | Bộ luật Lao động | seed |
| 41/2024/QH15 | Luật Bảo hiểm xã hội | seed |
| 74/2025/QH15 | Luật Việc làm | seed |
| 84/2015/QH13 | Luật An toàn, vệ sinh lao động | seed |
| 50/2024/QH15 | Luật Công đoàn | seed |
| 58/2014/QH13 | Luật Bảo hiểm xã hội 2014 | seed-old |
| 145/2020/NĐ-CP | NĐ hướng dẫn BLLĐ về điều kiện lao động và quan hệ lao động | guidance |
| 152/2020/NĐ-CP | NĐ về người lao động nước ngoài làm việc tại Việt Nam | guidance |

Cộng 15 văn bản người duyệt giữ lại từ nhóm `basis_review` (mục 5), sau khi đọc căn cứ ban hành và
Điều 1 của từng văn bản: TT 46/2016/TT-BYT (danh mục bệnh cần chữa trị dài ngày), NĐ 43/2021 (CSDL
bảo hiểm), TT 09/2023/TT-BYT (khám sức khỏe), TT 09/2025/TT-BYT và 8 quy chuẩn vệ sinh lao động
của Bộ Y tế (bụi, hóa chất, điện từ trường, chiếu sáng, tử ngoại, tiếng ồn, rung), NĐ 111/2022 và NĐ
235/2026 (hợp đồng lao động trong đơn vị sự nghiệp công lập), TT 122/2020/TT-BCA (quy trình giải
quyết BHXH trong Công an nhân dân). Các quy chuẩn Bộ Y tế chỉ có phần thông tư ban hành; bảng giá
trị giới hạn nằm ở file đính kèm mà gateway không có.

### Điểm xuất phát thứ hai: danh mục toàn bộ nguồn (deviation #18)

vbpl không ghi quan hệ cho mọi văn bản. Lật toàn bộ danh mục của nguồn (`make coverage`, 172.456
văn bản) cho thấy 1.914 văn bản quy phạm pháp luật trung ương có tiêu đề lao động, trong đó 544 văn
bản không có quan hệ nào nối tới kho, ví dụ NĐ 105/2026 hướng dẫn Luật Công đoàn về tài chính công
đoàn, NQ 78/2025/UBTVQH15 về BHXH của chủ hộ kinh doanh. Vì vậy discover lấy cả 1.914 văn bản này
làm điểm xuất phát (`origin=catalog`), chỉ nhận văn bản mà nguồn phân loại là văn bản quy phạm pháp
luật (`VBQPPL`): công văn, sắc lệnh chưa phân loại, văn bản hợp nhất bị loại.

### Cách đi

Duyệt theo chiều rộng. Mỗi văn bản gọi diagram một lần, sau đó xét từng hàng xóm. Vì diagram có
sẵn tiêu đề của hàng xóm, việc quyết định tải hay không được làm **trước khi tải**. Luật đầu tiên
khớp sẽ quyết định:

| # | Văn bản | Nhãn `relevance` | Tải | Đi tiếp từ nó |
|---|---|---|---|---|
| 1 | có trong `document_list.csv` | `listed` | có | chỉ khi `role` là seed, seed-old |
| 2 | tiêu đề có **từ khóa lao động** và không phải văn bản địa phương (kể cả gốc từ danh mục) | `title` | có | có |
| 3 | **hướng dẫn** (mã 9) một văn bản lõi; bản thân nó không phải luật, không phải văn bản địa phương | `guidance` | có | **không** |
| 4 | lấy một **luật lao động** làm **căn cứ ban hành** (mã 3); cùng điều kiện như trên | `basis` | có | **không** |
| 5 | tác động hiệu lực (mã 1/5/6/10/11/12) lên một văn bản đang được mở rộng | `leaf` | có | **không** |
| – | còn lại, và mọi quan hệ mã 7 (văn bản hợp nhất, phần lớn không có toàn văn) | – | chỉ ghi cạnh | |

**Mở rộng theo vai trò, không theo trạng thái "có trong danh sách"** (chốt 2026-09-24 theo tài
liệu review của nhóm): "listed" không phải vai trò. Chỉ luật gốc và văn bản có tiêu đề lao động là
đầu mối để đi tiếp; văn bản hướng dẫn, căn cứ, lá hiệu lực chỉ được thêm rồi dừng. Đo offline: mở
rộng từ văn bản hướng dẫn không thêm được văn bản lao động nào, chỉ kéo về 31 văn bản ngoài lĩnh vực
(mục lục ngân sách, kinh doanh đa cấp, quỹ từ thiện).

Giải thích các khái niệm trong bảng:

- **Từ khóa lao động** (`src/lawrag/domain.py`): lao động, tiền lương, mức lương, lương hưu, lương
  tối thiểu, bảo hiểm xã hội, bảo hiểm thất nghiệp, việc làm, công đoàn, an toàn vệ sinh lao động,
  tai nạn lao động, bệnh nghề nghiệp, hưu trí, đình công, thanh tra lao động, kỹ năng nghề, nghỉ
  hưu, thời giờ làm việc, thời giờ nghỉ ngơi, tuần làm việc, nặng nhọc độc hại, phương tiện bảo vệ
  cá nhân.
  - Trước khi dò, các cụm **chứa từ khóa nhưng không nói về lao động** bị bỏ khỏi tiêu đề: tên "Bộ
    Lao động - Thương binh và Xã hội" (mọi cách viết), "vị trí việc làm" (biên chế công chức), "lao
    động công ích" (nghĩa vụ công dân), "Huân chương/Anh hùng Lao động".
  - Cố ý **không** có "giáo dục nghề nghiệp", "dạy nghề", "bảo hiểm y tế": đây là vùng ranh giới,
    cần văn bản nào thì thêm tay vào `document_list.csv`.
- **Văn bản lõi**: có trong `document_list.csv`, **hoặc** là một luật có tiêu đề lao động, **hoặc**
  tiêu đề nhắc tên một luật lao động (Bộ luật Lao động, Luật Bảo hiểm xã hội, Luật Việc làm, Luật An
  toàn vệ sinh lao động, Luật Công đoàn, Luật Người lao động Việt Nam đi làm việc ở nước ngoài).
- **Văn bản địa phương**: tiêu đề hoặc số hiệu có HĐND, UBND, hoặc ký hiệu cũ "-UB".
- Một văn bản gặp trước ở dạng `leaf`, sau đó gặp lại qua luật 1–3, sẽ được nâng lên và mở rộng.

### Vì sao có luật 3 và 4

Nếu chỉ xét tiêu đề (luật 1, 2) thì sót các văn bản lõi có tiêu đề không chứa từ khóa, ví dụ:
- NĐ 135/2020 "Quy định về tuổi nghỉ hưu";
- TT 11/2013/TT-BLĐTBXH "Danh mục công việc nhẹ được sử dụng người dưới 15 tuổi làm việc";
- TT 46/2016/TT-BYT "Danh mục bệnh cần chữa trị dài ngày";
- QĐ 188/1999/QĐ-TTg "tuần làm việc 40 giờ".

Nguồn ghi quan hệ hướng dẫn **không nhất quán**: NĐ 135/2020 nối với Bộ luật Lao động bằng mã 3 (căn
cứ), không phải mã 9 (hướng dẫn). Vì vậy phải xét cả mã 3.

Ngược lại, hai quan hệ này cũng mang nhiễu, nên có các hạn chế sau:
- **Chỉ xét trên văn bản lõi.** Ví dụ NĐ 204/2004 "chế độ tiền lương đối với cán bộ, công chức" có
  từ khóa, nhưng 89 văn bản hướng dẫn nó là về lương công chức, thuế, dự toán xây dựng.
- **Mã 9 và mã 3 chỉ được tải, không đi tiếp.** Riêng mã 3, vì rất nhiều nghị định liệt kê Bộ luật Lao động trong phần
  căn cứ mà nội dung không liên quan: thi hành án hình sự, tinh giản biên chế, đăng ký doanh nghiệp.
- Luật/Bộ luật không vào theo đường này: luật không hướng dẫn luật. Nguồn từng ghi Bộ luật Tố tụng
  dân sự là "văn bản hướng dẫn" Bộ luật Lao động.

### Điều kiện dừng và bằng chứng không sót

- Dừng khi hàng đợi rỗng, tức đã đạt điểm bất động. Có hai giới hạn an toàn: độ sâu 8 và tối đa
  3.000 văn bản.
- Cuối lần chạy, lệnh đọc lại diagram của mọi văn bản đã mở rộng và đếm số hàng xóm **đủ điều kiện
  lấy mà chưa có** trong danh sách. Dòng `relevant documents referenced but not discovered: N`
  phải là **0**.
- Nếu có diagram lỗi mạng hoặc chạm giới hạn, dòng này in `unknown` và lệnh trả mã lỗi. Trước đây
  lệnh in `0` ngay cả khi có diagram lỗi mạng, tức báo "đủ" dù chưa kiểm được.

---

## 4. Bước 2: tải nội dung (`vbpl/crawler.py`)

- Với mỗi id trong `discovered.jsonl`: gọi `/doc/{id}` và `/doc/{id}/history`, lưu
  `data/raw/docs/{id}.json`, `data/raw/history/{id}.json`, thêm một dòng vào `manifest.jsonl`.
- Gọi tuần tự, cách nhau tối thiểu 0,3 giây.
  - Lỗi mạng hoặc 5xx: thử lại 3 lần, vẫn lỗi thì bỏ qua; chạy lại lệnh sẽ tự thử tiếp.
  - Lỗi 4xx: coi là vĩnh viễn, ghi vào `failed_ids.txt`, không thử lại.
- File đã có thì bỏ qua, nên chạy lại chỉ tải phần còn thiếu.
- `manifest.jsonl` ghi ba vân tay:
  - `content_hash` (toàn văn), `meta_hash` (metadata), `history_hash` (lịch sử hiệu lực);
  - các vân tay này bỏ qua trường hay đổi vặt như `viewCount`, `updatedDate`;
  - `make delta` dùng chúng để so hai lần chụp.
- Manifest còn có `text_chars` (số ký tự chữ thật), `snapshot_date` và `fetched_at`. Văn bản chưa
  có toàn văn trên nguồn trả về một khung HTML rỗng dài 83 ký tự, nên phải đếm chữ thật mới phát
  hiện được.

---

## 5. Bước 3: lọc phạm vi kho lúc đọc (`processing/scope.py`)

Xét trên mọi file trong `data/raw/docs`. Luật đầu tiên khớp sẽ quyết định:

| Luật | Quyết định | Điều kiện |
|---|---|---|
| `excluded_manual` | loại | id có trong `data/testset/excluded_ids.txt` (người duyệt) |
| `local` | loại | cơ quan ban hành hoặc số hiệu là HĐND/UBND |
| `listed` | giữ | có trong `document_list.csv` |
| `not_normative` | loại | nguồn không phân loại là văn bản quy phạm pháp luật: công văn, "văn bản khác", sắc lệnh cũ chưa phân loại, văn bản hợp nhất (đề cương 2.3) |
| `labor_title` | giữ | tiêu đề có từ khóa lao động (cùng hàm với bước 1) |
| `relation` | giữ | `relevance=guidance`, hoặc `basis` mà số hiệu có "LĐTBXH" |
| `basis_review` | loại, **chờ người duyệt** | `basis` do cơ quan khác ban hành |
| `not_discovered` | loại | file raw của lần gom cũ, không còn trong danh sách mới |
| `too_deep`, `law_as_guidance`, `parent_not_guidance`, `parent_out` | loại | các luật theo đường đi, di sản từ chiến lược cũ |
| `path` | giữ | không luật nào ở trên khớp |

Nhóm `basis_review` trộn lẫn văn bản lõi (TT 46/2016/TT-BYT, NĐ 43/2021 về CSDL bảo hiểm, TT
14/2013/TT-BYT khám sức khỏe) với văn bản không liên quan. Không có ngưỡng tự động nào tách sạch
được, nên để người duyệt: văn bản nào giữ thì thêm id vào `document_list.csv`.

Quyết định cho từng văn bản ghi ở `data/processed/scope.jsonl` (trường `rule`), để soát lại được.

---

## 6. Bước 3 (tiếp): tách cấu trúc và chunk (`processing/parser.py`, `chunker.py`)

### Tách cấu trúc

- **Văn bản mới:** đọc theo class `prov-*` do nguồn gắn.
- **Văn bản cũ:** regex "Điều N.", đánh dấu `from_fallback_parser`.
- **Văn bản không có Điều** (thông tư cũ): chia theo mục La Mã "I., II.". Không có mục La Mã thì chia
  theo mục "1.", "1-", "1/". Viết liền thì lấy cả văn bản làm một đơn vị. Metadata ghi `unit`
  (`article` / `section` / `body`), trích dẫn dạng "Điểm 1 Mục II".
- **Bảng bị bỏ khi làm sạch**, trừ khi cả toàn văn nằm trong bảng (văn bản cũ dàn trang bằng bảng
  như 26-LĐTT, 33-LĐ/TT): khi đó đọc lại có giữ bảng.
- **Phần đuôi:**
  - khối chữ ký ("Nơi nhận", "KT. BỘ TRƯỞNG") bị bỏ;
  - phụ lục và văn bản ban hành kèm theo thành chunk riêng, có cờ `appendix_label`.

### Lỗi của nguồn mà parser chịu được

Mỗi lỗi có test dựng lại đúng văn bản thật, ở `tests/processing/test_parser_source_defects.py`.

| Lỗi của nguồn | Ví dụ thật | Xử lý |
|---|---|---|
| Tiêu đề Điều gắn nhầm class `prov-clause` | Luật BHXH 41/2024, Điều 6 | nhận là Điều nếu số liền sau Điều trước |
| Gõ nhầm "Điêu 38." | Luật BHXH 41/2024 | chấp nhận "Điêu" |
| Tiêu đề bị cắt chữ "ề 27." | NĐ 85/2026 | nhận nếu số liền sau; khoản không có Điều thì giữ trong Điều không số kèm cảnh báo, không đoán số |
| Tiêu đề nằm trong `<h2>`, `<h6>` | NĐ 33/2016 | đọc cả thẻ tiêu đề |
| Văn bản sửa đổi trích nguyên "Điều 24b." | NĐ 88/2015 | sau câu "…sửa đổi/bổ sung… như sau:", "Điều N." là nội dung trích dẫn cho tới dấu đóng ngoặc kép, trừ Điều mang số liền sau |
| "Phụ lục I. Tên viết thường" không được nhận là phụ lục | TT 21/2021 | chấp nhận nhãn có số và dấu ngăn |
| "(Ban hành kèm theo…)" dính cuối dòng tên | QĐ 488/QĐ-BHXH (126 nghìn ký tự dính vào Điều 3) | dò chú thích giữa dòng |

### Chunk

- Đơn vị mặc định là một Điều. Điều dài hơn 3.000 ký tự thì tách xuống Khoản, mỗi Khoản giữ
  `parent_id` trỏ về Điều.
- Chunk nào dài hơn 9.000 ký tự (thường là danh mục, biểu mẫu không có tiêu đề "Phụ lục") thì cắt
  theo đoạn, để không vượt giới hạn 8.192 token của BGE-M3.
- `text` là nguyên văn để trích dẫn. `embedding_text` là `text` có thêm chuỗi ngữ cảnh "Tên văn bản
  > Chương > Mục > Điều", chỉ dùng khi embedding.

---

## 7. Số liệu lần chạy thật

### Lần discover theo tiêu đề (trước khi thêm luật 3, 4)

- 1.532 văn bản, 30.480 cạnh, `not discovered: 0`.
- Theo độ sâu: 0=8, 1=217, 2=228, 3=576, 4=322, 5=136, 6=32, 7=9, 8=4.
- Mở rộng: 1.415; lá: 117.
- Đối chiếu với danh sách văn bản lõi tự lập: đủ 18/18, gồm NĐ 145/2020, 152/2020, 12/2022, 38/2022,
  90/2019, 74/2024, 158/2025, 135/2020, TT 10/2020/TT-BLĐTBXH, Luật 69/2020...
- Crawl: tải 1.411, bỏ qua 117 văn bản đã có, **4 văn bản lỗi mạng** chưa tải lại: 22507 (Luật
  35/2002 sửa BLLĐ), 2165, 21817, 23570.
- So với chiến lược cũ (598 văn bản, đi theo loại quan hệ với độ sâu cố định): chiến lược cũ **sót**
  NĐ 38/2022, 90/2019 (lương tối thiểu), TT 10/2020, NĐ 44/2013, 49/2013, 27/2014, 39/2016, Luật
  69/2020... và **lấy nhầm** 481 văn bản ngoài lĩnh vực (Luật Tổ chức Chính phủ, Luật Ngân sách, Luật
  Đất đai...).

### Lần chạy cuối (có luật 3, 4 và danh mục làm điểm xuất phát), 2026-09-24

- **Danh mục toàn bộ nguồn:** 172.456 văn bản, lật đủ 345 trang không lệch; 1.914 văn bản quy phạm
  pháp luật trung ương có tiêu đề lao động.
- **Discover (mở rộng theo vai trò):** 2.318 văn bản, 38.171 cạnh, `not discovered: 0`, không có
  diagram lỗi, không chạm cầu dao. Theo độ sâu: 0=1.928, 1=378, 2=11, 3=1. Theo lý do lấy: `title`
  1.956, `listed` 23, `guidance` 76, `basis` 120, `leaf` 143. 1.962 văn bản là đầu mối (mở rộng),
  356 chỉ được thêm. So với lần mở rộng cả văn bản hướng dẫn (2.380 văn bản): bớt 62 văn bản, đều
  là lá ngoài lĩnh vực (mục lục ngân sách, kinh doanh đa cấp, quỹ từ thiện...).
- **Đối chiếu độ phủ sau discover:** `labor candidates not discovered: 0`. Mọi văn bản đủ điều kiện
  trong toàn bộ nguồn đều đã có trong danh sách.
- **Đối chiếu văn bản lõi tự lập (18 văn bản):** đủ 18/18, gồm NĐ 105/2026 (tài chính công đoàn), NQ
  78/2025/UBTVQH15, NĐ 283/2026, NĐ 374/2025, TT 11/2013, TT 46/2016/TT-BYT.
- **Crawl:** 2.912 file raw. **8 văn bản không tải được** vì gateway trả `HTTP 500` cố định cho
  `/doc/{id}` (còn `/history` vẫn 200); đây là lỗi dữ liệu phía nguồn: 22507 (Luật 35/2002 sửa BLLĐ
  1994), 2165, 21817, 21821, 23570, 23577, và 2097, 2101 (hai nghị quyết về dự án Luật Công đoàn).

### Kho sau bước 3

Chạy trên 2.912 file raw:
- **giữ 2.156 văn bản**: `labor_title` 1.903, `path` 139, `relation` 91, `listed` 23;
- **loại:** `not_discovered` 552 (raw của các lần gom cũ), `basis_review` 99 (chờ duyệt, đã duyệt 1
  lần), `local` 86, `not_normative` 19 (công văn, văn bản khác, sắc lệnh chưa phân loại, văn bản
  hợp nhất);
- **32.694 chunk**, không trùng id, chunk dài nhất 16 nghìn ký tự. Gồm 19.876 đơn vị (Điều hoặc
  mục) và 54.683 Khoản. Theo đơn vị: 26.533 chunk Điều, 5.295 chunk mục La Mã, 866 chunk phần thân;
  1.133 chunk phụ lục;
- **văn bản không ra chunk:** 53, đều rỗng ở nguồn (chỉ có khung HTML hoặc chỉ có PDF);
- **văn bản có cảnh báo parser:** 175, phần lớn "số Điều nhảy cóc" ở văn bản sửa đổi (TODO);
- **văn bản đi đường regex (HTML cũ):** 1.042;
- **văn bản có mâu thuẫn hiệu lực:** 459.

---

## 8. Chỗ còn yếu và câu hỏi cho người review

### Có thể sót

1. **Độ phủ dựa trên tiêu đề.** Nhờ danh mục toàn bộ nguồn, mọi văn bản quy phạm pháp luật trung
   ương có tiêu đề lao động đều được lấy, dù đồ thị quan hệ có nối tới hay không. Văn bản lao động có
   tiêu đề không chứa từ khóa thì vẫn chỉ được lấy nếu có quan hệ hướng dẫn hoặc căn cứ với văn bản
   lõi. *Anh/chị có biết văn bản lao động quan trọng nào mà hệ thống có thể không có không?*
2. **Từ khóa dựa trên tiêu đề.** *Có chủ đề lao động nào mà tiêu đề văn bản thường không chứa các từ
   khóa ở mục 3 không?* (ví dụ: hợp đồng, kỷ luật, tranh chấp, lao động nữ, người chưa thành niên,
   cho thuê lại lao động... hiện đều bắt được nhờ chữ "lao động").
3. **Nhóm `basis_review`** đang bị loại cho tới khi có người duyệt: *có nên mặc định giữ không?*
4. **Giáo dục nghề nghiệp, dạy nghề, bảo hiểm y tế** đang ngoài phạm vi: *có đúng với phạm vi đề tài không?*

### Có thể lấy nhầm

5. Văn bản về công chức, quân nhân, công an, người có công vẫn được giữ nếu tiêu đề có từ khóa (lương
   hưu quân nhân, quỹ tiền lương, lương công chức). Đã chốt "miễn liên quan pháp luật lao động là
   được". *Cách hiểu này có quá rộng không?*
6. Kho giữ trọn văn bản của các luật chỉ sửa một phần nhỏ văn bản lao động (Luật Doanh nghiệp 2020,
   Luật Thanh tra 2025...). Chúng cần cho việc kiểm hiệu lực, nhưng có thể gây nhiễu khi truy xuất.

### Có thể xử lý sai nội dung

7. 117 văn bản có cảnh báo "số Điều nhảy cóc", phần lớn là văn bản sửa đổi có trích dẫn nằm ở đường
   class. Chưa sửa (TODO).
8. Điều bên trong văn bản "ban hành kèm theo" (quy chế, quy định) hiện gộp thành một phụ lục, chưa
   tách thành Điều riêng (TODO).
9. Bảng biểu bị bỏ khi làm sạch: mức lương, danh mục nghề dạng bảng sẽ không có trong kho. *Có cần giữ không?*
10. NĐ 74/2019 là bản OCR nhiều lỗi chữ; NĐ 88/2015 có khoảng trắng chen giữa từ. Chưa xử lý.
11. **Trạng thái hiệu lực của nguồn có lỗi thật:** Luật BHXH 41/2024 bị ghi "hết hiệu lực" từ
    01/01/2026. Hệ thống gắn cờ mâu thuẫn nhưng không tự sửa. *Người review có thể kiểm tay vài văn
    bản trong `data/processed/validity_conflicts.txt` không?*

### Đề nghị cách kiểm tay

- Chọn 5 văn bản (1 luật, 2 nghị định, 2 thông tư), so số Điều và vài Điều ngẫu nhiên với bản
  trên congbao.chinhphu.vn hoặc thuvienphapluat.
- Mở `data/processed/scope.jsonl`, xem 30 văn bản bị loại ngẫu nhiên (`"keep": false`) để tìm văn
  bản lao động bị loại nhầm, và 30 văn bản được giữ ngẫu nhiên để tìm văn bản lấy nhầm.

---

## 9. Lệnh chạy lại toàn bộ

```bash
make coverage                                                  # tải danh mục toàn bộ nguồn
SNAPSHOT_DATE=2026-09-24 make discover | tee data/raw/discover.log   # "not discovered: 0"
SNAPSHOT_DATE=2026-09-24 make crawl | tee data/raw/crawl.log        # chỉ còn 8 lỗi HTTP 500 của nguồn
make coverage ARGS=--offline                                   # "labor candidates not discovered: 0"
make process && make knowledge                                 # 2.156 văn bản, 32.694 chunk
```

Chi tiết kỹ thuật và lịch sử quyết định:
- `docs/notes/discover-audit.md`: soát logic thu thập;
- `docs/notes/parser-issues.md`: lỗi parser;
- `docs/notes/deviations.md`, các dòng 14–18: khác biệt so với đề cương.
