# Khảo sát nguồn dữ liệu vbpl.vn (GĐ 1)

Ngày khảo sát: 2026-09-14. Công cụ: WebFetch (GET), đọc code các dự án đã crawl.
Chưa test được request POST và server action từ máy này; các mục đánh dấu **[chưa tự kiểm]**
lấy từ tài liệu của dự án `cmtri2005/graphrag-legal-thesis` (kiểm ngày 2026-09-04) và phải
xác nhận lại ở nhà bằng `curl`/Python trước khi viết crawler.

## 1. Kết luận chính

1. **vbpl.vn phiên bản mới (từ 23/4/2026) là Next.js, nội dung tải bằng JavaScript.**
   Trang tìm kiếm, danh sách, chi tiết đều chỉ trả về vỏ "Đang tải dữ liệu...".
   Cào HTML trực tiếp bằng requests/BeautifulSoup như đề cương dự kiến **không dùng được**.
2. **Dữ liệu thật nằm ở gateway JSON công khai, không cần token:**
   `https://vbpl-bientap-gateway.moj.gov.vn/api/qtdc/public/doc/{id}`.
   Trả metadata đầy đủ, trạng thái hiệu lực có mã, và toàn văn HTML.
3. **HTML toàn văn của văn bản mới đã được gắn cấu trúc sẵn**: mỗi `<p>` có `id` UUID và class
   `prov-chapter` / `prov-article` / `prov-clause` / `prov-item`. Bước "phân tích cấu trúc bằng
   regex" trong đề cương trở thành đọc class, chỉ cần regex dự phòng cho văn bản cũ.
4. **Quan hệ văn bản có endpoint riêng** `/doc/{id}/diagram`, hai chiều, mã quan hệ là số
   (`referenceType`) đã có bảng tra kiểm chứng tay (mục 5).
5. **Dữ liệu hiệu lực của nguồn có lỗi thật**, không được tin mù (mục 7). Đây là bằng chứng
   trực tiếp cho node `filter_validity` và cho phần rủi ro của đề cương.

Đề cương mục 3.1 cần sửa: nguồn vẫn là CSDLQG về pháp luật, nhưng kênh lấy là API gateway,
không phải cào HTML; Playwright chỉ cần cho cây điều khoản (tùy chọn) hoặc khi build id đổi.

## 2. Endpoint đã xác nhận (GET, không auth)

| Endpoint | Đã tự kiểm | Nội dung |
|---|---|---|
| `GET /api/qtdc/public/doc/{id}` | ✅ | metadata + `documentContent.content` (HTML) |
| `GET /api/qtdc/public/doc/{id}/history` | ✅ | lịch sử mốc hiệu lực (`DATE_BH`, `DATE_HL`, `DATE_HHL`, `HHL`, `HHL1P*`...) |
| `GET /api/qtdc/public/doc/{id}/diagram` | ✅ | quan hệ hai chiều: `documentNamesByType` (ra), `documentNamesBySource` (vào) |
| `GET /api/qtdc/public/doc/{id}/related` | ❌ (500 khi thử) | bản dịch / văn bản gốc liên quan |
| `POST /api/qtdc/public/doc/all` | **[đã kiểm 2026-09-15]** | listing: body `{"pageSize":500,"pageNumber":1,"sortBy":"issueDate","sortDirection":"desc","keyword":"..."}`; mỗi item đã kèm `effStatus`, `effFrom`, `effTo`, `docType`, `agencyName`, `issueDate`, `documentMajors` |
| `/doc/search`, `/docs`, `/doctype`, `/org` | — | 401, token nội bộ, không dùng |
| `/api/qtdc/public/file/{tên}` (PDF gốc) | — | 401 |

