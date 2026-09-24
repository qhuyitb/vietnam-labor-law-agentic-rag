# Soát logic thu thập: chọn nhầm và bỏ sót

Soát ngày 2026-09-24, offline, trên 597 diagram đã cache trong `data/raw/diagrams`
(152.160 cạnh, 67.785 văn bản hàng xóm có tiêu đề) và code discover ở commit `8982478`.

## 1. Raw hiện tại (chiến lược cũ) sót văn bản lõi

Thiếu trong `data/raw` dù diagram của kho có nhắc tới: NĐ 38/2022 và 90/2019 (lương tối thiểu),
TT 10/2020/TT-BLĐTBXH, NĐ 44/2013, 49/2013, 27/2014, 39/2016, 61/2020 (sửa NĐ 28/2015 về BHTN),
TT 28/2015/TT-BLĐTBXH, Luật 69/2020/QH14. Các văn bản này đều có từ khóa lao động trong tiêu đề,
nên discover mới sẽ lấy được. Tổng cộng 653 văn bản liên quan chưa tải.

## 2. Discover mới: bỏ sót văn bản có tiêu đề không chứa từ khóa

`is_relevant` chỉ xét tiêu đề. Nếu tiêu đề thiếu từ khóa thì văn bản chỉ được tải khi là lá hiệu lực,
còn không thì mất.

- 28/127 văn bản đang có trong kho sẽ bị coi là không liên quan. Trong đó có văn bản lõi:
  NĐ 135/2020 (tuổi nghỉ hưu), TT 11/2013/TT-BLĐTBXH (công việc nhẹ cho người dưới 15 tuổi),
  TT 46/2016/TT-BYT (bệnh cần chữa trị dài ngày), TT 26/2016/TT-BYT (vi khí hậu), NĐ 43/2021
  (CSDL bảo hiểm).
- Nguồn không ghi quan hệ "hướng dẫn" bằng mã 9 một cách nhất quán: NĐ 135/2020 nối với BLLĐ bằng
  **mã 3** (căn cứ ban hành).
- Có 222 văn bản trung ương, không phải địa phương, hướng dẫn (mã 9) một văn bản lao động hoặc lấy
  một luật lao động làm căn cứ (mã 3) mà tiêu đề không có từ khóa. Ví dụ: QĐ 188/1999/QĐ-TTg (tuần
  làm việc 40 giờ), TT 36/2012/TT-BLĐTBXH (nghề nặng nhọc, độc hại), TT 04/2014/TT-BLĐTBXH
  (phương tiện bảo vệ cá nhân), NĐ 205/2004 (thang lương, bảng lương), TT 05/2012/TT-BGTVT
  (thời giờ làm việc của thuyền viên). Nhóm này cũng có nhiễu: nhiều quy trình kiểm định kỹ thuật
  an toàn của Bộ Quốc phòng và Bộ Công Thương.

## 3. Chọn nhầm

- Bộ lọc địa phương: không thấy văn bản trung ương nào bị loại nhầm (26 trường hợp nghi ngờ đều là
  HĐND/UBND có nhắc tới nghị định).
- Từ khóa: 129/766 hàng xóm "liên quan" có tiêu đề ngoài lề (lương công chức 41, kiểm định 21,
  quân nhân/Quân đội/Công an 32, thương binh 12). Discover sẽ tải và mở rộng tiếp từ các văn bản
  này, còn `scope.py` giữ chúng vì chúng có tiêu đề lao động.
- Kho 127 văn bản hiện nay đang giữ trọn văn bản của các luật và nghị định chỉ sửa một phần nhỏ
  văn bản lao động: Luật Doanh nghiệp 59/2020, Luật Bảo vệ quyền lợi người tiêu dùng 19/2023,
  Luật Thanh tra 84/2025, Luật Nhà giáo 73/2025, Luật Công nghiệp công nghệ số 71/2025,
  Luật 35/2018 (37 luật quy hoạch), NĐ 35/2022 (khu công nghiệp), TT 24/2020/TT-BYT (giấy báo tử),
  NĐ 152/2018 và 349/2025 (vận động viên)...

## 4. Lỗi code

| # | Chỗ | Lỗi |
|---|---|---|
| D1 | `discover._diagram` | Lỗi mạng hoặc 5xx sau khi đã retry thì trả `None`, không ghi lại. Văn bản không được mở rộng, còn `closure_gap` đọc diagram thiếu thành rỗng nên vẫn báo `0` |
| D2 | `discover.discover` | Khi cầu dao `--max-docs` bật, lệnh in `referenced but not discovered: 0`, dễ đọc thành "đã đủ" |
| D3 | `crawler.crawl` | `empty body` chỉ đếm `content_chars == 0`, bỏ qua 15 văn bản chỉ có khung HTML rỗng (83 ký tự) |

## 5. Đã sửa (branch `fix/discover-recall`)

- Hàng xóm hướng dẫn (mã 9) một văn bản lõi thì là `guidance`, được tải và mở rộng. Văn bản lõi là
  văn bản có trong `document_list.csv`, luật lao động, hoặc văn bản có tiêu đề nhắc tên luật lao động.
- Hàng xóm lấy một luật lao động làm căn cứ (mã 3) thì là `basis`: được tải nhưng không mở rộng.
  `scope.py` tự giữ nếu số hiệu có `LĐTBXH`; còn lại ghi `basis_review` để người duyệt.
- Thêm từ khóa: nghỉ hưu, thời giờ làm việc, thời giờ nghỉ ngơi, tuần làm việc, nặng nhọc độc hại,
  phương tiện bảo vệ cá nhân.
- Văn bản gặp trước làm lá, sau đó gặp lại mà liên quan thì được nâng lên và mở rộng.
- D1, D2: in `unknown` và trả mã lỗi 1. D3: đếm văn bản rỗng theo chữ thật (`text_chars` trong manifest).
- Mô phỏng offline trên diagram đã cache: thêm khoảng 250 văn bản (127 `basis`, 71 `guidance`,
  48 `title`); TT 11/2013, TT 26/2016/TT-BYT được lấy qua `guidance`, TT 46/2016/TT-BYT và NĐ 43/2021
  qua `basis`.
- Từ khóa chỉ cần liên quan pháp luật lao động (người dùng chốt 2026-09-24): không loại theo nhóm
  công chức/quân đội; chỉ bỏ cụm khớp tình cờ trước khi dò (`domain.INCIDENTAL_RE`: "vị trí việc làm",
  "lao động công ích", "Huân chương/Anh hùng Lao động") và tên Bộ viết không gạch nối. Trên kho
  1.392 văn bản: 67 văn bản không còn khớp từ khóa.
