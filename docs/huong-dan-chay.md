# Hướng dẫn chạy

Tài liệu này đi từ máy trắng tới lúc có kho dữ liệu. Mỗi bước ghi rõ **cần gì** (mạng, docker,
GPU), **chạy lệnh nào**, **sinh ra file gì**, và **kiểm tra thế nào để biết là đúng**.

Tổng quan từng package nằm ở README.md trong chính package đó, xem `src/lawrag/README.md`.

---

## 0. Yêu cầu

| Bước | Cần mạng | Cần Docker | Cần GPU |
|---|---|---|---|
| Cài đặt, lint, test | có (lần đầu) | không | không |
| Thu thập dữ liệu (`discover`, `crawl`) hoặc tải snapshot chung (`data-pull`) | có | không | không |
| Xử lý dữ liệu (`process`) | không | không | không |
| Cơ sở dữ liệu và migration | không | có | không |
| Đánh chỉ mục (`index`, `load-db`, `reindex`) | có (tải mô hình lần đầu) | có (Qdrant) | không (CPU chạy được) |
| Chạy Agent (dev, test), đánh giá, demo | có | có | có (vLLM tự host; API provider chỉ dự phòng ngày demo) |

Python 3.12 trở lên. Máy công ty không có `uv` và `docker` thì vẫn làm được toàn bộ phần xử lý
offline, xem mục 6.

---

## 1. Cài đặt lần đầu

```bash
git clone https://github.com/qhuyitb/vietnam-labor-law-agentic-rag.git
cd vietnam-labor-law-agentic-rag
make setup
```

`make setup` tạo `.venv`, cài package ở chế độ editable kèm nhóm `dev`, và copy `.env.example`
thành `.env` nếu chưa có. Sau đó sửa `.env` theo môi trường của bạn (mục 5).

Phiên bản thư viện được khóa trong `constraints.txt` (`pip install ... -c constraints.txt`); CI cài
cùng file này, nên máy dev và CI chạy đúng một bộ phiên bản. File này được thêm ngày 2026-10-23, sau
khi `qdrant-client` bản mới làm CI đỏ. Máy đã có `.venv` từ trước thì chạy lại
`.venv/bin/pip install -e ".[dev]" -c constraints.txt`. Muốn nâng một gói thì
`.venv/bin/pip install -U <gói>`, chạy `make lint test`, pass thì `make lock` để ghi lại phiên bản
mới vào `constraints.txt` rồi commit file đó. Image Docker cũng ghim tới bản vá (`docker/docker-compose.yml`). `tests/test_pinned_versions.py` (chạy trong `make test` và CI) đỏ khi có image không ghim, dependency thiếu trong `constraints.txt`, hoặc image Qdrant lệch bản phụ với `qdrant-client`: nâng một bên thì phải nâng bên kia.

Kiểm tra:

```bash
make lint test      # ruff + pytest, phải pass hết trước khi làm gì tiếp
```

Các nhóm phụ thuộc chỉ cài khi cần, vì chúng nặng:

```bash
.venv/bin/pip install -e ".[models]"   # sentence-transformers, FlagEmbedding (kéo theo torch)
.venv/bin/pip install -e ".[crawl]"    # playwright, chỉ cần nếu phải lấy cây điều khoản
.venv/bin/pip install -e ".[eval]"     # ragas, datasets
```

---

## 2. Thu thập dữ liệu (GĐ 2)

Chạy theo thứ tự dưới đây. Không lệnh nào xóa dữ liệu trong `data/raw`.

```bash
make gateway-check                                   # một lần, đã chạy 2026-09-15
make coverage                                        # tải danh mục toàn bộ nguồn (~15–20 phút)
SNAPSHOT_DATE=<ngày> make discover                   # phải chạy hết một lượt, "not discovered: 0"
.venv/bin/python -m lawrag.vbpl.crawler --limit 20   # thử 20 văn bản
SNAPSHOT_DATE=<ngày> make crawl                      # rồi tải hết, dừng giữa chừng vẫn resume được
make coverage ARGS=--offline                         # kiểm độ phủ: "not discovered: 0"
make delta                                           # về sau, khi muốn biết nguồn đã đổi gì
```

`SNAPSHOT_DATE` là ngày tải, ghi vào manifest và metadata chunk; không đặt hoặc để trống thì là hôm
nay theo giờ Việt Nam (từ 06/12, như DAG Airflow), nên cập nhật kho không phải sửa `.env`. Snapshot 2026-09-24: discover 2.318 văn bản, độ phủ 0/1.914, crawl lỗi 8 văn bản
do gateway trả HTTP 500 cố định (lỗi phía nguồn, chạy lại vẫn vậy; danh sách ở
`docs/thu-thap-du-lieu-review.md` mục 7).

`crawl` resume được: file `docs/{id}.json` đã có chính là điểm đánh dấu, lần chạy sau chỉ tải
phần còn thiếu. `discover` thì **không**, xem mục 2.2.

### 2.0. Cách nhanh: tải snapshot chung của nhóm từ Hugging Face