Header `Referer: https://vbpl.vn/` và `User-Agent` giống trình duyệt **[đã kiểm 2026-09-15]**:
gọi `/doc/139264` bằng `requests` với UA mặc định, không Referer, vẫn trả 200. WAF không chặn như
khảo sát qua web đã đoán. Client vẫn gửi hai header này: chúng không tốn gì, và WAF có thể được
bật lại bất cứ lúc nào. Nếu sau này gặp 403 hàng loạt thì đây là chỗ xem trước tiên.

`id` là số nguyên (văn bản cũ, trùng ItemID của portal cũ) hoặc UUID (văn bản từ 2024+).
URL trang web: `https://vbpl.vn/van-ban/chi-tiet/{slug}--{id}`, server chỉ đọc phần `--{id}`.

Lỗi 4xx (`invalid.document.entity.not.found`) là vĩnh viễn (văn bản bị gỡ nhưng còn được
trích dẫn), không retry. Chỉ retry lỗi mạng và 5xx. Tốc độ: tuần tự, cách nhau ≥ 0,3 s.

## 3. Cấu trúc JSON `/doc/{id}`

Khóa dưới `data` (đo trên 152668 và 139264): `id`, `docType{id,name,code,parentCode}`,
`docGroup` ("VBQPPL"), `docNum`, `title`, `applicationNote` (văn bản nào sửa/bãi bỏ, dạng chữ),
`issueDate`, `effFrom`, `effTo`, `publicDate`, `effStatus{id,name,code}`, `status`, `lang`,
`agencyName`, `organization{code,name,shortName}`, `isLw`, `documentContent{id,title,content}`.
Theo tài liệu của dự án khác còn có `references[]` (quan hệ chiều ra, có `referenceType`),
`documentFields`, `documentMajors`, `documentIssues`, `hasClauseRelation`,
`isConsolidatedDocument`, `provisionTree` (luôn null), `hasContent` (không đáng tin,
đo độ dài text thật) **[chưa tự kiểm vì WebFetch cắt bớt payload]**.

Ví dụ HTML trong `documentContent.content` của Bộ luật Lao động 2019:

```html
<p id="edbf3bf0-1c8f-11f1-86e6-e13e379a644e" class="MsoNormal prov-chapter" align="center"><strong>Chương I</strong></p>
<p id="3b82dbe0-315c-11f1-a6ce-a95a72d62c0d" class="MsoNormal prov-article"><strong><b>Điều 1. Phạm vi điều chỉnh</b></strong></p>
<p id="4b53bff0-315f-11f1-bbde-f57535264fd8" class="MsoNormal prov-clause">2. Khi người lao động làm việc có liên quan trực tiếp đến bí mật kinh doanh...</p>
```

Cả 5 luật gốc (mục 6) đều có class `prov-article`. Văn bản cũ có thể là HTML thường, bọc bằng
`<div>` thay vì `<p>`, không id: parser phải có đường dự phòng bằng regex "Điều N." và phải
báo cáo văn bản nào đi đường dự phòng.

Cây điều khoản (Phần/Chương/Mục/Điều/Khoản/Điểm, có UUID từng node) lấy được qua Next.js
server action `POST https://vbpl.vn/van-ban/chi-tiet/x--{id}` với header `next-action: <build id>`,
body `["{id}"]`, phản hồi React Flight, cây ở dòng `1:`. Build id đổi mỗi lần vbpl.vn deploy,
lấy lại bằng DevTools. **[chưa tự kiểm]**. Với đề tài này có thể không cần vì HTML đã có class;
cây chỉ hữu ích để kiểm chứng parser.

## 4. Mã trạng thái hiệu lực (`effStatus.code`, `history[].content`)

| Mã | Nghĩa | Ghi chú |
|---|---|---|
| `CHL` | Còn hiệu lực | |
| `HHL` | Hết hiệu lực toàn bộ | |
| `HHL1P`, `HHL1P1..4` | Hết hiệu lực một phần | chữ số cuối chưa rõ nghĩa, chỉ tin tiền tố |
| `TNHL`, `TNHL1P` | Ngưng hiệu lực (một phần) | |
| `CCHL` | Chưa có hiệu lực | |
| `KCPH` | Không còn phù hợp | |
| `DATE_BH`, `DATE_HL`, `DATE_HHL` | mốc ban hành / có hiệu lực / hết hiệu lực | trong `history` |

