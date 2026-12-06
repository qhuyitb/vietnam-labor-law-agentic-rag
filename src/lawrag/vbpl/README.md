# `vbpl` — nguồn dữ liệu vbpl.vn

Package duy nhất được gọi vbpl.vn. Package khác cần tra nguồn (tool `check_source`) thì gọi hàm ở
đây, không tự gửi request. Mọi thứ dính tới Cơ sở dữ liệu Quốc gia về pháp luật nằm ở đây:
gọi API, hiểu mã của nguồn, quyết định lấy văn bản nào, tải về đĩa.

## Vì sao dùng API chứ không cào HTML

vbpl.vn phiên bản mới (từ 23/4/2026) là ứng dụng Next.js, HTML của trang không chứa nội dung.
Dữ liệu thật nằm ở một gateway JSON công khai, không cần token. Khảo sát đầy đủ:
[docs/notes/vbpl-survey.md](../../../docs/notes/vbpl-survey.md).

## Các module

| Module | Việc | Gọi mạng |
|---|---|---|
| `client.py` | Client gateway: `/doc/{id}`, `/doc/{id}/history`, `/doc/{id}/diagram`, `POST /doc/all`. Kèm lệnh `check` để xác nhận nguồn chưa đổi. | có |
| `vocab.py` | Bảng mã `referenceType` (13 mã) và `effStatus` đóng băng, đã kiểm chứng tay. Gặp mã lạ thì ném `UnknownCodeError`. | không |
| `discover.py` | Đi từ luật gốc theo quan hệ văn bản, gom danh sách văn bản trong phạm vi. | có |
| `crawler.py` | Tải raw JSON cho mọi id đã gom, resume được. | có |
| `coverage.py` | Đối chiếu độ phủ độc lập: lật toàn bộ danh mục `POST /doc/all`, lọc bằng `lawrag.domain`, liệt kê văn bản lao động mà discover chưa gom. Không tải văn bản nào. | có |
| `fingerprint.py` | Vân tay `content_hash` / `meta_hash` / `history_hash` của một payload, bỏ qua trường biến động như `viewCount`. | không |
| `delta.py` | Báo cáo nguồn đã đổi gì kể từ lần crawl trước. Không tải gì, chỉ in lệnh cần chạy. | có |
| `updates.py` | Cập nhật tăng dần: lật `POST /doc/all` theo `publicDate` tới mốc lần trước, tìm văn bản lao động mới (thành seed của discover qua `catalog/updates/`), văn bản trong kho được đăng lại hoặc bị văn bản mới tác động (diagram chiều ra), tải lại phần đó. `--dry-run` chỉ báo cáo. | có |
| `lookup.py` | Tra metadata trên gateway cho `check_source`, không tải văn bản: `find_by_number(ref)` lọc số hiệu khớp chính xác; `find_by_prefix(ref)` lọc theo tiền tố số/năm khi số hiệu thiếu ký hiệu; `find_by_title(ref)` lọc cụm tên không dấu tại máy mình theo thứ tự khớp tên trùng, bắt đầu bằng, rồi chứa, trả tối đa 5 `matches`. Gọi `POST /doc/all` tuần tự qua `GatewayClient`, dừng ở `CHECK_SOURCE_MAX_PAGES` trang. | có |

## Bốn quy tắc đã cài sẵn trong `client.py`

1. **Luôn gửi `Referer: https://vbpl.vn/` và User-Agent giống trình duyệt.** Khảo sát ban đầu
   đoán UA mặc định của `requests` bị tường lửa chặn 403; `make gateway-check` ngày 2026-09-15
   cho thấy gọi trần vẫn ra 200, nên hai header này hiện không bắt buộc. Vẫn giữ vì chúng không
   tốn gì và tường lửa có thể được bật lại bất cứ lúc nào. Đừng gọi `requests` trực tiếp, luôn
   đi qua `GatewayClient`.
2. **Lỗi 4xx là vĩnh viễn**, nghĩa là văn bản đã bị gỡ nhưng văn bản khác còn trích dẫn. Ném
   `DocumentNotFoundError`, không retry. Chỉ retry lỗi mạng và 5xx.
3. **Gọi tuần tự**, cách nhau tối thiểu 0,3 giây. Đây là hạ tầng của Bộ Tư pháp.
4. **Không bao giờ gán nhãn mặc định cho mã lạ.** Một cạnh bị đọc nhầm "bãi bỏ" thành "sửa đổi"
   sẽ làm sai toàn bộ suy luận hiệu lực về sau.

## Chiến lược mở rộng trong `discover.py`

