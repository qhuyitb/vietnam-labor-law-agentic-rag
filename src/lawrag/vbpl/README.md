# `vbpl` — nguồn dữ liệu vbpl.vn

Package duy nhất được gọi mạng. Mọi thứ dính tới Cơ sở dữ liệu Quốc gia về pháp luật nằm ở đây:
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
| `fingerprint.py` | Vân tay `content_hash` / `meta_hash` / `history_hash` của một payload, bỏ qua trường biến động như `viewCount`. | không |
| `delta.py` | Báo cáo nguồn đã đổi gì kể từ lần crawl trước. Không tải gì, chỉ in lệnh cần chạy. | có |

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

Mở rộng theo **mức liên quan**, không theo loại quan hệ hay độ sâu (deviation #16). Diagram liệt kê
hàng xóm ở cả hai chiều **kèm tiêu đề**, nên quyết định tải hay không được đưa ra trước khi tải:

| Hàng xóm | Quyết định |
|---|---|
| Có trong `document_list.csv`, hoặc tiêu đề lao động và không phải văn bản địa phương (`lawrag.domain`) | tải và **mở rộng tiếp**, qua mọi mã quan hệ trừ mã 7 |
| Không liên quan nhưng tác động lên hiệu lực của một văn bản liên quan (chiều vào mã 1/5/6/10/11/12) | tải làm **lá** (`expand=false`), không mở rộng từ nó |
| Còn lại, mã 7 (hợp nhất, phần lớn không có text) | chỉ ghi cạnh |

Lặp tới điểm bất động. Cuối lần chạy in `relevant documents referenced but not discovered: N`;
N = 0 nghĩa là mọi văn bản lao động được kho nhắc tới đều đã có trong danh sách.

Vì sao bỏ cách cũ (mã 9 chỉ trên luật gốc, không đi mã 3/4, đi mã 10/12 ba bậc): lần chạy thật
23/09/2026 cách cũ vừa sót vừa thừa. Sót 577 văn bản lao động mà kho có nhắc tới (NĐ 283/2026 xử
phạt hiện hành, Luật 69/2020 người lao động đi làm việc ở nước ngoài, NĐ 374/2025 bảo hiểm thất
nghiệp...), trong khi 471/598 văn bản tải về là khác lĩnh vực, kéo vào qua các luật sửa nhiều luật.

## Cách chạy

```bash
make gateway-check     # xác nhận gateway chưa đổi -> docs/notes/gateway-check.json
make discover          # gom danh sách -> data/raw/discovered.jsonl, edges.jsonl
make crawl             # tải toàn văn -> data/raw/docs, history, manifest.jsonl
make delta             # nguồn đã đổi gì từ lần crawl trước; không tải gì
```

Dạng đầy đủ và các cờ:

```bash
.venv/bin/python -m lawrag.vbpl.client   check --doc-id 139264 --out docs/notes/gateway-check.json
.venv/bin/python -m lawrag.vbpl.discover --max-depth 8 --max-docs 3000 --seeds data/testset/document_list.csv
.venv/bin/python -m lawrag.vbpl.crawler  --limit 20            # thử một lát cắt
.venv/bin/python -m lawrag.vbpl.crawler  --ids 139264 175027   # chỉ vài văn bản
.venv/bin/python -m lawrag.vbpl.crawler  --refresh             # tải đè
.venv/bin/python -m lawrag.vbpl.delta    --limit 20            # dò thử 20 văn bản đầu
.venv/bin/python -m lawrag.vbpl.delta    --out docs/notes/delta-2026-09-15.txt
.venv/bin/python -m lawrag.vbpl.delta    --old data/raw/manifest.2026-08-01.jsonl   # offline
```

`delta` có hai chế độ. Mặc định là **probe**: đọc `manifest.jsonl` làm mốc rồi gọi lại gateway
cho từng id, dựng manifest mới trong bộ nhớ và so, không ghi gì xuống `data/raw`. Chế độ `--old`
so hai file manifest đã có, hoàn toàn offline.

Probe luôn gọi cả `/doc` lẫn `/history` cho **mọi** văn bản, kể cả văn bản đã hết hiệu lực. Lý do:
văn bản tự hết hiệu lực đúng ngày `effTo` đã ghi sẵn thì toàn văn và metadata không đổi, chỉ thêm
một dòng lịch sử, nên bỏ `/history` là bỏ sót đúng loại thay đổi mà lệnh này sinh ra để bắt. Chiều
ngược lại cũng có thật: Bộ luật Lao động 45/2019 từng bị ghi hết hiệu lực rồi được trả về còn hiệu
lực ngày 2026-05-08, nên văn bản đã hết hiệu lực cũng không được coi là bất biến.

Delta không tự tải lại bao giờ. Nó in ra lệnh cần chạy để người làm tự quyết, vì tải lại kéo theo
chạy lại parser, chunker và embedding.

## Đầu ra

| File | Do lệnh nào sinh | Nội dung |
|---|---|---|
| `data/raw/diagrams/{id}.json` | discover | quan hệ hai chiều, cache lại |
| `data/raw/discovered.jsonl` | discover | mỗi văn bản một dòng: id, tiêu đề, depth, nguồn gốc, mã quan hệ, `expand` |
| `data/raw/edges.jsonl` | discover | mọi cạnh gặp được, kể cả cạnh không mở rộng qua |
| `data/raw/docs/{id}.json` | crawl | payload `/doc/{id}` nguyên vẹn |
| `data/raw/history/{id}.json` | crawl | payload `/doc/{id}/history` nguyên vẹn |
| `data/raw/manifest.jsonl` | crawl | tóm tắt metadata mỗi văn bản, kèm `snapshot_date` và ba vân tay `content_hash`, `meta_hash`, `history_hash` |
| `data/raw/failed_ids.txt` | cả hai | id hỏng vĩnh viễn kèm lý do |

Tất cả đều **chỉ ghi thêm hoặc ghi đè chính file đó**, không lệnh nào xóa dữ liệu trong `data/raw`.

## Test

```bash
.venv/bin/pytest tests/vbpl -q
```

Toàn bộ chạy offline bằng một gateway giả (`tests/vbpl/fakes.py`), không chạm mạng.