Bẫy `history`: `createdDate` chỉ là ngày pháp lý khi `createdBy == "Job"`; dòng `Admin` là
thời điểm nhập liệu. `expiryProvisions` (điều nào hết hiệu lực) rỗng ở ~71% văn bản hết hiệu
lực một phần, nên hiệu lực cấp Điều phải suy từ nội dung văn bản sửa đổi (đi theo cạnh 10/1/12).

## 5. Mã quan hệ `referenceType` (bảng đã kiểm chứng tay của graphrag-legal-thesis)

| Mã | Nhãn trên vbpl.vn | Nhóm |
|---|---|---|
| 1 | Văn bản bị bãi bỏ | phả hệ |
| 2 | Văn bản được công bố | trích dẫn mở |
| 3 | Căn cứ ban hành | trích dẫn mở (chiều vào cực lớn, không mở rộng) |
| 4 | Văn bản được dẫn chiếu | trích dẫn mở |
| 5 | Văn bản bị đình chỉ thi hành | phả hệ |
| 6 | Văn bản được đính chính | phả hệ |
| 7 | Văn bản được hợp nhất | phả hệ (văn bản hợp nhất 85% không có text) |
| 8 | Văn bản được hướng dẫn áp dụng | trích dẫn mở |
| 9 | Văn bản được quy định chi tiết, hướng dẫn thi hành | phả hệ |
| 10 | Văn bản được sửa đổi bổ sung | phả hệ |
| 11 | Văn bản bị tạm ngưng hiệu lực | phả hệ |
| 12 | Văn bản được thay thế | phả hệ |
| 14 | Văn bản được giải thích | trích dẫn mở |

Chiều: `references[]` và `documentNamesByType` là chiều ra (văn bản này tác động lên ai);
`documentNamesBySource` là chiều vào (ai tác động lên văn bản này). Với luật gốc, chiều vào mã 9
chính là danh sách nghị định/thông tư hướng dẫn, chiều vào mã 10/12/1 là văn bản sửa đổi/thay
thế/bãi bỏ. Đây là nguồn cho `get_related_documents`.

Gặp mã lạ thì dừng và báo, không gán nhãn mặc định.

## 6. Luật gốc đã xác nhận ID

| ID | Số hiệu | Tên | Hiệu lực từ | effStatus theo gateway |
|---|---|---|---|---|
| 139264 | 45/2019/QH14 | Bộ luật Lao động | 2021-01-01 | HHL1P |
| 175027 | 41/2024/QH15 | Luật Bảo hiểm xã hội | 2025-07-01 | **HHL, effTo 2026-01-01 (nghi sai, mục 7)** |
| 179273 | 74/2025/QH15 | Luật Việc làm | 2026-01-01 | CHL |
| 70811 | 84/2015/QH13 | Luật An toàn, vệ sinh lao động | 2016-07-01 | HHL1P |
| 172553 | 50/2024/QH15 | Luật Công đoàn | 2025-07-01 | HHL1P |
| 152668 | 145/2020/NĐ-CP | NĐ hướng dẫn BLLĐ về điều kiện lao động, quan hệ lao động | 2021-02-01 | HHL1P (bị sửa bởi 35/2022, 10/2024, 129/2025) |
| 152669 | 152/2020/NĐ-CP | NĐ về người lao động nước ngoài | | |

Lưu ý phạm vi: Luật Việc làm 2013 và Luật BHXH 2014 đã bị thay thế; kho phải lấy cả bản cũ lẫn
bản mới để phục vụ nhóm câu hỏi hiệu lực, đúng như đề cương mục 2.1 (iii).