Mở rộng theo **mức liên quan**, không theo loại quan hệ hay độ sâu (deviation #16).

Điểm xuất phát gồm hai nguồn: mọi dòng của `data/testset/document_list.csv`, và (deviation #18)
mọi văn bản quy phạm pháp luật trung ương có tiêu đề lao động trong danh mục toàn bộ của nguồn
(`data/raw/catalog/`, do `make coverage` tải; `origin="catalog"`). Nguồn thứ hai bù cho các văn
bản mà vbpl không ghi quan hệ nào nối tới kho. Chưa có danh mục thì chỉ dùng nguồn thứ nhất. Diagram liệt kê
hàng xóm ở cả hai chiều **kèm tiêu đề**, nên quyết định tải hay không được đưa ra trước khi tải:

| Văn bản | Quyết định |
|---|---|
| Dòng `document_list.csv` có `role` seed, seed-old (luật gốc) | tải và **mở rộng tiếp** |
| Dòng `document_list.csv` có `role` khác (guidance...) | tải, **không** mở rộng |
| Hàng xóm có tiêu đề lao động và không phải văn bản địa phương (`title`, `lawrag.domain`); gốc lấy từ danh mục cũng tính là `title` | tải và **mở rộng tiếp**, qua mọi mã quan hệ trừ mã 7 |
| Tiêu đề không có từ khóa, không phải luật hay văn bản địa phương, **hướng dẫn** (chiều vào mã 9) một văn bản lõi (`guidance`) | tải, **không** mở rộng |
| Như trên nhưng lấy một **luật lao động** làm **căn cứ ban hành** (chiều vào mã 3) (`basis`) | tải, **không** mở rộng; `scope.py` chỉ tự giữ văn bản của Bộ LĐTBXH, còn lại chờ duyệt (`basis_review`) |
| Không liên quan nhưng tác động lên hiệu lực của một văn bản liên quan (chiều vào mã 1/5/6/10/11/12) | tải làm **lá** (`leaf`, `expand=false`), không mở rộng từ nó |
| Còn lại, mã 7 (hợp nhất, phần lớn không có text) | chỉ ghi cạnh |

Nguyên tắc (tài liệu review của nhóm, 2026-09-24): **mở rộng theo vai trò, không theo trạng thái
"có trong danh sách"**. "listed" không phải vai trò, chỉ nghĩa là văn bản đã có trong
`document_list.csv`. Chỉ luật gốc (`role` seed, seed-old) và văn bản có tiêu đề lao động là đầu mối
để đi tiếp; văn bản hướng dẫn, căn cứ, lá hiệu lực chỉ được thêm vào rồi dừng (ADD, STOP). Đo
offline trên diagram đã cache: mở rộng từ văn bản hướng dẫn không thêm được văn bản lao động nào,
chỉ kéo về 31 văn bản ngoài lĩnh vực tình cờ sửa đổi một văn bản hướng dẫn (mục lục ngân sách,
kinh doanh đa cấp, quỹ từ thiện). Văn bản dừng vẫn được gọi diagram, nên cạnh hiệu lực của nó vẫn
có trong `edges.jsonl`.

Văn bản **lõi** (`discover.is_core`): có trong `document_list.csv`, là một luật có tiêu đề lao động,
hoặc tiêu đề nhắc tên một luật lao động (`lawrag.domain.LABOR_LAW_NAME_RE`). Quan hệ mã 9 và mã 3
chỉ xét trên văn bản lõi: NĐ 204/2004 "chế độ tiền lương đối với cán bộ, công chức" có tiêu đề
chứa từ khóa nhưng kéo theo 89 văn bản hướng dẫn về lương công chức, thuế, dự toán xây dựng.
Hai đường này bịt lỗ của cách chỉ xét tiêu đề: NĐ 135/2020 (tuổi nghỉ hưu), TT 11/2013 (công việc
nhẹ cho người dưới 15 tuổi), TT 46/2016/TT-BYT (bệnh cần chữa trị dài ngày) không có từ khóa, và
nguồn nối NĐ 135/2020 với Bộ luật Lao động bằng mã 3 chứ không phải mã 9. Chi tiết:
`docs/notes/discover-audit.md`.

Một văn bản có nhiều cạnh tới kho thì lấy **nhãn mạnh nhất** (`listed` > `title` > `guidance` > `basis` > `leaf`), không theo thứ tự gặp: TT 26/2016/TT-BYT vừa là căn cứ (mã 3) vừa là hướng dẫn (mã 9) của Luật ATVSLĐ, gặp mã 3 trước từng bị gắn `basis` và bị `scope.py` loại. Nâng nhãn chỉ làm văn bản thành đầu mối khi nhãn mới là `title`.

Lặp tới điểm bất động. Cuối lần chạy in `relevant documents referenced but not discovered: N`;
N = 0 nghĩa là mọi văn bản lao động được kho nhắc tới đều đã có trong danh sách. Khi cầu dao
`--max-docs` bật hoặc có diagram tải lỗi tạm thời (mạng, 5xx), dòng này in `unknown`, lệnh in thêm
`diagram failed: N` và trả mã lỗi 1: chạy lại `make discover` (diagram đã cache không tải lại).

Vì sao bỏ cách cũ (mã 9 chỉ trên luật gốc, không đi mã 3/4, đi mã 10/12 ba bậc): lần chạy thật
23/09/2026 cách cũ vừa sót vừa thừa. Sót 577 văn bản lao động mà kho có nhắc tới (NĐ 283/2026 xử
phạt hiện hành, Luật 69/2020 người lao động đi làm việc ở nước ngoài, NĐ 374/2025 bảo hiểm thất
nghiệp...), trong khi 471/598 văn bản tải về là khác lĩnh vực, kéo vào qua các luật sửa nhiều luật.

## Cách chạy

```bash
make gateway-check     # xác nhận gateway chưa đổi -> docs/notes/gateway-check.json
make discover          # gom danh sách -> data/raw/discovered.jsonl, edges.jsonl
make crawl             # tải toàn văn -> data/raw/docs, history, manifest.jsonl
make coverage          # đối chiếu với toàn bộ danh mục nguồn -> data/raw/coverage_gap.jsonl
make delta             # nguồn đã đổi gì từ lần crawl trước; không tải gì
make update-check      # nguồn đăng mới / đăng lại gì từ lần trước; không ghi data/raw
make update-fetch      # tải phần đó; sau đó make discover crawl process knowledge load-db index-sync
```

Dạng đầy đủ và các cờ:

```bash
.venv/bin/python -m lawrag.vbpl.client   check --doc-id 139264 --out docs/notes/gateway-check.json
.venv/bin/python -m lawrag.vbpl.discover --max-depth 8 --max-docs 5000 --seeds data/testset/document_list.csv
.venv/bin/python -m lawrag.vbpl.discover --no-catalog          # chỉ đi theo quan hệ
.venv/bin/python -m lawrag.vbpl.crawler  --limit 20            # thử một lát cắt
.venv/bin/python -m lawrag.vbpl.crawler  --ids 139264 175027   # chỉ vài văn bản
.venv/bin/python -m lawrag.vbpl.crawler  --refresh             # tải đè
.venv/bin/python -m lawrag.vbpl.coverage --offline             # so lại trên danh mục đã tải
.venv/bin/python -m lawrag.vbpl.coverage --refresh             # tải lại toàn bộ danh mục
.venv/bin/python -m lawrag.vbpl.delta    --limit 20            # dò thử 20 văn bản đầu
.venv/bin/python -m lawrag.vbpl.delta    --out docs/notes/delta-2026-09-15.txt
.venv/bin/python -m lawrag.vbpl.delta    --old data/raw/manifest.2026-08-01.jsonl   # offline
.venv/bin/python -m lawrag.vbpl.updates  --dry-run           # chỉ báo cáo
.venv/bin/python -m lawrag.vbpl.updates  --since 2026-10-01    # đặt mốc tay (mặc định: mốc lần trước − 7 ngày)
.venv/bin/python -m lawrag.vbpl.updates  --full                # thêm: tải lại doc, history, diagram cả kho
```

`delta` có hai chế độ. Mặc định là **probe**: đọc `manifest.jsonl` làm mốc rồi gọi lại gateway
cho từng id, dựng manifest mới trong bộ nhớ và so, không ghi gì xuống `data/raw`. Chế độ `--old`
so hai file manifest đã có, hoàn toàn offline.

Probe luôn gọi cả `/doc` lẫn `/history` cho **mọi** văn bản, kể cả văn bản đã hết hiệu lực. Lý do:
văn bản tự hết hiệu lực đúng ngày `effTo` đã ghi sẵn thì toàn văn và metadata không đổi, chỉ thêm
một dòng lịch sử, nên bỏ `/history` là bỏ sót đúng loại thay đổi mà lệnh này sinh ra để bắt. Chiều
ngược lại cũng có thật: Bộ luật Lao động 45/2019 từng bị ghi hết hiệu lực rồi được trả về còn hiệu
lực ngày 2026-05-08, nên văn bản đã hết hiệu lực cũng không được coi là bất biến.

`coverage` kiểm từ phía ngược với discover. Dòng `not discovered: 0` của discover chỉ nói mọi
hàng xóm của kho đều đã được xét; văn bản lao động **không có cạnh nào** nối với kho thì discover
không thấy. `coverage` lật cả danh mục nguồn (khoảng 172 nghìn văn bản, 500 mỗi trang, mỗi trang
một file trong `data/raw/catalog/`, chạy lại được từ chỗ dừng), lọc bằng đúng hàm của discover rồi
so. Không dùng `keyword` của `POST /doc/all`: nó tách từ và tìm cả trong toàn văn, "tuổi nghỉ hưu"
ra 7.442 văn bản. Mỗi dòng `coverage_gap.jsonl` có `linked_from`: rỗng là lỗ của đồ thị nguồn
(thêm id vào `document_list.csv` nếu cần), khác rỗng là có cạnh mà discover vẫn bỏ, phải soi luật.

Delta không tự tải lại bao giờ. Nó in ra lệnh cần chạy để người làm tự quyết, vì tải lại kéo theo
chạy lại parser, chunker và embedding.

`updates` là đường nhanh cho DAG Airflow chế độ `incremental` (vài phút thay vì hơn 25 phút của
`delta`). `publicDate` của nguồn là thời điểm đăng **gần nhất**, nên văn bản cũ được biên tập lại
cũng hiện trong cửa sổ. Văn bản bị sửa, bãi bỏ phần lớn **không** được đăng lại (TT 31/2026/TT-BNV
bãi bỏ 18 văn bản trong kho, chỉ 7 được đăng lại), nên lệnh lấy diagram chiều ra của mọi văn bản
quy phạm trung ương mới đăng để tìm đích trong kho. Mã đổi hiệu lực (1/5/6/10/11/12) thì tải lại
doc + history + diagram của đích; mã khác (hướng dẫn, căn cứ) chỉ tải lại diagram để `discover`
thấy hàng xóm mới. Mỗi lần ghi `data/raw/catalog/updates/<thời điểm>.json` (item của cửa sổ, cặp
(id, publicDate) đã xử lý, mốc mới); `coverage.read_catalog` đọc các file này sau các trang và bỏ
qua file cũ hơn danh mục. Lỗi tạm thời: item đó không được đánh dấu, mốc không vượt qua nó, lệnh
trả mã 1, chạy lại sẽ thử lại. Id lỗi ở 3 lần chạy thì bỏ cuộc: đánh dấu đã xử lý, ghi vào
`report.gave_up` của file cập nhật và in `WARNING ... giving up`, để một văn bản nguồn trả 5xx mãi
không chặn mọi lần sau; văn bản đó cần kiểm tay (hoặc `full_check`).

Mã quan hệ lạ: trên cạnh chạm kho, hoặc ở bất kỳ chiều nào của diagram một văn bản lao động mới
(discover sẽ đi qua nó), thì dừng và nêu id văn bản; trên cạnh khác chỉ in cảnh báo. Gặp dừng thì
kiểm nhãn trên vbpl.vn, thêm vào `vocab.py`, chạy lại.

Bỏ sót đã biết (chỉ `--full` bắt): nguồn đổi trạng thái mà không đăng lại văn bản; quan hệ nguồn
thêm vào một văn bản sau khi nó đã được xử lý; item trượt trang quá khoảng chồng 7 ngày. Lá hiệu
lực chỉ được thêm khi văn bản bị tác động là văn bản `expand=true` trong discover, như `rebuild`.

## Đầu ra

| File | Do lệnh nào sinh | Nội dung |
|---|---|---|
| `data/raw/diagrams/{id}.json` | discover | quan hệ hai chiều, cache lại |
| `data/raw/discovered.jsonl` | discover | mỗi văn bản một dòng: id, tiêu đề, depth, nguồn gốc, mã quan hệ, `relevance`, `expand` |
| `data/raw/edges.jsonl` | discover | mọi cạnh gặp được, kể cả cạnh không mở rộng qua |
| `data/raw/docs/{id}.json` | crawl | payload `/doc/{id}` nguyên vẹn |
| `data/raw/history/{id}.json` | crawl | payload `/doc/{id}/history` nguyên vẹn |
| `data/raw/manifest.jsonl` | crawl | tóm tắt metadata mỗi văn bản, kèm `snapshot_date` và ba vân tay `content_hash`, `meta_hash`, `history_hash` |
| `data/raw/failed_ids.txt` | cả hai | id hỏng vĩnh viễn kèm lý do |
| `data/raw/catalog/page-NNNN.json` | coverage | một trang danh mục `POST /doc/all` nguyên vẹn |
| `data/raw/coverage_gap.jsonl` | coverage | văn bản lao động có trong nguồn mà discover chưa gom, kèm `linked_from` |

Tất cả đều **chỉ ghi thêm hoặc ghi đè chính file đó**, không lệnh nào xóa dữ liệu trong `data/raw`.

## Test

```bash
.venv/bin/pytest tests/vbpl -q
```

Toàn bộ chạy offline bằng một gateway giả (`tests/vbpl/fakes.py`), không chạm mạng.