Thành viên không cần crawl lại và không cần thuê GPU để đánh chỉ mục. Snapshot của nhóm nằm ở
dataset public
[`qhuyisthebest/vietnam-labor-law-vbpl`](https://huggingface.co/datasets/qhuyisthebest/vietnam-labor-law-vbpl).
Cả nhóm dùng cùng một snapshot thì số liệu đánh giá mới so được với nhau. Không cần token.

| Trong dataset | Tag | Nội dung |
|---|---|---|
| `raw/` | `snapshot-YYYY-MM-DD` | `data/raw` đúng như lúc crawl (khoảng 440 MB, 7.299 file) |
| `qdrant/labor_law-<INDEX_ID>.snapshot` | `index-<INDEX_ID>` | snapshot collection Qdrant đánh chỉ mục từ raw đó với một phiên bản code xử lý; `INDEX_ID` trong Makefile, ví dụ `2026-10-01` (bản đầu, bỏ bảng) và `2026-10-01-v2` (giữ bảng), `2026-10-01-v3` (cùng vector với v2, payload đã sửa hiệu lực cấp Điều), `2026-10-01-v4` (cùng vector, payload thêm văn bản bị thay thế), `2026-10-01-v5` (cùng vector, payload không còn coi Điều chỉ chết một Điểm là chết cả Điều). Từ 2026-10-07 trên HF chỉ còn v5, các bản trước đã xóa (lịch sử đầy đủ trong comment của Makefile). Mỗi snapshot raw mới đánh số index lại từ v1: `2026-12-06-v1` là kho sau lượt DAG `mode=incremental` 06/12, `2026-12-06-v2` là kho sau lượt `rebuild` cùng ngày (bỏ 3 cờ hiệu lực gắn nhầm), dùng cho demo và lượt đo chính 06/12 |

```bash
make data-pull                       # raw + make up + nạp index vào Qdrant, snapshot ghi trong Makefile
make data-pull-raw SNAPSHOT=2026-10-01   # chỉ raw của snapshot gốc; index v12, v13 của snapshot này không còn trên HF
```

`data-pull` gọi lần lượt ba lệnh, chạy riêng từng lệnh cũng được:

- `make data-pull-raw`: tải `raw/` của tag `snapshot-<ngày>` vào `data/raw`. Hugging Face kiểm
  sha256 từng file nên bản tải về giống hệt bản đã đẩy lên. `data/raw` đang có dữ liệu thì lệnh
  dừng, vì raw không bao giờ bị ghi đè: dời thư mục cũ sang chỗ khác rồi chạy lại.
- `make up`: bật Qdrant và PostgreSQL.
- `make index-pull`: tải file snapshot của tag `index-<INDEX_ID>` vào `data/index/` rồi nạp vào
  Qdrant thành collection `labor_law`. Qdrant đã có collection đó thì lệnh dừng và in lệnh xóa,
  không ghi đè ngầm. Cuối lệnh gọi `make index-ensure` tạo payload index còn thiếu (snapshot dựng
  trước khi thêm trường lọc như `superseded_by_doc_id` không có index đó); in
  `payload index tạo thêm: ...` hoặc `không có, đã đủ`.

Mong đợi: `manifest: 2313 văn bản, snapshot 2026-10-01` và `index: 32731 point, green` (tag `index-2026-10-01-v11`). Sau đó
`make metadata-pull` (tiêu đề và tóm tắt máy sinh cho Điều không có tiêu đề, 678 dòng bản 26/10), `make migrate`,
rồi mục 3 (`make process && make knowledge`), rồi mục 3.3 (`make load-db`). Không chạy `make index`. Muốn dựng
đúng kho của snapshot đã tải (ví dụ để so với index trên HF) thì đặt `SNAPSHOT_DATE` trong `.env` trùng
ngày snapshot đó; để trống thì process/knowledge suy hiệu lực theo hôm nay.

Thiếu `metadata-pull` thì `chunks.jsonl` và PostgreSQL không có tiêu đề máy sinh, lệch với payload của index
(khoảng 700 chunk). Máy đã có `data/processed/generated_article_metadata.jsonl` cũ thì `metadata-pull` dừng để
không ghi đè: dời file cũ đi rồi chạy lại. Mong đợi ở `make process`: `metadata Điều do máy sinh đã áp dụng: 664;
cache cũ/không khớp: 0` và `chunks.jsonl` có 32.731 dòng.

**Máy đã chạy Qdrant 1.12 từ trước** (image đổi sang `v1.19.2` ngày 2026-10-23): dữ liệu trong
volume cũ và snapshot `v6` tạo bằng 1.12 không mở thẳng được bằng 1.19 (lỗi `unknown variant on_disk`).
Index chỉ là bản sao của HF, nên xóa volume rồi nạp lại index trên HF (từ `v7` là định dạng 1.19; `v8`
thêm payload hiệu lực đọc từ câu chữ; `v9` đánh chỉ mục lại sau khi sửa chữ bị tách ở #100; `v10` cùng vector với v9, payload thêm ngày hết hiệu lực suy ra cho bộ lọc `as_of`; `v11` thêm vá công thức NĐ 145/2020 và payload hiệu lực sau #135, #137):

```bash
make down
docker volume rm lawrag_qdrant_data      # chỉ xóa index Qdrant; PostgreSQL ở volume khác, giữ nguyên
make up && make index-pull               # tải và nạp index-2026-10-01-v11
```

Mong đợi `index: 32731 point, green` và không còn cảnh báo `qdrant-client ... is incompatible with
server version`. Đã đổi payload sau lần đẩy index gần nhất (ví dụ `make index-payload`) thì chạy lại
bước đó sau `index-pull`. Lần sau nâng bản phụ Qdrant thì đi từng bản một (1.19 → 1.20 → …), mỗi bước
kiểm collection còn `green` đủ point, rồi `make index-push` với `INDEX_ID` mới.

Index trên HF được dựng từ `chunks.jsonl` của đúng snapshot raw đó với code tại thời điểm đánh chỉ
mục. Đổi parser hoặc chunker mà `chunks.jsonl` khác đi thì index cũ không còn khớp: phải đánh chỉ
mục lại (mục 3.2) và đẩy index mới.

Người crawl snapshot mới hoặc đánh chỉ mục lại thì đẩy lên (cần `.venv/bin/hf auth login` bằng
token quyền Write, chạy trong terminal, không dán token vào đâu khác):

```bash
make data-push SNAPSHOT=<ngày crawl>    # sau khi make coverage ARGS=--offline ra 0
make index-push INDEX_ID=<ngày crawl>   # sau khi make index xong và đủ point; đổi code xử lý trên cùng raw thì thêm -v2, -v3…
```

Rồi sửa `SNAPSHOT ?=` trong `Makefile` sang ngày mới để `make data-pull` mặc định lấy bản đó.
`data-push` xóa trên `main` của dataset những file trong `raw/` không còn ở `data/raw`; tag cũ vẫn
giữ nguyên nội dung cũ. Tag đã tồn tại thì lệnh tag báo lỗi, không ghi đè snapshot đã phát hành.
`index-push` xuất snapshot từ Qdrant đang chạy (vài giây), tải về `data/index/`, xóa bản trên
server Qdrant rồi upload.

### 2.1. Xác nhận gateway (đã chạy, chỉ chạy lại khi nghi nguồn đổi)

```bash
make gateway-check
```

Gọi thật vào gateway của vbpl.vn để kiểm chứng những điều ghi trong `docs/notes/vbpl-survey.md`,
ghi kết quả ra `docs/notes/gateway-check.json`. Bước này **không** thuộc pipeline dữ liệu: chạy
một lần là đủ, chạy lại chỉ để chẩn đoán khi `crawl` lỗi hàng loạt và cần biết gateway còn sống
hay không.

Đã chạy ngày 2026-09-15, kết quả thật như bảng dưới. Chạy lại mà lệch cột "đã đo" thì nguồn đã
đổi, phải xem lại parser hoặc client trước khi crawl tiếp.

| Trường | Đã đo 2026-09-15 | Nghĩa là gì |
|---|---|---|
| `without_headers_status` | 200 | Gọi trần không Referer, không UA vẫn được. Header hiện không bắt buộc, client vẫn gửi để phòng tường lửa bật lại |
| `doc.prov_article_count` | 220 | Bằng số Điều của Bộ luật Lao động. Nếu về 0 thì HTML đã đổi, parser phải sửa |
| `doc.content_chars` | 347775 | Toàn văn nằm trong `documentContent.content` |
| `doc.provisionTree_is_null` | true | Nguồn không trả cây điều khoản, cấu trúc phải tự parse |
| `doc.references_len` | 0 | Văn bản này không có `references`, quan hệ chỉ lấy được qua `/diagram` |
| `list_all.total` | 49276 | `POST /doc/all` còn sống. Nếu có `error` thì endpoint listing đã đổi |

### 2.2. Gom danh sách văn bản

```bash
make coverage     # lần đầu: tải danh mục toàn bộ nguồn (mục 2.4), discover dùng làm điểm xuất phát
make discover
```

Log có dòng `catalog seeds: N`: số văn bản quy phạm pháp luật trung ương có tiêu đề lao động trong
danh mục, cũng là điểm xuất phát (deviation #18). Chưa có `data/raw/catalog/` thì in `none` và
discover chỉ đi theo quan hệ.

Đi từ mọi văn bản trong `data/testset/document_list.csv` và trong danh mục, lần theo quan hệ văn bản và chỉ tải
hàng xóm có tiêu đề lao động (trung ương) hoặc có trong danh sách, lặp tới khi không còn văn bản
lao động nào được nhắc tới mà chưa tải. Chiến lược ở `src/lawrag/vbpl/README.md`.

**Phải chạy cho hết trong một lượt.** `discovered.jsonl` và `edges.jsonl` chỉ được ghi ở cuối,
sau khi đã đi hết hàng đợi. Bấm Ctrl-C giữa chừng thì hai file đó không có, không resume được,
lần sau chạy lại từ đầu. Phần không mất là `data/raw/diagrams/`: mỗi văn bản đã lấy diagram thì
lần chạy sau đọc từ cache, không gọi mạng lại, nên chạy lại rẻ hơn lần đầu nhiều.

Sinh ra:

| File | Nội dung |
|---|---|
| `data/raw/diagrams/{id}.json` | quan hệ hai chiều của từng văn bản, cache lại |
| `data/raw/discovered.jsonl` | mỗi văn bản trong phạm vi một dòng, kèm depth và nguồn gốc |
| `data/raw/edges.jsonl` | mọi cạnh quan hệ gặp được, kể cả cạnh không mở rộng qua |
| `data/raw/failed_ids.txt` | id đã bị gỡ khỏi nguồn (lỗi 4xx), không thử lại |

Tùy chọn hay dùng:

```bash
.venv/bin/python -m lawrag.vbpl.discover --max-depth 8 --max-docs 5000
.venv/bin/python -m lawrag.vbpl.discover --no-catalog    # chỉ đi theo quan hệ, không dùng danh mục
```

`--max-docs` là **cầu dao an toàn**, không phải giới hạn phạm vi. Chạm nó thì log có dòng
`circuit breaker`; khi đó tăng lên rồi chạy lại (diagram đã cache nên rẻ).

Dòng quan trọng nhất ở cuối log:

```text
relevant documents referenced but not discovered: 0
```

Phải bằng **0**: mọi văn bản lao động mà kho nhắc tới đều đã được gom. Khác 0 nghĩa là
`--max-depth` đang chặn, tăng lên rồi chạy lại. In `unknown` (kèm `diagram failed: N` hoặc
`circuit breaker`, lệnh trả mã lỗi nên `make` báo Error) nghĩa là chưa kiểm được: chạy lại
`make discover`, diagram đã cache không tải lại.

Kiểm tra:

```bash
wc -l data/raw/discovered.jsonl
.venv/bin/python -c "
import json,collections
rows=[json.loads(l) for l in open('data/raw/discovered.jsonl')]
print('theo depth:', collections.Counter(r['depth'] for r in rows))
print('theo mã quan hệ:', collections.Counter(r['via_code'] for r in rows))
print('mở rộng / lá:', collections.Counter(r.get('expand') for r in rows))
print('lý do lấy:', collections.Counter(r.get('relevance') for r in rows))
"
```

Con số này phải ghi vào `docs/thu-thap-du-lieu-review.md` và cập nhật dòng 6 của
`docs/notes/deviations.md` (đề cương ước lượng "vài chục văn bản").

### 2.3. Tải toàn văn

```bash
.venv/bin/python -m lawrag.vbpl.crawler --limit 20   # thử 20 văn bản trước
make crawl                                           # rồi tải hết
```

Sinh ra `data/raw/docs/{id}.json`, `data/raw/history/{id}.json` và một dòng cho mỗi văn bản
trong `data/raw/manifest.jsonl`.

Tùy chọn: `--ids 139264 175027` để tải đúng vài văn bản, `--refresh` để tải đè,
`--retry-failures` để thử lại các id từng lỗi.

Kiểm tra:

```bash
.venv/bin/python -c "
import json,collections
rows=[json.loads(l) for l in open('data/raw/manifest.jsonl')]
print('tổng:',len(rows))
print('rỗng nội dung:',sum(1 for r in rows if r['content_chars']==0))
print('không có prov-article:',sum(1 for r in rows if r['prov_article_count']==0))
print(collections.Counter(r['docType'] for r in rows))
print(collections.Counter(r['effStatusCode'] for r in rows))
"
```

Văn bản rỗng nội dung là chuyện bình thường với Công văn và Văn bản hợp nhất, nhưng một Luật hay
Nghị định rỗng là dấu hiệu phải xem lại.

### 2.4. Đối chiếu độ phủ với toàn bộ danh mục nguồn

Discover đi theo quan hệ, nên văn bản lao động không có cạnh nào nối với kho sẽ bị sót mà dòng
`not discovered: 0` không báo được. Lệnh này lật cả danh mục vbpl (khoảng 172 nghìn văn bản, 345
trang, chừng 15–20 phút), lọc bằng đúng định nghĩa lĩnh vực của discover rồi so với
`discovered.jsonl`. Chạy sau `make discover`, trước `make index`.

```bash
make coverage
# dạng đầy đủ
.venv/bin/python -m lawrag.vbpl.coverage             # tải trang còn thiếu rồi so
.venv/bin/python -m lawrag.vbpl.coverage --offline   # chỉ so trên danh mục đã tải
```

Đầu ra: `data/raw/catalog/page-NNNN.json` (danh mục thô) và `data/raw/coverage_gap.jsonl`. Log in:

```text
catalog: 172xxx unique ids of 172xxx reported by the source
labor candidates in catalog: <N>
labor candidates not discovered: <K> (linked from corpus: <L>)
```

Chạy lần đầu **trước** `make discover` để tải danh mục; chạy lại `make coverage ARGS=--offline` sau
`make discover` để kiểm: `labor candidates not discovered` phải là **0**.

Kiểm tra:
- Dòng `catalog` thiếu vài id so với `total` là do văn bản mới đăng trong lúc lật trang; chạy
  `--refresh` nếu thiếu nhiều.
- `K` càng nhỏ càng tốt. Đọc `coverage_gap.jsonl`: dòng có `linked_from` rỗng là văn bản không nối
  với kho, lấy thì thêm id vào `data/testset/document_list.csv` rồi `make discover && make crawl`.
  Dòng có `linked_from` là discover có thấy cạnh mà vẫn bỏ, báo lại để soi luật.

### 2.5. Kiểm tra nguồn đã đổi gì (chạy lại định kỳ)

```bash
make delta                                              # dò toàn bộ kho, cần mạng
.venv/bin/python -m lawrag.vbpl.delta --limit 20        # thử một lát cắt trước
.venv/bin/python -m lawrag.vbpl.delta --out docs/notes/delta-2026-09-15.txt
```

Lệnh này **không tải gì**. Nó đọc `data/raw/manifest.jsonl` làm mốc, gọi lại gateway cho từng id,
so ba vân tay và in ra văn bản nào mới, đổi nội dung, đổi metadata, đổi lịch sử hiệu lực, hoặc đã
biến mất khỏi nguồn. Cuối báo cáo là lệnh cần chạy nếu quyết định cập nhật, đại ý:

```bash
.venv/bin/python -m lawrag.vbpl.crawler --refresh --ids <các id đã đổi>
make process
make knowledge
```

Đã crawl sang snapshot mới rồi thì so hai file manifest, không cần mạng:

```bash
cp data/raw/manifest.jsonl data/raw/manifest.2026-09-15.jsonl   # giữ mốc trước khi crawl lại
.venv/bin/python -m lawrag.vbpl.delta --old data/raw/manifest.2026-09-15.jsonl
```

Manifest crawl từ trước khi có vân tay sẽ bị xếp vào mục "chưa có mốc so": crawl lại một lượt để
lập mốc, lần delta sau mới so được.

---

## 3. Xử lý dữ liệu (GĐ 2)

```bash
make process
```

Không gọi mạng. Đọc `data/raw/docs/*.json`, lọc phạm vi kho, làm sạch HTML, tách Điều, Khoản và
phụ lục, rồi chunk. Luật lọc ở `src/lawrag/processing/README.md` mục "Phạm vi kho".

Sinh ra:

| File | Nội dung |
|---|---|
| `data/processed/chunks.jsonl` | mỗi chunk một dòng, dùng cho bước đánh chỉ mục |
| `data/processed/scope.jsonl` | mỗi văn bản trong raw một dòng: giữ hay loại, lý do |
| `data/processed/parser_report.jsonl` | mỗi văn bản một dòng: số Điều, số Khoản, có dùng parser dự phòng không |
| `data/processed/parser_issues.txt` | chỉ những văn bản có cảnh báo, dạng dễ đọc |

Tùy chọn: `--doc-ids 139264`, `--limit 20`, `--max-article-chars 3000`, `--max-depth 2`,
`--all-docs` (bỏ lọc phạm vi). Muốn loại tay thêm văn bản thì ghi id vào
`data/testset/excluded_ids.txt`, mỗi dòng một id.

Mong đợi trên snapshot 01/10/2026, sau đợt sửa P8–P10 ngày 05/10/2026 (trước đó: 33.844 chunk,
143 văn bản có cảnh báo; trước khi giữ bảng: 32.715 chunk):

```text
văn bản xử lý: 2156/2313 (loại: basis_review 100, local 39, not_normative 18)
chunk sinh ra: 32731 -> data/processed/chunks.jsonl, trong đó phụ lục: 2295
dùng parser dự phòng (HTML cũ): 1042
văn bản có cảnh báo: 101 -> data/processed/parser_issues.txt
```

Lệnh này ghi đè toàn bộ đầu ra mỗi lần chạy, vì nó là hàm thuần từ `data/raw`. Đổi logic parse
thì chạy lại, **không phải crawl lại**.

Kiểm tra:

```bash
wc -l data/processed/chunks.jsonl
cat data/processed/parser_issues.txt       # văn bản nào số Điều nhảy cóc, Điều nào không có số
grep '"keep": false' data/processed/scope.jsonl | head   # văn bản bị loại và lý do
grep -c '"rule": "labor_title"' data/processed/scope.jsonl   # giữ nhờ tiêu đề lao động
grep -c '"rule": "relation"' data/processed/scope.jsonl      # giữ nhờ quan hệ hướng dẫn/căn cứ
grep '"basis_review"' data/processed/scope.jsonl             # chờ người duyệt, giữ thì thêm vào document_list.csv
```

Sau đó mở tay 5 văn bản mẫu (1 luật, 2 nghị định, 2 thông tư) đối chiếu với trang gốc trên
vbpl.vn, ghi lỗi vào `docs/notes/parser-issues.md`.

**Thống kê kho** (chạy sau `make process`):

```bash
make corpus-stats
```

Chỉ đọc `data/processed/chunks.jsonl`, `data/processed/scope.jsonl` và đếm file trong
`data/raw/docs`, rồi ghi `docs/notes/corpus-stats.md`: phễu văn bản (đã tải, giữ theo phạm vi, có
chunk), văn bản theo loại và thập kỷ, số Điều và chunk, độ dài chunk (ký tự và token ước lượng, 3
ký tự một token), tỷ lệ chunk có tiêu đề do máy sinh, tỷ lệ theo hiệu lực. Kiểm tra: dòng
"Có chunk trong kho" khớp số văn bản trong `parser_report.jsonl`, và "Số chunk" bằng
`wc -l data/processed/chunks.jsonl`. Kết quả tất định, nên chạy lại không làm file đổi nếu dữ liệu
không đổi.

### 3.1. Dựng bảng tra cứu

```bash
make knowledge
```

Cũng không gọi mạng. Đọc `data/raw` và `edges.jsonl`, sinh ba bảng mà Agent sẽ dùng:

| File | Phục vụ |
|---|---|
| `data/processed/relations.jsonl` | tool `get_related_documents` |
| `data/processed/article_status.jsonl` | node `filter_validity`, tool `get_document_status` |
| `data/processed/definitions.jsonl` | tool `lookup_definition` |
| `data/processed/validity_conflicts.txt` | danh sách văn bản có dữ liệu hiệu lực mâu thuẫn |

Kiểm tra:

```bash
wc -l data/processed/relations.jsonl data/processed/definitions.jsonl
cat data/processed/validity_conflicts.txt
```

File mâu thuẫn **không phải lỗi hệ thống**, nó là danh sách chờ người đọc. Mỗi dòng gồm id, số
hiệu, mã hiệu lực và lý do. Ca đã biết: Luật Bảo hiểm xã hội 41/2024 bị nguồn ghi hết hiệu lực
toàn bộ chỉ sáu tháng sau khi có hiệu lực.

### 3.2. Đánh chỉ mục vào Qdrant

```bash
.venv/bin/pip install -e ".[models]"   # một lần, kéo theo torch và FlagEmbedding
make up                                # Qdrant phải đang chạy (mục 4)
make index
```

Đọc `data/processed/chunks.jsonl`, embedding từng lô bằng BGE-M3 (CPU, mặc định 32 chunk một
lô) rồi upsert vào collection `QDRANT_COLLECTION`. Lần đầu tải trọng số BGE-M3 (~2,2 GB) về cache
Hugging Face, những lần sau không tải lại. Chạy lại là upsert theo `chunk_id`, không sinh bản
trùng; muốn xóa sạch rồi nạp lại thì thêm `--recreate`. Chạy thử trước bằng
`.venv/bin/python -m lawrag.processing.indexer --limit 50`.

Mong đợi in ra:

```text
collection 'labor_law': vừa tạo
  đã nạp 500 chunk
  ...
chunk đã nạp: <N> <- data/processed/chunks.jsonl
point trong collection 'labor_law': <N>
```

Hai số cuối phải bằng nhau và bằng số dòng trong `data/processed/chunks.jsonl` (snapshot
01/10/2026, sau đợt sửa 05/10/2026: 32.731). Nếu collection
còn point của lần nạp trước (ví dụ kho chưa lọc) thì số point lớn hơn: chạy lại với `--recreate`.
Dừng giữa chừng thì chạy lại với `--resume`, chunk đã có trong collection được bỏ qua. Kiểm tra thêm bằng
giao diện Qdrant tại `http://localhost:6333/dashboard`, collection phải có hai vector `dense`
(1024 chiều) và `sparse`. Thời gian trên CPU: ghi lại số đo thật vào
`docs/notes/retrieval-results.md` khi chạy lần đầu.

Embedding đọc `EMBEDDING_MAX_LENGTH` (mặc định 8192, dòng `nạp … tối đa 8192 token…` khi chạy).
Đừng hạ về 512: FlagEmbedding mặc định cắt ở 512 token, làm 18,5% chunk mất phần cuối mà không báo
(index trước 05/10/2026 bị lỗi này). Bên embedding câu hỏi đọc cùng biến nên vector hai bên khớp.

**Chỉ đổi metadata thì không cần embedding lại.** Khi sửa code xử lý mà chữ đem đi embedding
(`context_string` + `text`) không đổi, ví dụ sửa hiệu lực cấp Điều, chạy:

```bash
make process && make knowledge && make load-db
make index-payload        # ghi lại payload Qdrant, giữ vector, chạy CPU vài phút
```

Có văn bản mới hoặc vài văn bản đổi chữ (sau `make crawl` lần mới) thì dùng `make index-sync` thay
cho `index-payload`: chỉ embedding phần chênh lệch trên CPU, xóa point thừa, rồi ghi lại payload.
Kiểm tra: dòng `chênh lệch: N chunk mới, M chunk đổi chữ, K point thừa` khớp với thay đổi mong đợi,
và số point trong Qdrant bằng số dòng `chunks.jsonl`. Quá 2.000 chunk (`ARGS="--max-embed N"` để
đổi ngưỡng) thì lệnh dừng mà không ghi gì, dùng `make index` trên GPU.

Đổi ngày 2026-10-23 (hiệu lực đọc từ câu chữ và cảnh báo B, C, deviation #50) thêm cột
`documents.validity_hint`, nên chạy theo thứ tự: `make migrate` → `make process` (in thêm dòng `quan
hệ đọc từ câu chữ: 546 (...)`, `văn bản có cảnh báo hiệu lực (B, C): 223`, và `văn bản bị thay thế ...:
126` thay cho 63) → `make knowledge && make load-db` → `make index-payload`. Code mới phải được cài
trước `make index-payload`: payload có trường `validity_hint` mà code cũ không đọc được. Soát tay
`data/processed/text_relations.jsonl` (cột `evidence` là câu gốc) và `validity_hints.jsonl`; kiểm
`psql -U lawrag -c "SELECT doc_num, superseded_by_doc_id, validity_hint FROM documents WHERE doc_num IN
('90/2019/NĐ-CP','122/2015/NĐ-CP','19/2014/TT-BLĐTBXH','7/LĐTBXH-TT');"`: ba văn bản đầu có
`superseded_by_doc_id`, văn bản cuối có `validity_hint`.

Đổi ngày 2026-10-27 (ngày hết hiệu lực suy ra và hai rào cho cạnh thay thế, deviation #63) thêm cột
`documents.eff_to_inferred`, `documents.eff_to_inferred_by` (và `documents.replaced_directly_by_doc_id`
cho tool `get_related_documents`, branch `fix/related-direct-replacer`), chạy cùng thứ tự: `make migrate` →
`make process` (in thêm dòng `văn bản đã chết suy được ngày hết hiệu lực: 128 (...)`, dòng `văn bản bị
thay thế ...` còn 120, `quan hệ đọc từ câu chữ: 544 (...)`) → `make knowledge && make load-db` →
`make index-payload`. Kiểm `psql -U lawrag -c "SELECT doc_num, eff_to, eff_to_inferred,
superseded_by_doc_id FROM documents WHERE doc_num IN ('122/2015/NĐ-CP','90/2019/NĐ-CP','102/NQ-CP',
'111/2022/NĐ-CP');"`: hai văn bản đầu có `eff_to` rỗng và `eff_to_inferred` là 2017-01-01 và
2022-07-01; hai văn bản sau không còn `superseded_by_doc_id`. Index `index-2026-10-01-v10` trên HF đã có
payload này (chạy 2026-10-27), máy mới chỉ cần `make index-pull` rồi các bước trên trừ `index-payload`.

Đổi ngày 2026-10-27 (tên văn bản ngoài kho cho `get_related_documents`) thêm bảng `external_documents`:
`make migrate` → `make knowledge && make load-db`, không đụng Qdrant. `make knowledge` in thêm `văn bản
ngoài kho có tên: 15070 -> external_documents.jsonl`, `make load-db` in `external_documents: 15070`. Kiểm
`psql -U lawrag -c "SELECT doc_num, name FROM external_documents WHERE doc_id = '176817';"` ra
`41/2025/QĐ-UBND`.

Lệnh kiểm trước khi ghi: mọi chunk phải có sẵn point, `embedding_text` trùng từng ký tự với bản
đã nạp, và số point bằng số chunk. Lệch thì dừng với dòng `thiếu … point, … chunk đổi chữ
embedding, thừa … point`, không ghi gì; khi đó phải chạy `make index` (GPU). Chạy đúng thì in
`đã ghi lại payload cho 32729 point, vector giữ nguyên`.

**Chạy trên GPU thuê** (deviation #13, #19). Runbook gộp và phần sự cố nằm ở `docs/notes/gpu-setup.md`. CPU đo được khoảng 1 chunk/giây (50 chunk mất 51 s),
32.715 chunk mất hơn 9 giờ, nên bước này lên GPU. Embedding câu hỏi lúc chạy Agent và reranker vẫn ở
CPU. Qdrant vẫn ở máy cá nhân, máy thuê ghi vào qua SSH tunnel ngược, nên không phải chép chỉ mục về.
Đã chạy 2026-10-01 trên Vast.ai, RTX 3090 24 GB, khoảng 13 phút embedding (số liệu ở
`docs/notes/retrieval-results.md`). Chạy lại 2026-10-05 với `EMBEDDING_MAX_LENGTH=8192` (bản cũ bị cắt
512 token): 32.731 chunk, 18 phút 51 giây, `--batch-size 32`; chuỗi dài hơn nên chậm hơn lần đầu.

Ba điều phải có trước khi thuê:

- **Mạng cho phép SSH ở cổng lạ.** Vast cấp SSH ở cổng cao (13156, 33080...). Mạng công ty thường
  chỉ cho SSH qua cổng 22: kết nối vào được nhưng treo ở `Connection timed out during banner exchange`
  với mọi máy, kể cả qua proxy của Vast. Thử nhanh: `ssh -T -p 443 git@ssh.github.com` cũng treo là
  mạng đang chặn. Dùng mạng nhà hoặc phát 4G (cả buổi tốn khoảng 0,3 GB nếu bật nén `-C`).
- **Qdrant cho mở đủ file.** `docker/docker-compose.yml` đặt `ulimits.nofile` 65535 cho Qdrant;
  mặc định 1024 của Docker làm upsert vỡ `Too many open files` ở khoảng 16 nghìn point. Đổi
  compose thì `make up` để tạo lại container (dữ liệu trong volume giữ nguyên).
- **Code trên `main` khớp với file chunk.** Máy thuê `git clone` từ GitHub; `schemas.py` kiểm tra
  metadata chunk chặt (`extra="forbid"`), code cũ hơn file chunk báo lỗi ngay chunk đầu.

Chọn máy trên Vast: template **NVIDIA CUDA**, chế độ **SSH**, disk 40 GB; 1 GPU từ 16 GB VRAM
(24 GB dùng `--batch-size 32`, 16 GB dùng `16`); Max CUDA ≥ 12.8; reliability ≥ 99,9%; mạng
download ≥ 200 Mbps, upload ≥ 100 Mbps; CPU x86 (bỏ máy Grace/GH200); ưu tiên máy gần Việt Nam vì
mỗi lô upsert đi qua tunnel. Dùng dòng **Direct SSH** của máy (`ssh -p <cổng> root@<ip> ...`).

```bash
# Máy cá nhân
make up                                    # Qdrant ở máy cá nhân phải đang chạy
wc -l data/processed/chunks.jsonl          # 32731 (snapshot 01/10/2026, code từ 05/10/2026)
ssh -o ConnectTimeout=20 -p <cổng> root@<ip> exit      # thử trước; hỏi yes/no là thông
scp -C -P <cổng> data/processed/chunks.jsonl root@<ip>:/root/chunks.jsonl
ssh -C -p <cổng> -R 6333:localhost:6333 root@<ip>

# Trên máy thuê, trong phiên ssh vừa mở
nvidia-smi                                 # thấy tên card
curl -s localhost:6333/collections         # thấy "labor_law": tunnel đã thông
command -v uv || { curl -LsSf https://astral.sh/uv/install.sh | sh && source $HOME/.local/bin/env; }
git clone https://github.com/qhuyitb/vietnam-labor-law-agentic-rag.git && cd vietnam-labor-law-agentic-rag
uv venv --python 3.12 .venv                # máy thuê không chắc có Python 3.12
uv pip install --python .venv/bin/python -e ".[models]"
.venv/bin/python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
time EMBEDDING_DEVICE=cuda QDRANT_URL=http://localhost:6333 \
  .venv/bin/python -m lawrag.processing.indexer --chunks /root/chunks.jsonl --recreate --batch-size 32

# Đứt giữa chừng (ssh rớt, Qdrant lỗi): ssh lại (vẫn -R 6333:...) rồi chạy tiếp, KHÔNG --recreate
time EMBEDDING_DEVICE=cuda QDRANT_URL=http://localhost:6333 \
  .venv/bin/python -m lawrag.processing.indexer --chunks /root/chunks.jsonl --resume --batch-size 32
```

Mỗi lô upsert đi qua tunnel về máy cá nhân. Mạng yếu (phát 5G) có thể làm một request quá hạn:
indexer chờ tối đa `QDRANT_TIMEOUT_S` giây (mặc định 60) và thử lại 3 lần, chờ 5/10/15 s, rồi mới
dừng. Lần 2026-10-22 trên 5G, bản cũ dùng timeout mặc định vài giây của qdrant-client và dừng ở
7.328 chunk với `ResponseHandlingException: timed out`; khi đó đặt cao hơn, ví dụ
`QDRANT_TIMEOUT_S=120`, rồi chạy tiếp bằng `--resume`.

Ở chế độ `--resume`, phần chunk đã có được bỏ qua mà không in gì, nên màn hình có thể im lặng một
lúc; theo dõi số point tăng ở máy cá nhân bằng
`curl -s localhost:6333/collections/labor_law`. Cảnh báo `Qdrant client version ... is incompatible
with server version 1.12.4` không làm hỏng việc ghi. Kiểm tra xong ở máy cá nhân: số point bằng
32.731, trạng thái `green`. Xong thì **Destroy** máy ngay (Stop vẫn bị tính tiền ổ đĩa).

### 3.3. Nạp kho tri thức vào PostgreSQL

```bash
make up && make migrate                # PostgreSQL phải đang chạy và đã có 19 bảng (mục 4)
make load-db
```

Không cần mô hình, chạy vài giây. Đọc `data/raw`, dựng lại bằng đúng các hàm của `make process`
và `make knowledge`, rồi thay toàn
bộ bảy bảng `documents`, `articles`, `clauses`, `doc_relations`, `external_documents`, `article_status`, `definitions`
trong một transaction; bảng `snapshots` chỉ thêm hoặc cập nhật. Ba bảng vận hành (`sessions`,
`query_logs`, `escalations`) không bị đụng tới. Chỉ nạp văn bản trong phạm vi kho, cùng bộ lọc
với `make process` (`--all-docs` để tắt). `article_id` có dạng `{doc_id}:{số Điều}`, trùng
`chunk_id` trong Qdrant, nên từ kết quả truy xuất tra thẳng sang bảng được.

Mong đợi in ra:

```text
snapshots: <số ngày snapshot>
documents: <số văn bản trong phạm vi, 127 trên snapshot 23/09/2026>
articles: <số Điều>
clauses: <số Khoản>
doc_relations: <bằng số dòng relations.jsonl>
external_documents: <bằng số dòng external_documents.jsonl>
article_status: <bằng số dòng article_status.jsonl>
definitions: <bằng số dòng definitions.jsonl>
văn bản có mâu thuẫn hiệu lực: <bằng số văn bản trong validity_conflicts.txt>
```

Số Điều hoặc số Khoản lặp (luật sửa đổi trích lại nhiều Điều) không bị bỏ: khóa được thêm hậu tố
`@<thứ tự>` giống hệt `chunk_id`. Chưa `make migrate` thì lệnh dừng và nhắc chạy. Mỗi khi có migration
mới (ví dụ cột `documents.superseded_by_doc_id` ngày 2026-10-07) chạy `make migrate` rồi `make load-db`
lại để điền cột.
Kiểm tra bằng psql:

```bash
docker compose -f docker/docker-compose.yml exec postgres \
  psql -U lawrag -c "SELECT doc_num, eff_status_code, validity_conflict, superseded_by_doc_id FROM documents ORDER BY doc_num;"
```

Sau một lần `make crawl` chỉ đổi vài văn bản (xem `make delta`), nạp lại riêng chúng:

```bash
.venv/bin/python -m lawrag.processing.loader --doc-ids 139264 175027
```

Lệnh in thêm `nạp một phần: <n> văn bản, doc_relations và external_documents giữ nguyên`; id nào không còn file trong
`data/raw/docs` thì bị xóa khỏi bảng và được liệt kê. Các số in ra vẫn là số dòng của cả kho.
Cạnh quan hệ (`edges.jsonl`) đổi thì phải chạy `make load-db` không cờ.

Một giá trị dài hơn cột (ví dụ số hiệu quá 120 ký tự) làm lệnh dừng và chỉ ra đúng bảng, cột,
văn bản; không có gì được ghi.

### 3.4. Chạy lại toàn bộ từ `data/raw`

```bash
make reindex     # = process -> knowledge -> index --recreate -> load-db
```

Dùng khi đổi logic parser/chunker hoặc sau một lần `make crawl` mới. Cần cả Qdrant lẫn PostgreSQL
đang chạy. Không crawl lại, không đụng `data/raw`. Kiểm tra: số point trong Qdrant bằng số dòng
`chunks.jsonl`, và các số của `load-db` khớp như mục 3.3.

**Chạy cả pipeline bằng Airflow** (deviation #26, #80). DAG `lawrag_data_pipeline`
(`dags/lawrag_data_pipeline.py`) gọi lại đúng các lệnh `make` trên, mỗi task một lệnh:
`catalog_refresh → update → discover → crawl → process → knowledge → migrate → load-db → index-sync
→ validity-roll`.
Hai task đầu chỉ chạy theo tham số Trigger `mode` (deviation #93), ở mode khác thì skip:

| `mode` | Hỏi nguồn | Thời gian (đo 06/12) |
|---|---|---|
| `rebuild` (mặc định) | không: dựng lại kho từ `data/raw` đã có; discover dùng diagram đã cache, crawl bỏ qua văn bản đã có raw, nên **không** thấy văn bản mới ban hành | ~7 phút cả DAG |
| `incremental` | `update` = `make update-fetch`: lật danh mục theo `publicDate` tới mốc lần trước, tải văn bản trong kho bị đăng lại hoặc bị văn bản mới sửa/bãi bỏ; văn bản lao động mới thành seed của discover | lần đầu sau snapshot 01/10 (2 tháng tồn): `update-check` 4 phút 41 giây; lần sau ngắn hơn |
| `full_check` | `catalog_refresh` = `make coverage ARGS=--refresh` (tải lại cả danh mục, ~350 trang) rồi `update` = `make update-fetch ARGS=--full` (tải lại thêm doc, history, diagram cả kho) | ~7 nghìn request, 35–60 phút |

Xem trước kho sẽ đổi gì mà không ghi `data/raw`: `make update-check` (in số văn bản lao động mới,
văn bản trong kho đăng lại, văn bản bị tác động theo mã quan hệ, số sẽ tải lại). Chi tiết cách làm
và bỏ sót đã biết ở `src/lawrag/vbpl/README.md`. Bước cuối
`index-sync` (deviation #92) so `chunks.jsonl` với Qdrant: chỉ embedding trên CPU các chunk mới hoặc
đổi chữ (~30 chunk/phút), xóa point không còn trong `chunks.jsonl`, rồi ghi lại payload; lượt chỉ
đổi metadata thì không nạp mô hình. Quá 2.000 chunk phải embedding (thường do đổi parser/chunker)
thì task dừng mà không ghi gì; khi đó chạy `make index` trên GPU thuê như mục 3.2 (cả kho trên CPU
mất hơn 9 giờ) rồi Clear task `index_sync`. Airflow chỉ bật khi chạy pipeline, ăn khoảng 1 GB RAM,
thêm 2–3 GB khi `index-sync` nạp BGE-M3; trọng số lấy từ cache Hugging Face của máy
(`HF_CACHE_DIR`, mặc định `~/.cache/huggingface`), không tải lại.

Task cuối `validity-roll` (deviation #94) sửa nhãn hiệu lực cấp văn bản theo ngày thật (giờ Việt
Nam): văn bản đã tới `eff_from` mà nguồn còn ghi "chưa có hiệu lực" thành `in_force`, văn bản đã tới
`eff_to` thành `expired_total`, ở cả PostgreSQL (`documents.eff_effect`, `eff_status_name`; giữ
`eff_status_code` gốc) lẫn payload Qdrant. Chạy sau `index-sync` vì bước đó ghi lại nhãn gốc. API cũng
tự roll lúc khởi động và 00:01 mỗi ngày (`VALIDITY_ROLL_ENABLED=true`), nên nhãn đúng ngày cả khi lâu
không chạy DAG. Chỉ cấp văn bản; hiệu lực cấp Điều và cờ suy từ văn bản khác vẫn theo lần chạy DAG.

```bash
make validity-roll ARGS=--dry-run                      # in văn bản sẽ đổi nhãn hôm nay, không ghi
make validity-roll ARGS="--dry-run --today 2026-12-20" # thử một ngày khác (không chạy thật ngày tương lai)
make validity-roll                                     # ghi PostgreSQL + Qdrant
```

Đầu ra: dòng tổng (số văn bản có nhãn khác nhãn gốc, số vừa đổi ở PostgreSQL), số theo từng chiều đổi
(`not_yet_in_force -> in_force`...) và tối đa 20 số hiệu. Kiểm: chạy lại ngay phải in `đã đổi 0`; đo trên
kho cố định thì đặt `VALIDITY_ROLL_ENABLED=false` cho API chạy chung kho đó. Lượt 06/12 trên kho
2026-12-06-v1: hôm nay 0 văn bản; `--today 2026-12-20` ra 6 (177/2026/TT-BQP, 158/2026/TT-BTC,
166/2026/TT-BTC thành còn hiệu lực; 68/2016/TT-BTC, 70/2008/TTLT-BTC-BTNMT, 136/2020/TT-BQP hết hiệu lực).

```bash
make metadata-pull        # một lần, trước process (tiêu đề Điều máy sinh, mục 2.0)
make airflow-up           # build image lần đầu vài phút; tạo database `airflow` trong PostgreSQL nếu chưa có
# mở http://localhost:8080 (không đăng nhập, chỉ nghe ở 127.0.0.1), DAG lawrag_data_pipeline,
# Trigger, chọn mode (rebuild | incremental | full_check), điền snapshot_date (YYYY-MM-DD)
# hoặc để trống = ngày bắt đầu lượt chạy (giờ Việt Nam). Ngày này gắn cho mọi task: bước thu thập
# ghi vào manifest, process/knowledge lấy làm "hôm nay" khi suy hiệu lực; SNAPSHOT_DATE trong .env
# chỉ dùng khi chạy make tay (để trống = hôm nay giờ Việt Nam). Nhãn hiệu lực cấp văn bản tự roll theo ngày (task validity_roll và API);
# phần còn lại (cấp Điều, văn bản mới) chỉ đúng tới lần chạy gần nhất, nên vẫn chạy DAG trước buổi demo
make airflow-down         # xong thì tắt; lịch sử lần chạy vẫn nằm trong database `airflow`
```

Image `lawrag-airflow` (`docker/Dockerfile.airflow`) cài lawrag vào venv riêng, tách khỏi phụ thuộc
của Airflow; repo được bind-mount vào `/opt/lawrag`, nên task đọc ghi đúng `data/` của máy và chạy
code đang có trong checkout, sửa code không phải build lại (đổi phụ thuộc trong `pyproject.toml`
thì `make airflow-up` tự build lại). Trong container, Qdrant và PostgreSQL gọi theo tên service
(compose ghi đè `QDRANT_URL`, `POSTGRES_DSN` của `.env`). Task lỗi thì sửa nguyên nhân rồi Clear
đúng task đó trên giao diện: mọi bước đều chạy lại được (crawl resume, các bước sau ghi đè).

Đổi sang code có Dockerfile hoặc DAG mới (ví dụ từ bản dừng ở `index-payload` lên bản `index-sync`,
deviation #92) thì hủy container và image cũ trước rồi bật lại; lịch sử chạy trong database `airflow`
vẫn giữ:

```bash
make airflow-down                                  # dừng và xóa container cũ
docker image rm lawrag-airflow:3.3.2               # xóa image cũ (lỗi "No such image" thì bỏ qua)
docker image prune -f                              # dọn layer mồ côi của các lần build trước
make airflow-up                                    # build image mới rồi bật
docker compose -f docker/docker-compose.yml exec airflow airflow dags list-import-errors   # "No data found"
```

Trên giao diện, DAG `lawrag_data_pipeline` phải có task cuối là `index_sync`.

Kiểm DAG nạp được (khi container đang chạy):

```bash
docker compose -f docker/docker-compose.yml exec airflow airflow dags list-import-errors   # "No data found"
docker compose -f docker/docker-compose.yml exec airflow airflow tasks test lawrag_data_pipeline migrate
docker compose -f docker/docker-compose.yml exec airflow airflow tasks test lawrag_data_pipeline update 2026-12-06
# mode mặc định rebuild: log có "skipped in mode rebuild", "Skipping task."
```

Kiểm một lượt `incremental` đã đúng: log task `update` có dòng `listing: ... documents` và
`0 documents failed`; có thêm file mới trong `data/raw/catalog/updates/`; log `discover` có
`relevant documents referenced but not discovered: 0`; log `crawl` có `fetched` bằng số văn bản mới.
Chạy `make update-check` ngay sau đó phải báo `0 checked now` với mọi item đã xử lý (chỉ còn
khoảng chồng 7 ngày, không tải lại gì).

### 3.5. Chạy thử truy xuất (GĐ 3)

```bash
.venv/bin/pip install -e ".[models]"   # nếu chưa có
make up                                # Qdrant đã có index 32.731 point (mục 3.2 hoặc make index-pull)
make search Q="làm thêm giờ vào ban đêm được trả lương thế nào"
```

Chạy `Retriever` thật: BGE-M3 embedding câu hỏi (dense + sparse), tìm hai nhánh trên Qdrant, gộp
RRF, rerank bằng bge-reranker-v2-m3, tất cả trên CPU. Reranker chạy trong tiến trình, xếp các
cặp (câu hỏi, chunk) theo độ dài rồi chấm từng cặp; trên CPU mất khoảng 40 giây mỗi câu. Backend
`RERANKER_BACKEND=tei` (service Text Embeddings Inference) để dành cho GPU: bản CPU của TEI bị hết
RAM với mô hình này trên máy 15 GB (deviation #30). Khi bật `tei` ở đâu thì chạy trước
`make rerank-check` (so điểm hai backend trên ứng viên thật, phải in `KHỚP`). Lần đầu tải reranker (~2,3 GB). Mặc định chỉ
lấy điều khoản còn hiệu lực; câu hỏi về hiệu lực theo thời điểm thêm `ARGS="--validity all"`.
`ARGS="--mode no-rerank"` hoặc `--mode semantic` để so với cấu hình không rerank và chỉ dense.
Mỗi chunk chỉ in 160 ký tự đầu kèm độ dài thật `[N ký tự]`; muốn đọc nguyên văn chunk kèm
`chunk_id` thì thêm `ARGS=--full`.

Mong đợi: dòng `nạp mô hình: …s`, rồi với mỗi câu một dòng thời gian từng chặng và danh sách
chunk có số hiệu, Điều/Khoản, trạng thái hiệu lực. Kiểm tra bằng mắt rằng chunk đầu đúng điều luật
(ví dụ câu làm thêm giờ ban đêm phải ra Điều 98 Bộ luật Lao động 45/2019/QH14). Ghi thời gian
embedding và rerank trên CPU vào `docs/notes/retrieval-results.md`.

### 3.6. Đo truy xuất trên bộ kiểm thử (GĐ 3)

```bash
make testset            # data/testset/questions_draft1.csv -> questions.jsonl, kiểm từng nhãn với kho
make eval-retrieval     # Recall@k, MRR, nDCG theo nhóm, ba cấu hình -> docs/results/retrieval/*.json
make eval-tune          # lưới top_k × rrf_k × có/không rerank, chọn theo dev -> docs/results/retrieval/*-tune.json
.venv/bin/pip install -e ".[eval]" && make eval-plots   # hình cho báo cáo -> docs/results/figures/
```

`make testset` in số câu theo nhóm, số câu thuộc dev, số câu dùng để đo truy xuất, rồi `wrote 50
câu`; nhãn nào không có trong kho thì in `lỗi:` và không ghi file. `make eval-retrieval` cần Qdrant
có index và nhóm `models`; cấu hình `hybrid` có rerank nên mất khoảng 40 giây mỗi câu trên CPU, chạy
riêng hai cấu hình nhanh bằng `ARGS="--modes semantic,no-rerank"`. Đo trên nhiều file câu hỏi với
tập chia dev/test riêng (`--file` nhận nhiều file, `--split-file` lấy id từ file chia):

```bash
make eval-retrieval ARGS="--file data/testset/questions.jsonl data/testset/questions_batch3.jsonl data/testset/questions_batch4.jsonl data/testset/questions_multihop.jsonl data/testset/questions_nodes.jsonl --split test --split-file data/testset/node_split.json --modes semantic,no-rerank,hybrid"
```

Ghi kết quả và nhận xét vào
`docs/notes/retrieval-results.md`.

`make eval-tune` chạy 32 cấu hình (`top_k` 10/20/30/40 × `rrf_k` 10/30/60/100 × có/không rerank) trên
mọi câu có nhãn, chọn cấu hình có R@5 dev cao nhất (hòa thì MRR dev), in bảng xếp theo dev và dòng
`chọn <cấu hình>`. Rerank nên chạy trên GPU (`RERANKER_BACKEND=tei RERANKER_URL=...`, chạy
`make rerank-check` trước); điểm rerank được cache ở `data/processed/rerank_scores.json`, nên lần sau
chạy lại bằng `make eval-tune ARGS=--cache-only` không cần reranker. Thiếu điểm trong cache thì lệnh
báo `thiếu N điểm rerank` và dừng.

### 3.7. Chạy bản cơ sở (GĐ 4)

Bản cơ sở là graph `retrieve_once → rerank → generate → [verify_citations ⇄ generate] → finalize`,
cũng là cấu hình so sánh số 3. Cần Qdrant có index và PostgreSQL có kho (`make up`), nhóm `models`
(embedding, reranker), và LLM đang chạy.

```bash
# 1. Bật vLLM trên GPU thuê (mục 3.7.1) hoặc trỏ .env tới endpoint đang có
make llm-check                                   # phải đạt 4/4
# 2. Chạy 10 câu dev
make baseline-dev
make baseline-dev ARGS="--verify"                # thử bật verify_citations + sinh lại
make baseline-dev ARGS="--no-checkpoint"         # không ghi checkpoint vào PostgreSQL
make baseline-dev ARGS="--limit 0 --ids q1-01,q1-02"
# Văn bản đã "ngừng sử dụng" trên trang quản trị mặc định KHÔNG áp vào lượt đo (config ghi disabled_docs_enabled=false);
# muốn áp thì thêm --disabled-docs, config ghi kèm disabled_doc_ids
make agent-dev ARGS="--disabled-docs"

# Cấu hình so sánh 1 và 2 (đề cương mục 5), chạy như bản cơ sở, verify tắt:
make baseline-dev ARGS="--graph semantic --split test --limit 0"   # (2) chỉ dense, không rerank -> semantic-test-<giờ>.jsonl
make baseline-dev ARGS="--graph no-rag --split test --limit 0"     # (1) Qwen3-14B không ngữ cảnh, tự nêu căn cứ -> no-rag-test-<giờ>.jsonl
# Kiểm: dòng jsonl có config.graph đúng tên, config.reranker_backend = null; no-rag có context = []
# và citations có doc_num/article_number nhưng passage_id rỗng

# 3. Graph agentic đầy đủ (12 node, HITL tắt)
make agent-dev
make agent-dev ARGS="--limit 0"                 # cả 45 câu dev (43 retrieve + 2 refuse)
# Cấu hình ablation (deviation #62): tắt một thành phần bằng cờ env, tên file có hậu tố no-...
CRAG_ENABLED=false make agent-dev ARGS="--split test --limit 0"           # 5a -> agent-no-crag-test-<giờ>.jsonl
SELF_CRITIQUE_ENABLED=false make agent-dev ARGS="--split test --limit 0"  # 5b -> agent-no-selfrag-...
ADAPTIVE_ENABLED=false make agent-dev ARGS="--split test --limit 0"       # 5c bỏ Adaptive RAG -> agent-no-adaptive-...
MULTIHOP_ENABLED=false make agent-dev ARGS="--split test --limit 0"       # (cũ, chỉ để tái lập số trước 13/12) -> agent-no-multihop-...
CALCULATE_ENABLED=false make agent-dev ARGS="--split test --limit 0 --ids <câu nhóm 5>"  # 6
# Tập test nằm ở nhiều file và có file chia riêng (multihop_split.json): một lệnh cho đủ 150 câu.
# --split-file lấy id test từ file chia, không theo trường split trong jsonl (26 câu ghi dev nhưng
# thuộc test); thiếu id hoặc trùng id giữa các file thì dừng với mã 1
Q="data/testset/questions.jsonl data/testset/questions_batch3.jsonl data/testset/questions_batch4.jsonl data/testset/questions_multihop.jsonl"
make agent-dev ARGS="--file $Q --split test --split-file data/testset/multihop_split.json --limit 0"
ADAPTIVE_ENABLED=false make agent-dev ARGS="--file $Q --split test --split-file data/testset/multihop_split.json --limit 0"
# Kiểm đủ 150 câu: wc -l bằng 150 và không dòng nào có error
wc -l docs/results/<file vừa ghi>.jsonl
# Thinking chỉ ở agent_retrieve (dựng phép tính; deviation #60) -> agent-think-retrieve-<split>-<giờ>.jsonl
AGENT_RETRIEVE_THINKING=true make agent-dev ARGS="--limit 0"
# Bảng trường hợp cho câu tính toán (deviation #78) -> agent-calc-table-<split>-<giờ>.jsonl;
# mỗi dòng có trường calc_table (status verified/withheld/skipped, problems, bảng, phép tính)
CALC_TABLE_ENABLED=true make agent-dev ARGS="--limit 0"
CALC_TABLE_ENABLED=true make agent-dev ARGS="--split test --limit 0 --workers 4"
# Thẻ công thức (deviation #90): bảng dựng sẵn từ data/formula_cards/*.yaml, mô hình chỉ chọn thẻ và trích
# dữ kiện; cần bật cả bảng trường hợp -> agent-calc-table-cards-<split>-<giờ>.jsonl, calc_table.source = card|llm
make formula-cards-check                         # kiểm thẻ với chunks.jsonl: quote nguyên văn, số có trong quote, AST, tên biến
make formula-scope                               # tầng 1 → data/formula_cards/coverage.csv, in "độ phủ nhãn A: 115/117" (giữ nhãn đã gán)
CALC_TABLE_ENABLED=true FORMULA_CARDS_ENABLED=true make agent-dev ARGS="--split all --limit 0 --workers 4"
# Chạy song song 4 câu (nhanh hơn; độ trễ trong jsonl không dùng để báo cáo, config.workers = 4)
make agent-dev ARGS="--split test --limit 0 --workers 4"
# Bộ 150 câu batch 3 (đo chính thức sau đóng băng, deviation #83): kiểm nhãn với kho; các lệnh đo
# thêm --file/--questions data/testset/questions_batch3.jsonl --split all
make testset-batch3                              # questions_batch3.csv -> questions_batch3.jsonl (150 câu, 111 test + 39 dev)
make testset-batch4                              # questions_batch4.csv -> questions_batch4.jsonl (47 câu, issue #166, tất cả split test); sau đó xóa data/testset/cv_folds.json rồi make eval-cv để chia lại 5 fold trên 375 câu
# Bộ câu hỏi lại (HITL): HITL bật, tự trả lời câu hỏi lại bằng cột tra_loi_bo_sung
make testset-hitl                                # questions_hitl.csv -> questions_hitl.jsonl
make agent-hitl                                  # -> docs/results/baseline/agent-hitl-all-<giờ>.jsonl
make eval-citations ARGS="--file docs/results/baseline/agent-hitl-all-<giờ>.jsonl --questions data/testset/questions_hitl.jsonl --split all"
# So từng câu agent (A) với bản cơ sở (B) trên cùng split: thắng/thua/hòa, McNemar, KTC bootstrap
make eval-compare ARGS="--a docs/results/baseline/agent-test-<giờ>.jsonl --b docs/results/baseline/test-<giờ>.jsonl --split test"
# Kiểm tra chéo 5-fold trên toàn bộ 328 câu (deviation #91): mỗi run gộp file của questions.jsonl và batch 3;
# in trung bình ± độ lệch chuẩn của 5 fold, KTC bootstrap 95%, McNemar run đầu với từng run sau
make eval-cv ARGS="--run agent=<agent-all>.jsonl,<b3-agent>.jsonl --run cs=<cs-all>.jsonl,<b3-cs>.jsonl --out docs/results/cv-<nhãn>.md"
# Kiểm: "Cỡ fold: 66, 66, 66, 65, 65" và dòng "thiếu N câu" đúng bằng số câu chưa chạy của run đó
# Đo lặp trên tập cân bằng (deviation #97): cùng nhãn là các lượt của một cấu hình (đổi LLM_SEED mỗi lượt)
make eval-repeats ARGS="--run agent=<seed42>.jsonl --run agent=<seed43>.jsonl --run cs=<cs-seed42>.jsonl --run cs=<cs-seed43>.jsonl --out docs/results/repeats-<nhãn>.md"
# Kiểm: cột "Số lượt" đúng số file đã đưa vào; thiếu câu thì lệnh báo id câu thiếu và dừng
# Bảng "Theo node" (deviation #98) đặt agent đủ cạnh từng ablation và RAG truyền thống: thứ tự dòng là thứ
# tự --run, nên đưa agent đầy đủ trước, rồi ablation (bỏ Adaptive/CRAG/Self-RAG/calculate), rồi RAG một
# lần, chỉ semantic, không RAG. Tập câu khác: thêm --split-file data/testset/multihop_split.json
# (và --questions gồm file câu hỏi mới). Kiểm: cột "Thành phần" khớp cấu hình đã chạy; ô CRAG/Self-RAG
# là "–" ở cấu hình không có node đó
# Bản cơ sở chạy cả câu ngoài phạm vi (không có route) để so "không trả lời câu ngoài phạm vi"
make baseline-dev ARGS="--verify --split test --limit 0 --include-refuse"
```

`make eval-compare` ghi `docs/results/compare-<A>-vs-<B>.md` (và `.json` có danh sách câu thắng, thua của
từng ô). Kiểm: dòng "Split: ... N câu có ở cả hai run" đúng bằng số câu chung của hai file (câu từ chối
chỉ agent có nên nằm ở "Chỉ có ở A"); cột `Kết luận` chỉ ghi "hơn" khi p < 0,05.

`make agent-dev` chạy graph agentic đầy đủ (cấu hình 4, sơ đồ trong `src/lawrag/agent/graph.py`):

1. `intake`: một lượt LLM làm contextualize + route + plan, trả câu hỏi độc lập, nhãn route và tối đa
   3 câu hỏi con. `refuse` (ngoài phạm vi hoặc chit-chat) trả lời mẫu cố định, outcome `refused`;
   `clarify` trả câu hỏi lại, outcome `clarify`; `retrieve` đi truy xuất. `as_of` do regex đọc trước, LLM
   chỉ điền khi regex không thấy và năm đó có trong chữ người dùng gõ.
2. `agent_retrieve` (ReAct): LLM tự chọn trong 8 tool, mỗi câu con một lần chạy (không có câu con thì câu
   độc lập), tối đa 4 lượt tool mỗi lần, 12 lượt cả câu hỏi; lượt trùng trả từ cache. Có `as_of` thì tool
   tìm kiếm tìm cả văn bản hết hiệu lực.
3. `filter_validity` → `rerank` → `grade_context`: chấm ngữ cảnh ba mức; điểm rerank cao nhất ≥ 0,95 hoặc
   ≤ 0,05 thì không gọi LLM (`GRADE_SKIP_HIGH`, `GRADE_SKIP_LOW`).
4. Chưa đủ và còn vòng (tối đa 3): `expand_or_rewrite` chọn multi-hop / viết lại truy vấn / đổi chiến
   lược rồi quay lại bước 2. Hết vòng: mơ hồ → outcome `clarify` (HITL tắt khi đánh giá), không dùng được
   → `no_basis`.
5. `generate` (có khối KẾT QUẢ TÍNH khi tool `calculate` đã chạy) → `verify_citations` (sinh lại tối đa
   1 lần) → `self_critique` (chưa bám ngữ cảnh → sinh lại 1 lần; thiếu ý → thêm một vòng truy xuất nếu
   còn) → `finalize` → `record_escalation` (API ghi bảng `escalations`; lượt đo `run_baseline` không ghi).

Graph này chạy cả câu kỳ vọng `refuse`: `--limit` chỉ áp lên câu truy xuất, nên mặc định là 10 câu truy
xuất + mọi câu từ chối của split (12 câu ở dev) và `--limit 0` là 45 câu. Lệnh luôn chạy với
`hitl_enabled=False`. Mỗi câu kết thúc thì `finalize` nối câu hỏi và câu trả lời vào `chat_history` của
thread; `run_baseline` dùng một thread mỗi câu.

Đầu ra là `docs/results/baseline/agent-dev-<giờ>.jsonl`, mỗi dòng có thêm `as_of`, `validity_notes`,
`expected_route`, `route_label`, `refuse_kind`, `standalone_question`, `sub_questions`, `retrieval_eval`,
`grade_skipped`, `missing_kind`, `iteration`, `tool_call_count`, `truncated`, `tool_trace` (từng lượt tool:
tên, tham số, số đoạn và `passage_ids` của chúng, có từ cache không), `critique`, `calculations`, `missing_docs`,
`escalation_reason`; mỗi đoạn trong `context` có `query_index` (0 = câu độc lập, ≥ 1 = câu con). Bảng in
cuối giống `baseline-dev` (`answered` / `gold_hit` chỉ đếm câu truy xuất), thêm các dòng:

```
refused 2/2
route đúng: x/y
route kỳ vọng→thực tế: refuse→refuse 2, retrieve→retrieve 43
nhóm 2 có ≥ 2 câu con: a/b
đoạn từ câu con trong ngữ cảnh: c/d
lượt tool/câu: trung bình t, p95 p, tối đa m; câu bị cắt ngân sách: k
số vòng truy xuất: 1 vòng n1, 2 vòng n2, 3 vòng n3
grade_context lần cuối: ambiguous a, correct c, incorrect i; bỏ qua LLM s/43
outcome: answered x, clarify y, no_basis z
tool đã gọi: search_legal ..., get_document ..., ...
```

Kiểm kết quả đúng: `route đúng` gần đủ (kỳ vọng 45/45); hai câu `refuse` có outcome `refused` và không
chạm kho; nhóm 3 (hiệu lực theo thời điểm) có `as_of` đúng 6/6 và trúng nhiều hơn 3/6 của
`dev-20261022-141447.jsonl`, q3-06 có `as_of` 2024-07-01 và trả lời theo văn bản cũ; nhóm 4 (không có
căn cứ) ít `answered` hơn bản cơ sở (4/5); không nhóm nào tụt. `p95` lượt tool dùng để chỉnh ngân sách
(đề cương: hiệu chỉnh theo phân vị 95). Soát `tool_trace` tìm tool call hỏng do parser hermes, và câu có
cảnh báo `mô hình không gọi tool` (prompt ReAct chưa đủ rõ). Câu `no_basis` có `escalation_reason` trong
file kết quả; lượt đo không ghi bảng `escalations`, để câu testset không lẫn vào hàng đợi trên trang quản trị.

#### 3.7.1. Bật vLLM trên GPU thuê theo buổi (Vast.ai)

Runbook gộp (chọn máy, hủy máy, sự cố hay gặp) nằm ở `docs/notes/vllm-on-gpu.md`.

Mọi khâu cần LLM đều chạy Qwen3-14B-AWQ tự host (deviation #38). Máy thuê chỉ chạy vLLM; Qdrant,
PostgreSQL, embedding câu hỏi và reranker vẫn ở máy cá nhân. Mạng công ty chặn cổng SSH của Vast,
dùng mạng nhà hoặc phát 4G/5G; cả buổi chỉ tốn vài MB vì trọng số mô hình do máy thuê tự tải.

```bash
# Máy cá nhân: tìm RTX 3090 24 GB rẻ nhất đạt tiêu chí (độ tin cậy, CUDA, mạng, đĩa cho ~10 GB trọng số)
vastai search offers 'num_gpus=1 gpu_name=RTX_3090 reliability>=0.995 cuda_vers>=12.8 inet_down>=300 disk_space>=60 cpu_arch=amd64 rentable=true verified=true' -o 'dph+'
# Tránh máy ở Trung Quốc đại lục (Hugging Face bị chặn, không tải được trọng số). Bảng giá nằm ở phần dưới của output.
vastai create instance <ID> --image vllm/vllm-openai:v0.11.0 --disk 60 --ssh --direct --raw
vastai show instance <INSTANCE> --raw | grep -E '"actual_status"|"intended_status"|"public_ipaddr"|"HostPort"'
```

`intended_status` là `stopped` ngay sau khi tạo nghĩa là máy vừa bị người khác thuê: `vastai destroy
instance <INSTANCE> -y` rồi chọn ID khác. `actual_status` là `loading` vài phút đầu (tải image vLLM),
chờ tới `running` và có `HostPort`.

```bash
# Máy cá nhân: SSH kèm tunnel; cổng 8000 của máy thuê hiện ra ở localhost:8000. Giữ phiên này mở suốt buổi.
ssh -o ServerAliveInterval=30 -p <PORT> -L 8000:localhost:8000 root@<IP>

# Trên máy thuê
nvidia-smi --query-gpu=name,memory.total --format=csv        # RTX 3090, 24576 MiB
python3 -c "import vllm; print(vllm.__version__)"             # 0.11.0
nohup python3 -m vllm.entrypoints.openai.api_server \
  --model Qwen/Qwen3-14B-AWQ --max-model-len 16384 \
  --enable-auto-tool-choice --tool-call-parser hermes \
  --enable-prefix-caching --gpu-memory-utilization 0.9 \
  --host 0.0.0.0 --port 8000 > /root/vllm.log 2>&1 &
tail -f /root/vllm.log            # chờ "Application startup complete" (3–5 phút tải trọng số), Ctrl+C
curl -s localhost:8000/v1/models | head -c 300                 # thấy Qwen/Qwen3-14B-AWQ
```

Ở máy cá nhân, mở terminal thứ hai. Đặt biến môi trường ngay trước lệnh để đè lên `.env`, không
phải sửa file:

```bash
make up
curl -s localhost:8000/v1/models | head -c 100                 # tunnel thông thì thấy tên mô hình
export LLM_BASE_URL=http://localhost:8000/v1 LLM_MODEL=Qwen/Qwen3-14B-AWQ LLM_API_KEY=EMPTY LLM_PROVIDER_KIND=vllm
make llm-check                                                 # 4/4 phép thử đạt
make baseline-dev
make baseline-dev ARGS="--verify"
```

`thinking_off` trượt là thiếu `LLM_PROVIDER_KIND=vllm`; `tool_call` trượt là thiếu
`--enable-auto-tool-choice --tool-call-parser hermes`. Xong thì hủy máy ngay (Stop vẫn tính tiền ổ đĩa):

```bash
vastai destroy instance <INSTANCE> -y
vastai show instances                                          # phải ra "No instances found"
```

Chi phí: RTX 3090 khoảng 0,2–0,3 USD/giờ; một buổi `llm-check` + hai lượt 10 câu dev chừng 40 phút.

Lần chạy đầu, `PostgresSaver.setup()` tự tạo các bảng checkpoint trong PostgreSQL của dự án (bỏ qua
bằng `--no-checkpoint`). Rerank mặc định chạy CPU (~40 s mỗi câu), muốn nhanh thì bật `tei` trên GPU
như mục 3.5.

Mong đợi: một bảng, mỗi câu một dòng, rồi dòng tổng và đường dẫn file:

```
id      outcome   giữ/loại  gold   giây
q1-01   answered     2/0     có   12.3
...
tổng 10 câu: answered 8, gold_hit 7
kết quả: docs/results/baseline/dev-20261022-101500.jsonl
```

Cách đọc: `outcome` là `answered` hoặc `no_basis` (`LỖI` là câu bị exception, xem trường `error` trong
jsonl); `giữ/loại` là số trích dẫn được giữ / bị `verify_citations` loại (không bật `--verify` thì cột
loại luôn 0 và trích dẫn chưa được kiểm); `gold` là `có` khi có ít nhất một trích dẫn (citation) trùng
số hiệu và số Điều của nhãn (ngữ cảnh chỉ dùng để tra số hiệu), chỉ để soát nhanh, không phải độ đo;
độ đo chính thức thuộc `eval/`. Mỗi dòng jsonl ghi câu trả
lời, trích dẫn, `citations_in_context` (số trích dẫn có `passage_id` nằm trong ngữ cảnh), ngữ cảnh (kèm 1.500 ký tự nguyên văn mỗi đoạn, để judge ở GĐ 6 chấm bám ngữ cảnh từ file), `numeric_answer` của câu nhóm 5, cấu hình chạy và thời gian. Không gọi được LLM thì lệnh dừng với mã 2: kiểm
`LLM_BASE_URL` rồi `make llm-check`. Nếu có khóa Langfuse trong `.env` thì mỗi câu có một trace, thiếu
khóa thì chạy không trace.

#### 3.7.2. Bật vLLM + reranker trên Modal (credit miễn phí, deviation #99)

Thêm một lựa chọn bên cạnh máy Vast ở mục 3.7.1 (không thay, Vast vẫn là đường chính): dùng khi có credit 30 USD/tháng của Modal. `deploy/modal_gpu.py` chạy trên
**một card A10 24 GB** (cùng kiến trúc sm86, cùng 24 GB với RTX 3090) đúng bố cục đã đo trên Vast
(deviation #53): Qwen3-14B-AWQ trên vLLM 0.11.0 (image `vllm/vllm-openai:v0.11.0`, cờ y như mục
3.7.1 trừ `--gpu-memory-utilization 0.80`) bật trước, rồi reranker `vllm serve BAAI/bge-reranker-v2-m3
--task score` (0.08) trên cùng card, nên `RERANKER_BACKEND=vllm` như lượt đo chính. Qdrant,
PostgreSQL, embedding câu hỏi vẫn ở máy cá nhân; máy cá nhân gọi thẳng hai URL `*.modal.run`
(HTTPS, không cần SSH tunnel). Trọng số nằm trong Volume `lawrag-hf-cache`, cache biên dịch trong
`lawrag-vllm-cache`, nên chỉ lần đầu phải tải.

Hai URL là công khai nên mọi request phải mang khóa `LLM_API_KEY` (Modal Secret `lawrag-gpu`): LLM qua
header `Authorization: Bearer` mà client đã gửi sẵn; reranker không gửi header nên khóa nằm trong
đường dẫn, `RERANKER_URL=https://...--lawrag-rerank.modal.run/<khóa>`. Thiếu khóa thì trả 401
(`deploy/modal_guard.py`).

Một lần trên máy:

```bash
uv tool install modal                  # hoặc pipx install modal; CLI riêng, không cài vào .venv
modal token new                        # đăng nhập trên trình duyệt, token lưu ở ~/.modal.toml
# Sinh khóa vào .env.modal (khớp .env.* trong .gitignore, không commit), không in khóa ra màn hình
(umask 077; echo "LLM_API_KEY=$(openssl rand -hex 24)" > .env.modal)
set -a; . ./.env.modal; set +a
modal secret create lawrag-gpu LLM_API_KEY="$LLM_API_KEY" --force
```

Mỗi buổi:

```bash
make up
set -a; . ./.env.modal; set +a         # nạp LLM_API_KEY vào shell này
make modal-up                          # deploy, đánh thức container, in hai URL và hai dòng export
# chép hai dòng export mà modal-up in ra, dạng:
export LLM_BASE_URL=https://<workspace>--lawrag-llm.modal.run/v1 LLM_MODEL=Qwen/Qwen3-14B-AWQ LLM_PROVIDER_KIND=vllm
export RERANKER_BACKEND=vllm RERANKER_URL="https://<workspace>--lawrag-rerank.modal.run/$LLM_API_KEY"
make llm-check                         # phải 4/4
make rerank-check                      # phải KHỚP; KHÔNG KHỚP thì không đo
# ... các lệnh đo ở mục 3.7 và 3.8 (eval) như khi dùng Vast
make modal-down                        # xong buổi: dừng app, hết tính tiền GPU
modal app list                         # lawrag-gpu phải là stopped
```

- Hai URL giữ nguyên giữa các lần deploy (gắn với `label`), nên có thể thêm một lần vào `.env.modal`
  các dòng `LLM_BASE_URL=...`, `LLM_MODEL=Qwen/Qwen3-14B-AWQ`, `LLM_PROVIDER_KIND=vllm`,
  `RERANKER_BACKEND=vllm`, `RERANKER_URL=https://<workspace>--lawrag-rerank.modal.run/${LLM_API_KEY}`
  (dòng khóa đứng trước); các buổi sau chỉ cần `set -a; . ./.env.modal; set +a`. Không sửa `.env`.
- `make modal-up` in `LLM sẵn sàng, LLM_API_KEY trong shell khớp secret` khi container đã chạy và khóa
  đúng; `401` là chưa nạp `.env.modal` hoặc secret đã đổi khóa (tạo lại secret thì `make modal-down`
  rồi `make modal-up` để container mới nhận khóa mới).
- `make rerank-check` in `RERANKER_URL` ở dòng đầu, tức có khóa: không dán dòng đó vào đâu.
- Lần đầu container tải khoảng 12 GB trọng số vào Volume (tới 20 phút). Các lần sau khởi động lại vài
  phút. Xem log: `modal app logs lawrag-gpu`.
- Container không có request trong 10 phút thì Modal tự tắt (`scaledown_window`); request sau đó khởi
  động lại container. Muốn chạy tiếp sau khi nghỉ lâu thì `make modal-up` lại trước `llm-check`.
- Modal ngắt mỗi request HTTP sau 150 giây (trả chuyển hướng 303). Lượt đo bình thường dưới mức đó
  (p95 06/12 là 63 s mỗi câu, mỗi câu nhiều request); chạy `--workers` lớn làm request chờ lâu hơn, nên
  giữ số luồng như các lượt trước.
- `config` trong jsonl không ghi loại card. Số độ trễ đo trên A10 không so thẳng với số đo trên RTX
  3090 (A10 băng thông bộ nhớ thấp hơn); độ đo đúng/sai so được vì cùng mô hình, cùng cờ, cùng backend
  reranker sau khi `rerank-check` KHỚP. Ghi "Modal A10" vào file kết quả của buổi.

Chi phí (bảng giá modal.com/pricing xem ngày 13/12/2026, tính theo giây): A10 0,000275 USD/giây
(0,99 USD/giờ), CPU 0,0000131 USD/nhân/giây, RAM 0,00000222 USD/GiB/giây. Container xin 4 nhân và
24 GiB nên khoảng **1,37 USD/giờ** khi container sống (kể cả lúc rảnh chờ 10 phút trước khi tắt và lúc
khởi động), tức 30 USD credit được khoảng 21 giờ. Kiểm số thật ở trang Usage của Modal sau buổi.

App cho phép **tối đa 4 card A10 cùng lúc** (`max_containers=4`, mỗi card nhắm khoảng 8 request đồng
thời). Chạy nhiều lượt đo song song trong nhiều terminal cùng trỏ một URL thì Modal tự bật thêm card,
lượt xong thì card rảnh tự tắt sau 10 phút. 4 card khoảng 5,5 USD/giờ, tức 30 USD được khoảng 5,5 giờ
cả 4 card. Chạy 10 câu trước để đo tốc độ thật rồi mới mở hết các lượt.

#### 3.7.3. Danh sách đo trên GPU: tập test 150 câu theo node (13/12)

Số chính của đồ án đo trên **tập test 150 câu** của `data/testset/node_split.json` (30 câu mỗi nhóm; dev
125 câu không đo lại ở buổi này). Bổ sung 14/12: 35 câu mới viết riêng cho CRAG và Self-RAG trong
`questions_nodes.jsonl` thay các câu trùng căn cứ (tiêu chí ghi ở trường `note` của file chia), nên tập
test có 25 câu gắn nhãn `crag` và 25 câu `self-rag` (dev 22 và 17), vẫn 30 câu mỗi nhóm. Mọi cấu hình **chạy lại từ đầu**, không dùng lại file của lượt
06–08/12. Judge không nằm trong danh sách này: chấm Qwen3-32B chạy sau, trên các file jsonl đã lưu.

**Chuẩn bị (một lần mỗi buổi)**, endpoint là Vast.ai (mục 3.7.1, tunnel `localhost:8000`) hoặc Modal
(mục 3.7.2, `make modal-up`; hai đường như nhau với các lệnh đo bên dưới):

```bash
make up
# Vast: export LLM_BASE_URL=http://localhost:8000/v1 LLM_MODEL=Qwen/Qwen3-14B-AWQ LLM_API_KEY=EMPTY LLM_PROVIDER_KIND=vllm
# Modal: set -a; . ./.env.modal; set +a; make modal-up   rồi chép hai dòng export nó in ra
make llm-check                      # phải 4/4
make rerank-check                   # phải KHỚP (TEI/vLLM trên GPU box cạnh vLLM), KHÔNG KHỚP thì không đo
# Cache truy xuất tắt: run_baseline tự ép cache_enabled=false; HITL tắt sẵn ở graph agent
# Bật bảng tính và thẻ công thức như lượt số chính 06/12 (mặc định trong config là tắt)
export CALC_TABLE_ENABLED=true FORMULA_CARDS_ENABLED=true
Q="data/testset/questions.jsonl data/testset/questions_batch3.jsonl data/testset/questions_batch4.jsonl data/testset/questions_multihop.jsonl data/testset/questions_nodes.jsonl"
S="--file $Q --split test --split-file data/testset/node_split.json --limit 0 --workers 4"
```

Kiểm mỗi lượt: `wc -l docs/results/baseline/<file>.jsonl` bằng 150 (nhóm 5 một mình: 30) và không dòng nào có
trường `error`; `config.index_id` là `2026-12-06-v2`. Đổi seed bằng biến `LLM_SEED` (mặc định 42).

| # | Cấu hình | Số lượt | Lệnh |
|---|---|---|---|
| 1 | Agent đầy đủ | 5 (seed 42–46) | `for s in 42 43 44 45 46; do LLM_SEED=$s make agent-dev ARGS="$S"; done` |
| 2 | RAG truyền thống (hybrid + rerank một lần, có `verify_citations`) | 5 (seed 42–46) | `for s in 42 43 44 45 46; do LLM_SEED=$s make baseline-dev ARGS="$S --graph baseline --verify --include-refuse"; done` |
| 3 | Bỏ Adaptive RAG | 1 | `ADAPTIVE_ENABLED=false make agent-dev ARGS="$S"` |
| 4 | Bỏ CRAG | 1 | `CRAG_ENABLED=false make agent-dev ARGS="$S"` |
| 5 | Bỏ Self-RAG | 1 | `SELF_CRITIQUE_ENABLED=false make agent-dev ARGS="$S"` |
| 6 | Chỉ semantic | 1 | `make baseline-dev ARGS="$S --graph semantic --include-refuse"` |
| 7 | Không RAG | 1 | `make baseline-dev ARGS="$S --graph no-rag --include-refuse"` |
| 8 | Bỏ calculate (chỉ nhóm 5) | 1 | xem dưới |

Cấu hình 8 chỉ chạy 30 câu nhóm 5 của tập test:

```bash
IDS=$(python3 -c "import json;print(','.join(i for i in json.load(open('data/testset/node_split.json'))['test'] if i.startswith('q5-')))")
CALCULATE_ENABLED=false make agent-dev ARGS="$S --ids $IDS"
```

Tổng 5 + 5 + 1 + 1 + 1 + 1 + 1 + 1 = 16 lượt. Chạy theo thứ tự bảng; agent đầy đủ lượt seed 42 làm mốc cho
bảng so sánh. Gộp bảng bằng `make eval-repeats` (mục 3.7), đưa agent trước rồi các ablation, RAG, chỉ
semantic, không RAG, thêm `--split-file data/testset/node_split.json` và `--questions` gồm đủ năm file câu
hỏi. Báo cáo có thêm phần "Kích hoạt CRAG và Self-RAG theo vết": đếm trên mọi câu × mọi lượt số lần
CRAG, Self-RAG kích hoạt và tỷ lệ cuối cùng đúng, rồi so cặp (McNemar) agent với bản bỏ CRAG, bỏ
Self-RAG trên câu kích hoạt và trên câu gắn nhãn `crag`, `self-rag` (đọc từ `techniques` của file chia).
Kiểm: ô kích hoạt của bản bỏ node là `–`, số câu × lượt của agent bằng 750. Đo tải và độ trễ không nằm ở đây (`--workers 4` làm độ trễ từng câu không dùng để báo cáo). Xong
buổi: Vast `vastai destroy instance <ID> -y`, Modal `make modal-down`.

#### 3.7.4. Bật judge Qwen3-32B-AWQ (Modal hoặc Vast, deviation #79)

Judge chấm câu trả lời (mục 3.8 "Chấm chất lượng câu trả lời") là Qwen3-32B-AWQ tự host bằng vLLM
0.11.0. Code chỉ đọc `JUDGE_BASE_URL`, `JUDGE_MODEL`, `JUDGE_API_KEY` (`JUDGE_BACKEND=qwen` là mặc
định), nên chạy được với vLLM trên Modal hay trên máy Vast. Judge cần card 48 GB: trọng số ~19 GB, phần
còn lại là KV cache cho context 32k (request chấm lớn nhất khoảng 22k token). Lệnh vLLM giống nhau ở
hai nơi: `--max-model-len 32768 --enable-prefix-caching --gpu-memory-utilization 0.92`, không bật tool
calling, thinking tắt theo từng request.

**Modal** (`deploy/modal_judge.py`, app `lawrag-judge`, một card **L40S 48 GB**). Dùng chung
Volume và secret `lawrag-gpu` với mục 3.7.2, nên làm phần "Một lần trên máy" của mục 3.7.2 trước:

1. Tạo tài khoản ở modal.com (đăng nhập bằng GitHub), thêm phương thức thanh toán ở Settings > Billing
   (Modal đòi có thẻ mới cho dùng GPU; credit 30 USD/tháng trừ trước).
2. `uv tool install modal`, rồi `modal --version` in ra số phiên bản.
3. `modal token new`: mở trình duyệt, chọn workspace, token lưu ở `~/.modal.toml`. Kiểm bằng
   `modal profile current` (in tên workspace).
4. Tạo khóa và secret như mục 3.7.2 (`.env.modal` rồi `modal secret create lawrag-gpu ...`). Kiểm bằng
   `modal secret list` (có `lawrag-gpu`). Judge dùng đúng khóa `LLM_API_KEY` này.

Mỗi buổi chấm:

```bash
set -a; . ./.env.modal; set +a         # nạp LLM_API_KEY vào shell này
make judge-up                          # deploy, đánh thức container (lần đầu tải ~19 GB, tới 20 phút), in dòng export
# chép dòng export mà judge-up in ra, dạng:
export JUDGE_BACKEND=qwen JUDGE_BASE_URL=https://<workspace>--lawrag-judge.modal.run/v1 JUDGE_MODEL=Qwen/Qwen3-32B-AWQ JUDGE_API_KEY="$LLM_API_KEY"
make eval-answers ARGS="check --file <run.jsonl>"                  # in JSON phán quyết, "Id đọc không được: không"
make eval-answers ARGS="score --file <run.jsonl> --limit 20 --workers 4"   # đo tốc độ trước
make eval-answers ARGS="score --file <run.jsonl> --workers 4"      # chấm hết, chạy lại được khi bị ngắt
make judge-down                        # xong buổi: dừng app, hết tính tiền GPU
modal app list                         # lawrag-judge phải là stopped
```

- Run gộp câu từ nhiều file (bộ `node_split.json` gồm 5 file) thì thêm `--questions` với đủ các
  file đó (`--questions a.jsonl b.jsonl ...`), cả cho `judge-sheet`. Thiếu file nào thì câu của file
  đó bị bỏ với lý do `no_question`, không được chấm.
- URL giữ nguyên giữa các lần deploy, có thể thêm dòng `JUDGE_BASE_URL=...` vào `.env.modal` (sau dòng
  khóa, kèm `JUDGE_API_KEY=${LLM_API_KEY}`).
- `make judge-up` in `judge sẵn sàng, LLM_API_KEY trong shell khớp secret` khi container chạy và khóa
  đúng; `401` là chưa nạp `.env.modal`. Log: `modal app logs lawrag-judge`.
- Modal ngắt mỗi request HTTP sau 150 giây. Một request chấm dưới 1 phút; `--workers 4` cho vLLM gộp 4
  request một batch, nhanh gấp mấy lần chạy tuần tự mà vẫn dưới mức đó. Không đẩy `--workers` quá 8.
- Không bật cùng lúc với `make modal-up` nếu không cần: hai app là hai card, tính tiền riêng.

Chi phí (modal.com/pricing xem ngày 14/12/2026): L40S 0,000553 USD/giây (1,99 USD/giờ); container xin
4 nhân và 32 GiB nên khoảng **2,44 USD/giờ** khi sống. Ước lượng thô (chưa đo): mỗi câu ~10–20k token
vào, ~0,5k token ra; tuần tự khoảng 30 s/câu, `--workers 4` khoảng 8–10 s/câu, nên 1.500 câu trả lời
mất khoảng 4 giờ, tức **~10 USD** (tuần tự ~12 giờ, ~30 USD, hết credit). Lấy số thật từ lượt
`--limit 20` rồi nhân lên trước khi chấm hết.

**Vast** (máy 48 GB thuê tay, như mục 3.7.1):

```bash
# Máy cá nhân: card 48 GB rẻ nhất (RTX A6000, L40S, RTX 6000 Ada), đĩa cho ~19 GB trọng số
vastai search offers 'num_gpus=1 gpu_ram>=46 reliability>=0.995 cuda_vers>=12.8 inet_down>=300 disk_space>=80 cpu_arch=amd64 rentable=true verified=true' -o 'dph+'
vastai create instance <ID> --image vllm/vllm-openai:v0.11.0 --disk 80 --ssh --direct --raw
ssh -o ServerAliveInterval=30 -p <PORT> -L 8001:localhost:8001 root@<IP>

# Trên máy thuê
nohup python3 -m vllm.entrypoints.openai.api_server \
  --model Qwen/Qwen3-32B-AWQ --max-model-len 32768 \
  --enable-prefix-caching --gpu-memory-utilization 0.92 \
  --host 0.0.0.0 --port 8001 > /root/judge.log 2>&1 &
tail -f /root/judge.log            # chờ "Application startup complete", Ctrl+C

# Máy cá nhân, terminal thứ hai
export JUDGE_BACKEND=qwen JUDGE_BASE_URL=http://localhost:8001/v1 JUDGE_MODEL=Qwen/Qwen3-32B-AWQ JUDGE_API_KEY=EMPTY
make eval-answers ARGS="check --file <run.jsonl>"
make eval-answers ARGS="score --file <run.jsonl> --workers 4"
vastai destroy instance <INSTANCE> -y                          # xong thì hủy máy
```

#### 3.7.5. Chạy cả buổi Modal bằng hàng đợi có chặn chi phí (`make modal-session`)

`deploy/modal_session.py` chạy hết danh sách đo của mục 3.7.3 rồi danh sách chấm của mục 3.7.4 mà không
cần ngồi canh, và không để tiêu quá credit 30 USD/tháng. Danh sách việc ở `deploy/session_jobs.toml`
(phase `measure` dùng app `lawrag-gpu`: 16 lượt + lượt HITL, file kết quả cố định
`docs/results/baseline/node150-<id>.jsonl`; phase `judge` dùng app `lawrag-judge`: chấm đúng 17 file đó).

**Trước tiên, một lần:** đặt ngưỡng cứng trên Modal, đây mới là lớp chặn chắc chắn. Trang Settings >
Usage & Billing (modal.com/settings/usage): đặt **spend limit = 0 USD** (tiền trả ngoài credit; chạm thì
Modal dừng mọi workload sẽ tính vào thẻ) và workspace budget (usage limit) = 30 USD. Script dưới đây là
lớp thứ hai, chỉ ước lượng.

```bash
make up
set -a; . ./.env.modal; set +a                     # LLM_API_KEY (script tự lấy URL từ dòng export của modal-up/judge-up)
make modal-session ARGS="--dry-run"                # in các job còn phải chạy, không gọi Modal
tmux new -s gpu                                    # nên chạy trong tmux: đóng terminal không giết buổi
make modal-session                                 # measure rồi judge; hoặc ARGS="--phase measure"
modal app list                                     # sau buổi: lawrag-gpu và lawrag-judge phải là stopped
```

Mỗi phase: `up` (`make modal-up` / `judge-up`) → đọc các dòng `export` nó in ra làm env của job →
preflight tuần tự (`llm-check`, `rerank-check`; judge: `eval-answers check`), lỗi thì dừng phase →
chạy job song song tối đa `concurrency` (measure 8 lượt × `--workers 4` = 32 request, đủ để app bật 4 card với `target_inputs=8`; judge 2 × `--workers 4`),
job xong thì job kế vào ngay → `down` và kiểm `modal app list` rồi mới sang phase sau (hai app không
cùng sống).

- **Log và chạy tiếp:** `logs/modal-session/session.log` (cả ước lượng chi phí mỗi 5 phút),
  `logs/modal-session/<phase>/<id>.log` mỗi job, trạng thái `logs/modal-session/state.json`. Job thoát
  khác 0 được chạy lại một lần (xếp cuối hàng). Chạy lại lệnh thì bỏ qua job đã thoát 0 với đúng lệnh
  đó; muốn đo lại từ đầu thì xóa `state.json`. Log preflight `rerank-check` có `RERANKER_URL` chứa khóa:
  `logs/` không commit, không dán ra ngoài.
- **Ước lượng chi phí:** đầu buổi đọc `modal billing summary --json` (`metered_cost`, tiền dùng trong
  tháng trước khi trừ credit) và `modal billing rates --json` (đơn giá; lỗi thì dùng số 14/12/2026:
  A10 0,99, L40S 1,99 USD/giờ, CPU 0,0473 USD/nhân/giờ, RAM 0,008 USD/GiB/giờ). Mỗi 60 giây đếm container
  từng app bằng `modal container list --json`, cộng max(số lần trước, số lần này) × USD/giờ của một
  container (A10 + 4 nhân + 24 GiB ≈ 1,37; L40S + 4 nhân + 32 GiB ≈ 2,44) × thời gian. Không đếm được thì
  tính như app đang bật chạy đủ `max_containers`. Mỗi 10 phút đọc lại billing summary (gom theo giờ nên
  trễ) và lấy số lớn hơn.
- **Chạm ngưỡng** (`--stop-at`, mặc định 29 USD; `--cap` 30): không mở job mới, giết job đang chạy,
  `modal app stop` cả `lawrag-gpu` lẫn `lawrag-judge`, kiểm `modal app list`, thoát mã 3. Đầu buổi đã quá
  ngưỡng thì không bật gì.
- **Dọn dẹp:** hết job, Ctrl+C, SIGTERM/SIGHUP hay lỗi đều dừng app đã bật và kiểm lại. Mã thoát: 0 xong
  hết, 1 có job lỗi sau 2 lượt, 2 lỗi cấu hình/up/preflight, 3 chạm ngưỡng chi phí, 4 không kiểm được app
  đã dừng (chạy tay `modal app stop <tên> -y`), 130 bị ngắt. `kill -9` thì không dọn được: chạy
  `make modal-down judge-down`.
- Thêm hay bớt lượt: sửa `deploy/session_jobs.toml` (mỗi job `id` + `cmd` bash, `$S` lấy từ `[phase.env]`).

### 3.8. Chạy backend API (GĐ 5)

`make api` chạy FastAPI bọc graph agentic, cho giao diện Next.js và trang quản trị gọi. Chi tiết
endpoint, dạng request/response và mã lỗi: [src/lawrag/api/README.md](../src/lawrag/api/README.md).

```bash
make up                          # PostgreSQL, Qdrant, Redis
make migrate                     # tạo các bảng tài khoản, hội thoại, đánh giá và nhật ký quản trị nếu chưa có
make api                         # uvicorn ở 127.0.0.1:8090; ARGS="--reload" khi đang sửa code
```

API không bật CORS: trình duyệt chỉ gọi route proxy cùng origin của app Next.js, proxy chuyển
tiếp lên API. Trang quản trị dùng tài khoản có vai trò admin, cấp một lần bằng
`make create-admin EMAIL=quang@example.com` (chưa có tài khoản thì lệnh hỏi mật khẩu để tạo mới, có
rồi thì nâng lên admin); không có cách nào nâng quyền qua API. Muốn hỏi thật thì cần
vLLM ở `LLM_BASE_URL` như mục 3.7; GPU tắt thì API vẫn lên, câu hỏi nhận 503 kèm lý do.

Quên mật khẩu (chưa có gửi email): quản trị viên đặt lại trên máy chủ bằng
`make reset-password EMAIL=user@example.com`. Lệnh hỏi mật khẩu mới, đăng xuất mọi phiên của tài khoản
đó và in `đã đặt lại mật khẩu cho user@example.com, mọi phiên đã bị đăng xuất`. Hạ một quản trị viên về
tài khoản thường: `.venv/bin/python -m lawrag.api.manage revoke-admin --email ban@example.com` (in
`đã hạ ban@example.com về tài khoản thường, mọi phiên đã bị đăng xuất`). Email không có trong cơ sở dữ
liệu thì cả hai lệnh in `lỗi: …` và thoát với mã 1.

Dọn dữ liệu quá hạn lưu (`RETENTION_DAYS`, mặc định 90 ngày; chữ câu hỏi trong `query_logs`, hàng đợi
leo thang, hội thoại của khách; xem mục "Dữ liệu cá nhân" của `src/lawrag/api/README.md`). API tự dọn mỗi
lần khởi động (log `đã dọn dữ liệu quá 90 ngày: …`); lệnh tay dùng để đếm hoặc dọn giữa hai lần khởi động:

```bash
make purge-old                  # chỉ đếm, chưa xóa gì
make purge-old ARGS=--apply     # dọn thật (cần PostgreSQL chạy để xóa checkpoint)
make purge-old ARGS="--days 30" # đổi số ngày cho một lần chạy
```

Lệnh đếm in `hạn lưu 90 ngày (dữ liệu trước <ngày> UTC), chỉ đếm, thêm --apply để dọn` rồi số dòng
từng loại. Chạy `--apply` lần hai thì mọi số về 0 (chỉ đụng dòng còn chữ). Người dùng tự xóa tài khoản
qua `DELETE /auth/me`; quản trị viên thu hồi quyền admin trước rồi mới xóa được.

Kiểm tra đúng:

```bash
curl -s -c admin.txt localhost:8090/auth/login -H 'Content-Type: application/json' \
  -d '{"email": "quang@example.com", "password": "…"}'
curl -s -b admin.txt localhost:8090/admin/corpus-status
# {"snapshot_date":"2026-10-01","documents":2156,"articles":...,"chunks":32729,"validity_conflicts":...}
curl -s localhost:8090/invoke -H 'Content-Type: application/json' \
  -d '{"question": "Làm thêm giờ vào ngày lễ được trả lương thế nào?"}'
# {"session_id":"...","outcome":"answered","awaiting_reply":false,"final_answer":"...","citations":[...],...}
```

Kiểm nhanh dịch vụ nào đang sống (trước buổi demo, sau khi bật GPU), không phải hỏi thử một câu:

```bash
curl -s localhost:8090/health                  # {"status":"ok"}: tiến trình API còn sống
curl -s localhost:8090/ready                   # 200 nếu trả lời được câu hỏi, 503 nếu thiếu dịch vụ
# {"status":"down","checks":{"postgres":{"ok":true,...},"llm":{"ok":false,"required":true,
#   "detail":"ConnectError: ..."},"reranker":{"ok":true,"detail":"chạy trong tiến trình"},...}}
```

`status` là `ok` (mọi dịch vụ sống), `degraded` (chỉ Redis lỗi: vẫn trả lời, rate limit cho qua) hoặc
`down` (thiếu PostgreSQL, Qdrant, LLM hay reranker ngoài tiến trình). Mỗi dịch vụ tối đa 3 giây, gọi
song song, nên `/ready` trả lời trong khoảng 3 giây kể cả khi Docker hay GPU đang tắt.

Cổng thông tin và góp ý không cần đăng nhập:

```bash
curl -s localhost:8090/public/stats
# {"documents":2156,"in_force_documents":1137,"articles":19649,"clauses":52752,"snapshot_date":"2026-10-01",...}
curl -s localhost:8090/feedback/site -H 'Content-Type: application/json'   -d '{"kind": "bug", "content": "Thử góp ý chung từ dòng lệnh"}'      # 201; quản trị viên thấy ở tab "Góp ý & đánh giá"
```

Tài khoản và lịch sử hội thoại: đăng ký rồi gọi tiếp bằng cùng một cookie (`-c` lưu cookie, `-b` gửi lại).
Khách không cần cookie vẫn hỏi được nhưng không có lịch sử.

```bash
curl -s -c cookies.txt localhost:8090/auth/register -H 'Content-Type: application/json' \
  -d '{"email": "quang@example.com", "password": "mat-khau-dai-123"}'
curl -s -b cookies.txt -c cookies.txt localhost:8090/invoke -H 'Content-Type: application/json' \
  -d '{"question": "Làm thêm giờ vào ngày lễ được trả lương thế nào?"}'
curl -s -b cookies.txt localhost:8090/conversations
# {"items":[{"id":"...","title":"Làm thêm giờ vào ngày lễ...",...}],"total":1,...}
```

Cookie `lawrag_session` là httpOnly; khi vào bằng HTTPS (Cloudflare Tunnel) đặt `AUTH_COOKIE_SECURE=true`
trong `.env`. Chi tiết quyền sở hữu hội thoại và các quyết định bảo mật ở README của `api/`.

**Trước buổi demo hay bảo vệ** (nhiều người hỏi cùng lúc, cùng một wifi), đặt trong `.env` rồi chạy
lại `make api`:

```bash
API_TRUST_PROXY_HEADERS=true     # qua Cloudflare Tunnel: đếm theo IP thật của người hỏi, không phải IP của proxy
RATE_LIMIT_PER_IP=200            # tổng câu hỏi mỗi IP (khách và tài khoản); cả phòng chung một IP công khai nên nâng
RATE_LIMIT_QUESTIONS=20          # mỗi tài khoản đã đăng nhập
AUTH_COOKIE_SECURE=true
```

Không bật `API_TRUST_PROXY_HEADERS` thì mọi khách mang IP của proxy (`127.0.0.1`) và chung một bộ
đếm cho cả hệ thống. Câu bổ sung khi hệ thống hỏi lại (`/resume`) không trừ hạn mức. Vượt hạn mức trả
429 kèm số giây phải chờ (`Retry-After`).

Request hỏi đầu tiên chậm hơn các request sau vì phải nạp BGE-M3, reranker và dựng checkpointer.
Mỗi câu hỏi thêm một dòng vào bảng `query_logs` (`outcome`, số vòng, số lượt tool, token, độ
trễ). Câu dừng hỏi lại ghi ngay (`awaiting`) và được cập nhật khi người dùng bổ sung; câu chạy lỗi
(GPU tắt...) ghi với `outcome` trống và mã lỗi ở `error`. Câu không trả lời được thêm một dòng
`escalations`. Ba cột `error`, `awaiting`, `clarify_question`, `reply` cần migration `f2a9c4e7b1d3`:
chạy `make migrate`. Xem tỷ lệ lỗi theo loại:

```sql
SELECT error, count(*) FROM query_logs WHERE error IS NOT NULL GROUP BY error ORDER BY 2 DESC;
SELECT count(*) FILTER (WHERE awaiting) AS bo_giua_chung, count(*) FILTER (WHERE outcome = 'clarify') AS hoi_lai FROM query_logs;
```

Mỗi tài khoản vượt `RATE_LIMIT_QUESTIONS` câu, hoặc một IP vượt `RATE_LIMIT_PER_IP` câu, trong
`RATE_LIMIT_WINDOW_S` giây thì nhận 429 kèm `Retry-After`. Tài liệu OpenAPI tự sinh ở
`http://localhost:8090/docs`.

**Chạy API trong container** (demo, đo tải). Image `docker/Dockerfile.api` (Python 3.12, torch bản
CPU, extra `models`, khoảng 2,7 GB) chạy đúng app của `make api`, ở cùng cổng 8090:

```bash
make up && make migrate      # API không tự migrate lúc khởi động (nhiều bản sao sẽ tranh nhau)
make api-up                  # build image lần đầu vài phút, chờ tới khi /health trả 200
curl -s localhost:8090/ready # postgres, redis, qdrant phải ok; llm ok khi GPU đang bật
make api-down
```

- Cấu hình đọc từ `.env` như `make api`; compose ghi đè `QDRANT_URL`, `POSTGRES_DSN`, `REDIS_URL`
  sang tên service (`qdrant`, `postgres`, `redis`).
- `localhost` trong container là chính container. LLM hay reranker mở qua SSH tunnel trên máy thì
  đặt `LLM_BASE_URL` / `RERANKER_URL` trong `.env` thành `http://host.docker.internal:<cổng>`;
  endpoint công khai của pod GPU thì giữ nguyên.
- Trọng số BGE-M3 và reranker không nằm trong image: compose gắn cache Hugging Face của máy
  (`~/.cache/huggingface`, đổi bằng `HF_CACHE_DIR`) vào `/cache/hf`. Container chạy uid 1000.
- Giao diện Next.js (`web/`, profile `ui`) gọi API trong container bằng
  `API_URL=http://api:8090 docker compose -f docker/docker-compose.yml --profile ui up -d --build ui`.

**Image trên GHCR (CD, deviation #27).** Mỗi lần CI trên `main` xanh, workflow `.github/workflows/cd.yml`
build và đẩy `ghcr.io/qhuyitb/lawrag-api` và `ghcr.io/qhuyitb/lawrag-web`, tag `latest` và
`sha-<7 ký tự commit>`. Chạy tay được ở tab Actions (workflow_dispatch). Không deploy đi đâu: máy
demo `docker pull` image về (package GHCR mặc định private, cần `docker login ghcr.io` bằng token có
quyền `read:packages`, hoặc đổi package sang public trên GitHub).

### 3.9. Chạy giao diện Next.js (GĐ 5)

App Next.js ở `web/` gọi backend của mục 3.8 qua route proxy cùng origin; chi tiết ở
[web/README.md](../web/README.md). Cần Node ≥ 22.18. Máy có ổ C đầy thì đặt cache npm sang ổ khác
trước: `npm config set cache D:\datn\.npm-cache`.

```bash
make api                         # backend ở 127.0.0.1:8090 (mục 3.8)
cd web
npm ci                           # lần đầu, cài theo package-lock.json (~450 MB node_modules)
cp .env.example .env.local       # API_URL=http://127.0.0.1:8090
npm run dev                      # http://localhost:3000; cổng bận thì Next tự chọn 3001
```

Chạy bằng Docker (image Node build Next.js, service `ui` trong profile `ui` nên `make up` không
build nó):

```bash
docker compose -f docker/docker-compose.yml --profile ui up -d --build ui
# http://127.0.0.1:3000; container gọi backend trên máy qua host.docker.internal:8090
# đổi cổng: UI_PORT=3001; đổi backend: API_URL=http://...
```

Trên Linux, `host.docker.internal` trỏ vào địa chỉ của Docker bridge (thường `172.17.0.1`), không
phải `127.0.0.1`, nên backend chạy bằng `make api` (mặc định `API_HOST=127.0.0.1`) không nhận kết
nối từ container và giao diện báo lỗi 502 ở mọi câu hỏi. Windows và macOS (Docker Desktop) không gặp
vì Docker Desktop tự chuyển tiếp vào `127.0.0.1` (review #133 W1):

```bash
make api API_HOST=0.0.0.0        # backend nghe mọi địa chỉ, container gọi được qua bridge
# Chặn cổng 8090 với mạng ngoài, chỉ mở cho mạng Docker (ufw; firewalld làm tương tự):
sudo ufw allow from 172.16.0.0/12 to any port 8090 proto tcp
sudo ufw deny 8090/tcp
curl -s http://172.17.0.1:8090/health   # từ máy: {"status":"ok"}
docker compose -f docker/docker-compose.yml --profile ui exec ui \
  node -e "fetch('http://host.docker.internal:8090/health').then(r=>r.text()).then(console.log)"
```

Không có tường lửa thì `0.0.0.0` mở API cho cả mạng LAN (kể cả `/admin/*`, chỉ còn lớp đăng nhập
chặn), nên đừng bỏ bước `ufw`. Demo qua Cloudflare Tunnel không cần mở thêm gì: tunnel trỏ vào cổng
3000 của giao diện, giao diện gọi backend trong máy.

Kiểm tra đúng, thử tay trên trình duyệt:

1. Trang chủ `/` có ô hỏi nhanh, số liệu kho, chủ đề thường gặp; gõ câu hỏi rồi Enter thì sang
   khung chat `/chat` và câu hỏi được gửi luôn. Khung chat `/chat` có dòng cảnh báo "không thay thế tư vấn pháp lý của luật sư". Hỏi một câu: các bước hiện
   dần (phân tích câu hỏi, tra cứu văn bản kèm tham số, lọc hiệu lực, đánh giá ngữ cảnh, sinh, kiểm
   trích dẫn), rồi câu trả lời với thẻ trích dẫn: số hiệu, Điều/Khoản, đoạn nguyên văn, nhãn hiệu lực,
   "Đã kiểm trích dẫn", link vbpl.vn.
2. GPU tắt: câu hỏi nhận "Hệ thống tạm thời chưa trả lời được: không gọi được LLM…", trang không
   treo.
3. Câu mơ hồ làm Agent dừng hỏi lại: ô nhập đổi thành "Gửi bổ sung"; gửi chi tiết thì Agent tìm tiếp.
4. Tài khoản: `/register` tạo tài khoản (mật khẩu ngắn hơn 8 ký tự hay hai lần nhập không khớp thì
   báo lỗi ngay), xong là đã đăng nhập, header hiện tên kèm "Hồ sơ" và "Đăng xuất". `/profile` sửa
   tên hiển thị và đổi mật khẩu (sai mật khẩu hiện tại báo "Mật khẩu hiện tại không đúng"). Đăng xuất
   rồi đăng nhập lại bằng mật khẩu mới. Form đăng ký có đoạn thông báo xử lý dữ liệu: chưa tích "Tôi đã
   đọc và đồng ý" thì nút "Đăng ký" bị vô hiệu. Xóa tài khoản: avatar > Thông tin cá nhân > tab "Xóa tài
   khoản" (hoặc `/profile`), nhập mật khẩu và tích xác nhận; xong là về trang chủ ở trạng thái khách, đăng
   nhập lại bằng tài khoản đó báo sai thông tin. Tài khoản admin chỉ thấy hướng dẫn thu hồi quyền trước.
   Mở `/documents/999999999` (mã không có trong kho) phải ra "Không tìm thấy văn bản" với HTTP 404
   (`curl -I http://localhost:3000/documents/999999999`).
5. Lịch sử hội thoại: đã đăng nhập thì khung chat `/chat` có thanh bên. Hỏi một câu là hội thoại hiện trong
   thanh bên; "+ Hội thoại mới" rồi bấm lại hội thoại cũ thì các lượt cũ hiện lại và hỏi tiếp được;
   nút × xóa hội thoại. Khách (chưa đăng nhập) không có thanh bên, có dòng nhắc đăng nhập để lưu.
6. Quản trị: cấp quyền bằng `make create-admin EMAIL=ban@example.com`. `make api` truyền `INDEX_ID` (mặc
   định trong `Makefile`, đổi bằng `make api INDEX_ID=...`) để mục Hệ thống hiện đúng mã chỉ mục. Mở `http://localhost:3000/admin`: chưa
   đăng nhập thì chuyển sang `/admin/login?next=/admin`, đăng nhập xong về đúng trang. Header trang công
   khai không có tab "Quản trị" (admin vào bằng menu avatar > "Trang quản trị"). Tài khoản thường đăng
   nhập ở `/admin/login` thì báo "không có quyền quản trị".
   - *Tổng quan*: đổi 7/30 ngày (URL có `?days=30`), bấm một cột "Kết quả theo ngày" mở mục Câu hỏi
     lọc đúng ngày đó. DB chưa có câu hỏi thì các ô hiện "—" và biểu đồ ghi "Chưa có câu hỏi".
   - *Câu hỏi*: lọc ngày, kết quả, đánh giá; tìm `100%` chỉ ra câu có "100%"; bấm câu mở khung chi tiết
     (câu trả lời, trích dẫn, số liệu xử lý); tải lại trang vẫn giữ bộ lọc và khung đang mở.
   - *Câu chưa trả lời được*: mặc định chỉ thiếu văn bản và truy xuất trượt; mở chi tiết, "Đánh dấu đã
     xử lý" với ghi chú mẫu; chọn hai dòng rồi "Xử lý 2 câu đã chọn"; tab "Đã xử lý" > "Mở lại". Số trên
     sidebar giảm tương ứng; "Xuất CSV" tải file mở được bằng Excel.
   - *Người dùng*: "Khóa" mở hộp thoại, nút xác nhận chỉ bật khi đã ghi lý do; người bị khóa đăng nhập
     lại thì báo "Tài khoản đã bị khóa"; "Mở khóa" trả lại. Nút khóa tắt ở dòng của mình và của quản trị viên.
   - *Văn bản*: bấm tên mở khung chi tiết; "Ngừng dùng" (bắt buộc lý do) thì có nhãn "Đã ngừng dùng" và
     Agent không trích dẫn nữa; "Dùng lại" trả lại.
   - *Nhật ký*: có đủ dòng cho các thao tác trên. *Hệ thống*: dịch vụ, kho dữ liệu, mã chỉ mục.
   - Thu hẹp cửa sổ dưới 768px: sidebar thành ngăn kéo (nút ở góc trái), bảng thành thẻ, không cuộn ngang.

Kiểm tra trước khi commit (CI chạy y hệt trong job `web`):

```bash
cd web
npm run lint && npm run typecheck && npm test && npm run build
```

Demo ra Internet: `cloudflared tunnel --url http://127.0.0.1:3000`, backend chạy với
`API_TRUST_PROXY_HEADERS=true` (rate limit đếm theo IP người hỏi do Cloudflare gắn) và đã cấp ít
nhất một tài khoản quản trị bằng `make create-admin`.

**Bắt buộc bật `API_TRUST_PROXY_HEADERS=true` khi demo đông người.** Không bật thì backend chỉ thấy
IP của proxy Next, mọi người dùng chung một IP: giới hạn "10 lần đăng nhập mỗi 5 phút mỗi IP" thành
10 lần cho cả hệ thống, người thứ 11 đăng nhập trong 5 phút bị chặn; khách cũng chung giới hạn
câu hỏi. Chạy local một mình thì để `false` cũng được. Chỉ bật khi backend nghe ở `127.0.0.1` (không
mở cổng ra mạng), không thì ai cũng giả được IP.

**Email: xác minh tài khoản, quên mật khẩu, xác nhận góp ý.** Mặc định `AUTH_EMAIL_VERIFICATION=true`:
đăng ký xong phải bấm link trong mail mới đăng nhập được. Cách bật gửi mail từng bước (cập nhật cơ sở
dữ liệu, chọn không gửi / Mailpit / Gmail, `WEB_BASE_URL`, các luồng cần thử, lỗi hay gặp) ở
[`docs/huong-dan-cai-dat-email.md`](huong-dan-cai-dat-email.md). Tóm tắt:

- `MAIL_BACKEND=log` (mặc định): không gửi, link in ra log của API.
- Mailpit khi dev: `make mail-up`, `MAIL_BACKEND=smtp`, `SMTP_HOST=localhost`, `SMTP_PORT=1025`,
  `SMTP_SECURITY=none`; hộp thư ở http://localhost:8025.
- Gmail khi demo: mật khẩu ứng dụng của Gmail, `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`,
  `SMTP_SECURITY=starttls`, `WEB_BASE_URL=<URL tunnel>`.

Tài khoản tạo trước khi có xác minh (migration `a7c3e91d4b2f`) và admin cấp bằng `make create-admin`
được coi như đã xác minh. Đo tải hay chạy thử không cần mail thì đặt `AUTH_EMAIL_VERIFICATION=false`.

Người dùng quên mật khẩu tự đặt lại bằng "Quên mật khẩu?" khi đã cấu hình mail. Chưa cấu hình mail
thì quản trị viên chạy `make reset-password EMAIL=...` trên máy chủ, nhập mật khẩu mới rồi báo cho
người dùng. Lệnh đăng xuất mọi phiên của tài khoản đó, không đổi vai trò, không mở khóa.

### 3.10. Đo tải: Prometheus, Grafana, Locust (GĐ 5–6, deviation #24)

Chỉ bật trong buổi đo, cần GPU đang chạy vLLM (số đo khi GPU tắt chỉ là 503). Máy 15 GB RAM: tắt
Airflow và ứng dụng nặng khác trước khi đo; API nạp BGE-M3 và reranker ở câu đầu (~1,2 GB).

```bash
make up && make migrate
make monitoring-up VLLM_METRICS=http://<ip>:<cổng>   # Prometheus 127.0.0.1:9090, Grafana 127.0.0.1:3001
make loadtest-api CACHE=false         # API trong container: rate limit, HITL, Langfuse tắt; cache truy xuất tắt
curl -s localhost:8090/ready          # llm phải ok trước khi đo
make loadtest USERS=1 TIME=5m CACHE=false   # lặp với USERS=2, 4, 8...; LOADTEST_ENDPOINT=stream để đo /stream
make loadtest-api CACHE=true && make loadtest USERS=1 TIME=5m CACHE=true   # rồi đo lại với cache
make monitoring-down && make api-down # xong buổi; `make api-up` lại nếu cần API bình thường
```

- `VLLM_METRICS`: địa chỉ vLLM mà container Prometheus tới được. Vast: IP public và cổng public của
  cổng 8000. SSH tunnel trên máy thì tunnel phải bind `0.0.0.0` (`ssh -L 0.0.0.0:8000:localhost:8000
  ...`) và dùng `http://host.docker.internal:8000`. Có `https://` thì scrape bằng HTTPS. Để trống thì
  chỉ đo API. Kiểm ở `http://localhost:9090/targets`: `api` và `vllm` phải `UP`.
- `make loadtest-api` ghép `docker/docker-compose.loadtest.yml` vào service `api`: mọi request Locust đi
  từ một IP nên rate limit phải tắt; HITL tắt như khi đánh giá (Locust không trả lời câu hỏi lại);
  khóa Langfuse để trống để không đẩy hàng nghìn trace lên gói Hobby.
- Mỗi lượt `make loadtest` ghi `docs/results/loadtest/<LABEL>-u<USERS>_stats.csv` (và `_failures`,
  `_stats_history`), `LABEL` mặc định `<ngày>-<endpoint>`, rồi gộp mọi lượt thành
  `docs/results/loadtest/summary.md` (p50/p95 độ trễ, câu/phút, số lỗi theo số user). Câu hỏi lấy
  ngẫu nhiên từ split dev (61 câu, đủ 5 nhóm), mỗi câu một phiên mới.
- Grafana mở thẳng dashboard `lawrag: đo tải`: độ trễ một câu p50/p95 (`lawrag_question_seconds`, đo
  cả `/stream` tới câu trả lời cuối), câu theo outcome, request theo route và mã trả về; phía vLLM
  request đang chạy/chờ, TTFT p50/p95, token/s, prefix cache hit rate (deviation #21), KV cache.
- Có và không cache: `CACHE` bật/tắt cache ứng viên truy xuất và embedding câu hỏi (`CACHE_ENABLED`,
  `retrieval/cache.py`, cần branch `feature/retrieval-cache`) và đi vào nhãn file kết quả
  (`<ngày>-<endpoint>-cache-<true|false>-u<N>`). Cache nằm ở Redis, sống `CACHE_TTL_S` giây; muốn đo
  lại từ cache trống thì `docker compose -f docker/docker-compose.yml restart redis` (Redis không lưu đĩa).
  Bộ dev chỉ 61 câu nên chạy vài phút là các câu lặp lại: số "có cache" là trường hợp câu hỏi lặp.

### 3.11. Dữ liệu thật cho trang quản trị (GĐ 6)

Hỏi thật qua API để các trang `/admin` có dữ liệu chụp màn hình cho báo cáo; script chỉ gọi endpoint
công khai, không ghi thẳng vào database. Cần GPU đang chạy vLLM và API **bình thường** (`make api` hoặc
`make api-up`): HITL bật để có câu hỏi lại, không dùng `make loadtest-api` (nó tắt HITL). API phải
chạy với `AUTH_EMAIL_VERIFICATION=false` (tài khoản thử dùng email `@example.com`, không nhận được mail
xác minh); còn bật thì script dừng ngay ở bước đăng ký.

```bash
make admin-traffic ARGS=--dry-run     # in 48 phiên / 50 câu sẽ hỏi, không gọi API
curl -s localhost:8090/ready          # llm phải ok
make admin-traffic                    # khoảng 25 s mỗi câu; ARGS="--seed 1" để chọn bộ câu khác
```

- Đăng ký 3 tài khoản `nguoidung<N>.<YYYYMMDDHHMM>@example.com`, mật khẩu ngẫu nhiên in ở cuối (không
  lưu vào file); vài câu hỏi với tư cách khách (tối đa 4, dưới hạn mức khách 5 câu một ngày).
- 50 câu: 28 câu có căn cứ (7 câu mỗi nhóm 1, 2, 3, 5), 6 câu ngoài phạm vi, 6 câu không căn cứ trong
  kho, 6 câu hỏi lại của `questions_hitl.jsonl` (5 câu bổ sung qua `/resume`, 1 câu bỏ dở), 2 cặp
  câu nối tiếp trên cùng phiên. Mỗi câu trả lời được đánh giá 👍/👎 theo nhãn bộ kiểm thử; mỗi người
  gửi một góp ý chung. Câu không trả lời được do graph tự ghi vào hàng đợi leo thang.
- Đầu ra: `data/admin_traffic/<YYYYMMDDHHMM>.jsonl` (mỗi lượt hỏi, bổ sung, đánh giá, góp ý một
  dòng) và bảng loại câu × outcome thực tế in ra màn hình. Đúng là khi bảng có đủ bốn outcome
  (`answered`, `clarify`, `refused`, `no_basis`) và dòng "Lỗi: 0"; lệnh thoát 1 nếu có lượt lỗi.
- Sau đó bấm từng trang `/admin` (tổng quan, câu hỏi, câu chưa trả lời được, phản hồi, văn bản, tài
  khoản và khóa/mở khóa một tài khoản thử, nhật ký, hệ thống).

---

### 3.8. Chấm chất lượng câu trả lời bằng judge Qwen3-32B (GĐ 6, deviation #79)

Judge mặc định (`JUDGE_BACKEND=qwen`) là Qwen3-32B-AWQ tự host: bật theo mục 3.7.4 (Modal hoặc Vast)
và export `JUDGE_BASE_URL`, `JUDGE_MODEL`, `JUDGE_API_KEY`. Muốn chạy lại kết quả Jev cũ thì
`JUDGE_BACKEND=jev` và `TYPESAFE_API_KEY` trong `.env`. Chỉ câu `answered` ngoài nhóm 4 được chấm.
Hai backend hỏi cùng các câu hỏi nguyên tử và tính chỉ số y hệt; Qwen trả phán quyết cứng (1/0)
thay cho xác suất, temperature 0.

```bash
# Thử một request, in phản hồi thô (không ghi file, không in key)
make eval-answers ARGS="check --file docs/results/baseline/agent-test-<giờ>.jsonl"
# Chấm (bị ngắt thì chạy lại đúng lệnh này: câu đã chấm được bỏ qua, câu lỗi hỏi lại tối đa 3 lần)
make eval-answers ARGS="score --file docs/results/baseline/agent-test-<giờ>.jsonl --workers 4"
make eval-answers ARGS="summary --file docs/results/baseline/agent-test-<giờ>.jsonl"   # dựng lại .md, không gọi judge
make eval-answers ARGS="compare --a <agent.jsonl> --b <baseline.jsonl>"
```

Đầu ra: `docs/results/judge/<run>.qwen-en.jsonl` (mỗi lần hỏi một dòng, không commit) và
`docs/results/judge/<run>.qwen-en.md`; `compare` ghi `<a>-vs-<b>.qwen-en.md`. Backend `jev` ghi
`.jev-en.*` như trước, hai judge không ghi đè nhau. Kiểm: mỗi ô bảng là
`trung bình (hợp lệ/đã hỏi)` và "đã hỏi" bằng số câu answered ngoài nhóm 4 của run; dòng
"Câu bỏ qua" khớp phân bố outcome của `make eval-citations`; "câu lỗi" bằng 0 sau khi chạy lại;
`compare` có cột "n ghép" nhỏ hơn hoặc bằng số câu hợp lệ của mỗi run.

Kiểm judge với người và chọn lời câu hỏi en/vi (bộ 30 câu gán nhãn tay), theo thứ tự:

```bash
# 1. Lập phiếu 30 câu phân tầng (không ghi đè file có sẵn)
make judge-sheet ARGS="--file docs/results/baseline/agent-test-<giờ>.jsonl --out data/testset/judge_labels.csv"
# 2. Chép thành data/testset/judge_labels_2.csv cho người thứ hai; hai người gán nhãn độc lập
# 3. Chấm riêng 30 câu đó, một lần với --lang en và một lần với --lang vi. File điểm tách khỏi
#    lần chấm cả run nhờ --out-dir; --ids nhận phiếu CSV có cột id hoặc file mỗi dòng một id
#    (id không có trong run được báo một dòng cảnh báo); `summary` nhận cùng cờ
make eval-answers ARGS="score --file docs/results/baseline/agent-test-<giờ>.jsonl --ids data/testset/judge_labels.csv --repeats 3 --out-dir docs/results/judge/labelled --lang en"
make eval-answers ARGS="score --file docs/results/baseline/agent-test-<giờ>.jsonl --ids data/testset/judge_labels.csv --repeats 3 --out-dir docs/results/judge/labelled --lang vi"
# 4. So judge với người (file điểm mang hậu tố của backend: `.qwen-*` hoặc `.jev-*`)
make judge-agree ARGS="--labels data/testset/judge_labels.csv --labels2 data/testset/judge_labels_2.csv \
  --scores docs/results/judge/labelled/agent-test-<giờ>.qwen-en.jsonl \
  --scores docs/results/judge/labelled/agent-test-<giờ>.qwen-vi.jsonl"
```

Đầu ra: phiếu CSV (UTF-8 có BOM, 30 câu phân tầng nhóm 1, 2, 3, 5, cột nhãn để trống: điền
`human_correctness` 0–4, `human_faithful` và `human_relevant` 0/1) và `docs/results/judge/agreement.md`.
Kiểm: mỗi mục ghi `n` và số câu chưa gán nhãn / Jev lỗi; có kappa, Spearman, tỉ lệ chấp nhận sai
(Jev nói có khi người nói không; "không có câu" nếu người không đánh dấu câu nào là 0) và mục
Người–người khi có `--labels2`.

So judge với độ đúng tất định trên mọi câu đã chấm (không cần nhãn người, không cần GPU). Tên file
run lấy từ trường `run_file` của dòng điểm judge, tìm trong `--run-dir`; `--questions` phải gồm mọi
file câu hỏi của các run (run HITL cần thêm `questions_hitl.jsonl`):

```bash
make judge-det ARGS="--scores docs/results/judge/node150-*.qwen-en.jsonl \
  --questions data/testset/questions.jsonl data/testset/questions_batch3.jsonl data/testset/questions_batch4.jsonl \
  data/testset/questions_multihop.jsonl data/testset/questions_nodes.jsonl data/testset/questions_hitl.jsonl \
  --out docs/results/judge/judge-vs-det-node150-20261214.md"
```

Đầu ra: bảng theo run, theo nhóm và danh sách câu lệch nhiều nhất. Judge nói đúng khi
`correctness_level` >= 3. Kiểm: dòng **gộp** có `n` bằng tổng số câu judge đã chấm của các run, và
dòng "Judge lỗi hoặc thiếu điểm" khớp số câu lỗi trong file `.md` của từng run.

## 4. Cơ sở dữ liệu và dịch vụ nền

Cần Docker. Bản đầy đủ gồm cài Docker, tạo khóa Langfuse Cloud, hình dạng collection Qdrant, sao lưu và sự cố hay gặp nằm ở
[docs/setup-ha-tang.md](setup-ha-tang.md); dưới đây chỉ là ba lệnh tối thiểu.

```bash
make up                                     # Qdrant, PostgreSQL, Redis
make migrate                                # tạo 19 bảng
make down                                   # dừng khi xong
```

| Dịch vụ | Chạy ở đâu | Dùng làm gì |
|---|---|---|
| Qdrant | Docker, cổng 6333 | vector dense + sparse, hybrid search |
| PostgreSQL | Docker, cổng 5432 | metadata, quan hệ văn bản, phiên, log, hàng đợi leo thang |
| Redis | Docker, cổng 6379 (chỉ `127.0.0.1`) | bộ đếm rate limit của API |
| Langfuse | Langfuse Cloud, khóa trong `.env` | trace từng bước của Agent, token, độ trễ |

Sửa schema thì sinh migration mới, làm được offline vì Alembic chạy autogenerate trên SQLite:

```bash
make migration M="add bang moi"
```

---

## 5. Cấu hình `.env`

Ba biến quyết định LLM chạy ở đâu; code không đổi giữa các môi trường.

Mọi khâu (dev, test, đánh giá, demo) trỏ vào vLLM tự host trên GPU thuê (deviation #38):

```ini
LLM_BASE_URL=http://<ip-pod>:8000/v1
LLM_MODEL=Qwen/Qwen3-14B-AWQ
LLM_API_KEY=EMPTY
LLM_PROVIDER_KIND=vllm
```

Chỉ ngày demo, khi pod GPU lỗi, mới đổi sang provider host sẵn bằng `make demo-fallback`
(deviation #23). Bộ giá trị đó nằm trong `.env.demo-fallback`, không dùng lúc dev hay đánh giá:

```ini
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_MODEL=qwen/qwen3-14b
LLM_API_KEY=sk-...
LLM_PROVIDER_KIND=openrouter
```

Không sửa `.env` để đổi qua lại. Cách đổi:

```bash
cp .env.demo-fallback.example .env.demo-fallback   # một lần, rồi điền LLM_API_KEY thật
make demo-fallback    # chép .env.demo-fallback thành .env.override, tạo lại container api
make demo-primary     # xóa .env.override, quay về vLLM trong .env
```

- `config.py` và service `api` của compose đọc `.env` trước, rồi `.env.override` nếu có. Biến trong
  `.env.override` thắng, nên chỉ cần ghi bốn biến endpoint. Temperature, seed, max_tokens giữ trong
  `.env` để hai chế độ sinh cùng cấu hình.
- Có file `.env.override` nghĩa là đang chạy dự phòng.
- API chạy bằng `make api` (không phải container) thì phải dừng và chạy lại tay.
- `make demo-fallback` từ chối chạy khi `.env.demo-fallback` thiếu hoặc khóa còn là `changeme`.
- Xong lệnh in `/ready`: dòng `llm` phải là `ok` với tên mô hình của endpoint mới.

Sau khi đổi endpoint, kiểm nó dùng được cho Agent chưa:

```bash
make llm-check
```

Đầu ra mong đợi là bốn dòng `[PASS]` (`chat`, `thinking_off`, `structured`, `tool_call`) và dòng
cuối `4/4 phép thử đạt`; mã thoát 1 nếu có phép thử trượt. `thinking_off` trượt nghĩa là
`LLM_PROVIDER_KIND` không khớp nơi chạy; `tool_call` trượt trên vLLM thường do thiếu cờ
`--enable-auto-tool-choice --tool-call-parser hermes`. Ghi kết quả vào `docs/notes/llm-setup.md`.

Khóa Langfuse Cloud (`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` theo vùng EU hoặc US
của project) kiểm bằng:

```bash
make langfuse-check
```

Mong đợi `host: ...` rồi `OK: khóa Langfuse hợp lệ`; thiếu khóa thì mã 1 (graph vẫn chạy, không trace),
khóa sai hoặc nhầm vùng thì mã 2. Lệnh không in khóa. Chạy trước mỗi buổi GPU để trace của
`make baseline-dev` lên được Cloud.

Các biến khác đáng chú ý: `SNAPSHOT_DATE` (ngày chụp kho, đi vào mọi chunk; trống = hôm nay giờ Việt Nam),
`HITL_ENABLED` (tắt khi chạy đánh giá tự động), `MAX_ITERATIONS` và `MAX_TOOL_CALLS_TOTAL`
(ngân sách gọi tool), `POSTGRES_DSN`, `QDRANT_URL`. Backend API (mục 3.8) đọc thêm
`REDIS_URL`, `RATE_LIMIT_QUESTIONS`, `RATE_LIMIT_PER_IP`, `RATE_LIMIT_WINDOW_S`,
`API_TRUST_PROXY_HEADERS` (chỉ `true` khi API nhận request qua Cloudflare Tunnel).

---

## 6. Làm việc trên máy không có mạng hoặc không có Docker

Phần lớn công việc vẫn chạy được:

```bash
make lint test                 # toàn bộ test là offline, dùng gateway giả và fixture HTML
make process                   # nếu đã có sẵn data/raw từ lần crawl trước
make migration M="..."         # autogenerate trên SQLite, không cần PostgreSQL
```

Bốn thứ **không** chạy được nếu thiếu mạng: `gateway-check`, `discover`, `crawl`, và `delta` ở
chế độ mặc định. Riêng `delta --old <manifest cũ>` so hai file manifest nên vẫn chạy offline.
Bốn thứ không chạy được nếu thiếu Docker: `make up`, `make migrate`, `make index` (cần
Qdrant) và `make load-db` (cần PostgreSQL). `make reindex` gộp cả hai nên cũng cần Docker.
Mọi lệnh chạy chỉ dùng dữ liệu thật và dịch vụ thật; không thay PostgreSQL bằng SQLite hay
Qdrant bằng bản `:memory:` (hai bản đó chỉ dùng trong test offline).

---

## 7. Quy trình thường ngày khi viết code

```bash
git checkout -b feature/<ten-viec>
# sửa code
make format
make lint test
git commit -m "feat(<scope>): ..."   # tiếng Anh, <type>(<scope>): mô tả ngắn, xem CLAUDE.md
git checkout main && git merge --ff-only feature/<ten-viec>
```

`make test` chỉ chạy test offline, đúng tập mà CI chạy. `make test-all` chạy thêm test mang
marker `models`, `integration`, `llm` khi máy có mô hình, Docker hoặc endpoint LLM; quy ước
marker ở `tests/README.md`.

Quy ước đầy đủ nằm trong `CLAUDE.md`.

---

## 8. Sự cố hay gặp

| Triệu chứng | Nguyên nhân | Cách xử lý |
|---|---|---|
| Gateway trả 403 | thiếu header `Referer` hoặc User-Agent giống trình duyệt | đang có sẵn trong `vbpl/client.py`, đừng gọi requests trực tiếp |
| `HTTP 400 invalid.document.entity.not.found` | văn bản đã bị gỡ nhưng còn văn bản khác trích dẫn | bình thường, id được ghi vào `failed_ids.txt`, không retry |
| `UnknownCodeError` | nguồn có mã quan hệ hoặc mã hiệu lực mới | kiểm chứng trên giao diện vbpl.vn rồi thêm vào `vbpl/vocab.py`, đừng gán nhãn mặc định |
| `parser_issues.txt` đầy dòng "nhảy cóc" | văn bản dùng HTML cũ, đi đường parser dự phòng | xem cột thứ ba, nếu là `fallback` thì đối chiếu tay |
| `pip install` báo lỗi PEP 668 | đang cài vào Python hệ thống | dùng `.venv/bin/pip`, không dùng `pip` trần |
| `make up` không chạy | chưa có Docker | bỏ qua, phần offline vẫn làm được (mục 6) |


## Vá công thức bị mất (`make formula-audit`, deviation #71)

vbpl để nhiều công thức dạng ảnh nhúng (bước làm sạch bỏ ảnh) hoặc không có trong HTML, chunk còn lại dạng
"…được tính như sau: Trong đó: …". Công thức gõ lại từ bản chính thức nằm trong
`src/lawrag/processing/formula_patches.py` (mỗi dòng có nguồn, trang, người gõ, người duyệt) và được chèn lúc
`parse_document`, raw giữ nguyên.

```bash
make formula-audit                                   # -> data/processed/formula_audit.md
make formula-audit ARGS="--out docs/notes/formula-patches.md"   # bản danh sách việc cần vá (có commit)
```

Thêm hoặc sửa công thức xong, áp vào kho (CPU đủ, chỉ nhúng lại văn bản có công thức mới):

```bash
make process && make knowledge && make load-db       # chunk và bảng PostgreSQL có công thức
.venv/bin/python -m lawrag.processing.indexer --doc-id 152668   # nhúng lại văn bản đã vá, xóa point cũ
make formula-cards-check                              # thẻ công thức vẫn khớp chunk đã đổi
make testset                                          # nhãn vẫn khớp kho (chunk_id có thể đổi khi Điều bị tách)
```

Kiểm: `make formula-audit` in số công thức đã vá và số chỗ còn nghi mất; `indexer --doc-id` in "xóa N point cũ"
(145/2020: Điều 57 dài quá 3.000 ký tự sau khi vá nên tách xuống Khoản, point `152668:57` bị xóa, thêm
`152668:57:dau`, `:57:1`, `:57:2`); tìm "tiền lương làm thêm giờ vào ban đêm" bằng `make search` thấy công thức.
Đổi index thì đẩy bản mới lên HF (`make index-push` với `INDEX_ID` mới) để người khác `make data-pull` ra đúng.