Diagram của Bộ luật Lao động (139264) chiều vào: mã 3 có hơn 380 văn bản lấy BLLĐ làm căn cứ
(không dùng để mở rộng), mã 9 là nghị định/thông tư hướng dẫn, mã 10 có 3 luật sửa đổi
(71/2025, 19/2023, 59/2020). Không có chiều vào mã 1 hay 12, nghĩa là BLLĐ chưa bị thay thế.

Đính chính 01/11 (deviation #67): mã 9 **không đủ** danh sách văn bản hướng dẫn. 145/2020/NĐ-CP, nghị
định hướng dẫn chính của BLLĐ, chỉ có cạnh mã 3 tới BLLĐ; 158/2025/NĐ-CP, 12/2025/TT-BNV (Luật BHXH
41/2024) và 39/2016/NĐ-CP, 44/2016/NĐ-CP (Luật ATVSLĐ) cũng vậy. Tool `get_related_documents`
(`guidance`) nhận thêm cạnh mã 3 khi tên văn bản nguồn là "quy định chi tiết"/"hướng dẫn" và nêu
chính văn bản đích (`tools/resolve.inferred_guidance_edges`); discover vẫn không đi mã 3.

## 7. Lỗi dữ liệu hiệu lực đã bắt gặp

1. **Luật BHXH 41/2024/QH15** bị gateway ghi `effStatus = HHL`, `effTo = 2026-01-01`; history
   có ba dòng Admin ghi hết hiệu lực toàn văn bản ngày 30/03, 01/04 và 02/04/2026. Diagram cũng
   gắn cạnh mã 12 từ **Luật Việc làm 74/2025/QH15** đến Luật BHXH. Đối chiếu Điều 54 Luật 74/2025
   với bản Công báo cho thấy đối tượng hết hiệu lực là **Luật Việc làm 38/2013/QH13 đã được sửa
   đổi theo Luật 41/2024/QH15**, không phải toàn bộ Luật BHXH 41/2024. Bản lược đồ VBPL gán cạnh
   thay thế cho 41/2024 không khớp phạm vi của điều khoản. Pipeline áp dụng ngoại lệ có kiểm soát
   trong `processing/validity_overrides.py`: giữ raw nguyên trạng, khôi phục trạng thái văn bản
   còn hiệu lực và loại riêng cạnh thay thế sai; các dòng Admin sai không trở thành sự kiện hiệu lực.
2. **Bộ luật Lao động 2019**: `history` có hai dòng `HHL` "Toàn bộ văn bản" (Admin, 01/2026 và
   03/2026) và `DATE_HHL 2025-07-01` (Job), rồi một dòng System Scheduler 05/2026 đổi lại trạng
   thái. `effStatus` hiện là HHL1P và diagram không có chiều vào mã 1/12. Tức dữ liệu từng bị
   nhập sai rồi sửa.

Hệ quả thiết kế: `filter_validity` phải kết hợp ba nguồn (effStatus, cạnh chiều vào 1/10/12,
nội dung văn bản tác động) và gắn cờ "mâu thuẫn" khi chúng không khớp, thay vì tin một trường.
Snapshot của kho phải ghi ngày và lưu raw JSON để đối chiếu lại.

## 8. Chiến lược thu thập cho kho lao động (thay cho crawler HTML trong đề cương)

1. Seed: 5 luật gốc ở mục 6 (cộng Luật Việc làm 2013 và Luật BHXH 2014 để có bản cũ).
2. Với mỗi seed, gọi `/diagram`, lấy chiều vào mã 9 (hướng dẫn thi hành) và mã 10/12/1/5/6/11
   (thay đổi hiệu lực). Lặp trên các văn bản mới tìm được cho tới khi hội tụ. Không đi theo mã
   3/4/8/14 và không đi theo chiều vào mã 9 của văn bản không phải luật gốc để tránh nổ phạm vi.
3. Với mỗi id đã gom: `GET /doc/{id}` và `GET /doc/{id}/history`, lưu raw JSON theo id vào
   `data/raw/{id}.json` và `data/raw/{id}.history.json`. Idempotent, resume được.
4. Bổ sung bằng slug sitemap (12 shard trung ương, ~100 URL/shard) với từ khóa
   `lao-dong`, `bao-hiem-xa-hoi`, `viec-lam`, `an-toan-ve-sinh-lao-dong`, `cong-doan`,
   `tien-luong`, `luong-toi-thieu`, `bldtbxh`, `bnv` để đo recall, và bằng `POST /doc/all`
   với `keyword` nếu endpoint này xác nhận dùng được.
5. Lọc thủ công có người duyệt trên danh sách gom được; không lọc tự động theo
   `documentMajors`/`documentFields` vì 56% chưa phân loại và có gán sai.
6. Ưu tiên văn bản hợp nhất khi có text; phần lớn văn bản hợp nhất trên gateway không có text
   nên thường phải dùng bản gốc cộng văn bản sửa đổi.

## 9. Việc phải làm ở nhà trước khi code crawler

Ba việc đầu đã làm xong ngày 2026-09-15 bằng `make gateway-check`, kết quả thô ở
`docs/notes/gateway-check.json`. Tóm tắt: cả bốn endpoint đều trả 200; `POST /doc/all` báo
`total = 49276`; `/doc/139264` trả 347 775 ký tự HTML và 220 đoạn `prov-article`, `provisionTree`
rỗng nên phải tự parse; `/history` và `/diagram` đều có dữ liệu.

- [x] Xác nhận `POST /doc/all` và hai header bắt buộc bằng Python (header hóa ra không bắt buộc,
      xem mục 2).
- [x] Lấy đủ payload `/doc/139264` để xem `references[]`, `documentFields`, `documentMajors`
      (`references[]` của văn bản này rỗng, quan hệ phải lấy từ `/diagram`).
- Thử server action cây điều khoản, ghi lại build id hiện tại (chỉ khi cần).
- [x] Đối chiếu trực tiếp trang Luật BHXH 41/2024 trên vbpl.vn (2026-10-28); kết quả hiện tại ghi dưới đây.

## 10. Nguồn tham khảo

- `cmtri2005/graphrag-legal-thesis` (GitHub): README, `docs/crawling-plan.md`,
  `src/legal_crawler/sources/api_client.py`, `provisions/tree.py`, `graph/diagram.py`,
  `data/reference_type_map.json`, `data/eff_status_map.json`.
- `LeeLin04/scraper_vbpl` (GitHub): bắt API tìm kiếm qua Playwright.
- HF datasets `Monmoonluna/vbpl-vn-legal-corpus` (42k văn bản TW, chunk theo Điều/Khoản, 14 loại
  quan hệ, CC-BY-SA-4.0) và `tmquan/vbpl-vn` (158k văn bản, CC-BY-4.0): dùng để đối chiếu
  hoặc bổ sung, không thay cho việc tự thu thập.
- Báo Dân trí 23/4/2026: ra mắt CSDLQG về pháp luật phiên bản mới, "quản lý chi tiết đến từng
  điều, khoản, điểm".

## 10. `POST /doc/all` không lọc được theo tiêu đề (kiểm 2026-09-24)

- `keyword` bị tách thành từng từ (`tokens` trong kết quả) và tìm cả trong toàn văn: "tuổi nghỉ hưu"
  và "nghỉ hưu tuổi" cùng ra 7.442 văn bản, "135/2020/NĐ-CP" ra 41 văn bản nhắc tới số hiệu đó.
  Kết quả vẫn sắp theo `issueDate`, không theo độ liên quan. Không dùng được để đối chiếu độ phủ.
- Không truyền `keyword` thì `total` = 172.455 (khác 49.521 của lần kiểm 2026-09-15, có thể do bộ
  lọc mặc định đã đổi). `pageSize=500` chạy được, trang 99 vẫn trả đủ 500 item.
- Vì vậy `vbpl/coverage.py` lật hết danh mục rồi lọc tiêu đề ở phía mình.

## 11. Tình trạng live Luật BHXH 41/2024 (kiểm 2026-10-28)

Trang [Luật 41/2024/QH15](https://vbpl.vn/van-ban/chi-tiet/luat-bao-hiem-xa-hoi-so-41-2024-qh15--175027) hiện trả về ngày có hiệu lực `2025-07-01`, tình trạng **Hết hiệu lực một phần (HHL1P)**, không có `effTo`; dữ liệu trang ghi cập nhật `2026-10-15`. Đây khác snapshot cũ trong mục 6/7 ghi `HHL`, `effTo=2026-01-01`, nên kết luận cũ rằng live vbpl đang báo hết hiệu lực toàn bộ từ 2026-01-01 đã lỗi thời. Metadata pipeline hiện `in_force` cũng không khớp trạng thái live `HHL1P`.

Nội dung Điều 140 Luật 41/2024 quy định Luật 58/2014/QH13 (đã sửa đổi) và Nghị quyết 93/2015/QH13 hết hiệu lực từ 01/07/2025; không quy định Luật 41/2024 tự hết hiệu lực. Trong dữ liệu văn bản trả về trên trang không thấy Luật Việc làm 74/2025/QH15 là văn bản thay thế. Bản lưu HTML để kiểm tra trạng thái trang: `.tmp/validity_review/vbpl-175027.html` (ghi nhận bằng mô tả thay cho ảnh chụp màn hình).

## 12. Danh mục theo `publicDate` cho cập nhật tăng dần (kiểm 2026-12-06)

- `POST /doc/all` nhận `sortBy=publicDate` (giảm dần chạy đúng); `createdDate`, `updatedDate` trả
  5xx. Mỗi item có `publicDate` dạng `2026-12-06T10:52:29.897` (phần nghìn giây dài ngắn khác nhau),
  `updatedDate` luôn null.
- `publicDate` là thời điểm đăng **gần nhất**, không phải lần đầu: văn bản cũ được biên tập lại
  cũng nhảy lên đầu (NĐ 151/2018 đăng lại 03/12/2026). Từ 01/10 tới 06/12 có 5.410 lượt (11 trang
  × 500), 3.413 trong số đó ban hành trước 01/09/2026. Nên không cần "issueDate + khoảng dự phòng".
- Trong cửa sổ đó: 848 văn bản quy phạm trung ương (813 chưa có trong kho), 43 văn bản lao động đủ
  điều kiện (19 chưa có trong kho), 36 văn bản trong kho được đăng lại.
- Văn bản bị sửa, bãi bỏ phần lớn **không** được đăng lại: TT 31/2026/TT-BNV bãi bỏ 18 văn bản
  trong kho, chỉ 7 trong số đó có `publicDate` mới. Muốn biết văn bản trong kho nào bị tác động thì
  phải lấy diagram chiều ra (`documentNamesByType`) của văn bản mới đăng.
- Nguồn đã có **mã quan hệ mới chưa kiểm chứng**: mã 17 (chiều ra của Luật Dầu khí 10/2026/QH16 tới
  Luật Thuế tài nguyên 45/2009/QH12) và mã 18 (chiều vào của TT 01/2017/TT-BTC, 42/2021/TT-BTC...
  từ Quyết định của Bộ Tài chính "về việc tiếp tục có hiệu lực" hoặc "công bố" Thông tư). Chưa có
  trong `vocab.py`; cần kiểm nhãn trên giao diện vbpl.vn rồi mới thêm. Hiện không cạnh nào chạm kho.
- Dùng trong `vbpl/updates.py` (`make update-check`, `make update-fetch`, DAG chế độ `incremental`).

