# Hướng dẫn chạy

Tài liệu này đi từ máy trắng tới lúc có kho dữ liệu. Mỗi bước ghi rõ **cần gì** (mạng, docker,
GPU), **chạy lệnh nào**, **sinh ra file gì**, và **kiểm tra thế nào để biết là đúng**.

Tổng quan từng package nằm ở README.md trong chính package đó, xem `src/lawrag/README.md`.

---

## 0. Yêu cầu

| Bước | Cần mạng | Cần Docker | Cần GPU |
|---|---|---|---|
| Cài đặt, lint, test | có (lần đầu) | không | không |
| Thu thập dữ liệu (`discover`, `crawl`) | có | không | không |
| Xử lý dữ liệu (`process`) | không | không | không |
| Cơ sở dữ liệu và migration | không | có | không |
| Đánh chỉ mục (`reindex`) | có (tải mô hình lần đầu) | có (Qdrant) | không (CPU chạy được) |
| Chạy Agent, đánh giá, demo | có | có | có (hoặc API provider) |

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
make discover                                        # phải chạy hết một lượt
.venv/bin/python -m lawrag.vbpl.crawler --limit 20   # thử 20 văn bản
make crawl                                           # rồi tải hết, dừng giữa chừng vẫn resume được
make delta                                           # về sau, khi muốn biết nguồn đã đổi gì
```

`crawl` resume được: file `docs/{id}.json` đã có chính là điểm đánh dấu, lần chạy sau chỉ tải
phần còn thiếu. `discover` thì **không**, xem mục 2.2.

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
make discover
```

Đi từ các luật gốc trong `data/testset/document_list.csv` (dòng có `role` là `seed` hoặc
`seed-old`), lần theo quan hệ văn bản cho tới khi hội tụ.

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
.venv/bin/python -m lawrag.vbpl.discover --max-depth 2 --max-docs 500
```

`--max-docs` là **cầu dao an toàn**, không phải giới hạn phạm vi. Nếu chạm nó thì kết quả bị cắt
cụt mà không báo lỗi, nên luôn đặt cao hơn hẳn số văn bản đang có.

Kiểm tra:

```bash
wc -l data/raw/discovered.jsonl
.venv/bin/python -c "
import json,collections
rows=[json.loads(l) for l in open('data/raw/discovered.jsonl')]
print('theo depth:', collections.Counter(r['depth'] for r in rows))
print('theo mã quan hệ:', collections.Counter(r['via_code'] for r in rows))
"
```

Con số này phải ghi vào `docs/notes/worklog.md` và cập nhật dòng 6 của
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

### 2.4. Kiểm tra nguồn đã đổi gì (chạy lại định kỳ)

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

Không gọi mạng. Đọc `data/raw/docs/*.json`, làm sạch HTML, tách Điều và Khoản, rồi chunk.

Sinh ra:

| File | Nội dung |
|---|---|
| `data/processed/chunks.jsonl` | mỗi chunk một dòng, dùng cho bước đánh chỉ mục |
| `data/processed/parser_report.jsonl` | mỗi văn bản một dòng: số Điều, số Khoản, có dùng parser dự phòng không |
| `data/processed/parser_issues.txt` | chỉ những văn bản có cảnh báo, dạng dễ đọc |

Tùy chọn: `--doc-ids 139264`, `--limit 20`, `--max-article-chars 3000`.

Lệnh này ghi đè toàn bộ đầu ra mỗi lần chạy, vì nó là hàm thuần từ `data/raw`. Đổi logic parse
thì chạy lại, **không phải crawl lại**.

Kiểm tra:

```bash
wc -l data/processed/chunks.jsonl
cat data/processed/parser_issues.txt       # văn bản nào số Điều nhảy cóc, Điều nào không có số
```

Sau đó mở tay 5 văn bản mẫu (1 luật, 2 nghị định, 2 thông tư) đối chiếu với trang gốc trên
vbpl.vn, ghi lỗi vào `docs/notes/parser-issues.md`.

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

```
collection 'labor_law': vừa tạo
  đã nạp 500 chunk
  ...
chunk đã nạp: <N> <- data/processed/chunks.jsonl
point trong collection 'labor_law': <N>
```

Hai số cuối phải bằng nhau và bằng `wc -l data/processed/chunks.jsonl`. Kiểm tra thêm bằng
giao diện Qdrant tại `http://localhost:6333/dashboard`, collection phải có hai vector `dense`
(1024 chiều) và `sparse`. Thời gian trên CPU: ghi lại số đo thật vào
`docs/notes/retrieval-results.md` khi chạy lần đầu.

### 3.3. Nạp kho tri thức vào PostgreSQL

```bash
make migrate     # một lần, tạo 10 bảng (mục 4)
make load-db
```

Không cần mô hình, chạy vài giây. Đọc `data/raw` và ba file của `make knowledge`, ghi 7 bảng kho
tri thức; ba bảng vận hành (`sessions`, `query_logs`, `escalations`) không bị đụng. Nạp lại
nhiều lần là ghi đè theo `doc_id`, không sinh bản trùng. Mong đợi in ra số dòng từng bảng:

```
documents: <số văn bản>
articles: <số Điều>
clauses: <số Khoản>
doc_relations: <số cạnh>
article_status: <số sự kiện hiệu lực>
definitions: <số thuật ngữ>
```

`documents` phải bằng số file trong `data/raw/docs/`, `definitions` bằng
`wc -l data/processed/definitions.jsonl`. Kiểm tra nhanh bằng psql:

```bash
docker compose -f docker/docker-compose.yml exec postgres \
  psql -U lawrag -c "SELECT doc_num, eff_status_code, validity_conflict FROM documents ORDER BY doc_num;"
```

Muốn thử lệnh mà không có PostgreSQL: `--dsn sqlite:///tmp.sqlite` sau khi tạo bảng bằng
`ALEMBIC_URL=sqlite:///tmp.sqlite .venv/bin/alembic upgrade head`.

### 3.4. Chạy lại toàn bộ từ `data/raw`

```bash
make reindex     # = process -> knowledge -> index --recreate -> load-db
```

Dùng khi đổi logic parser/chunker hoặc sau `make crawl` lần nữa. Cần cả Qdrant lẫn PostgreSQL
đang chạy. Không crawl lại, không đụng `data/raw`.

### 3.5. Thống kê kho

```bash
make stats
```

Không cần mô hình hay Docker, đọc `data/processed` và `manifest.jsonl`, ghi
`docs/notes/corpus-stats.md` (bảng Markdown để dán vào báo cáo). Chạy lại sau mỗi lần
`make process`; file này sinh tự động, không sửa tay. Kiểm tra: dòng "Văn bản" phải bằng số file
trong `data/raw/docs/`, dòng "Chunk" bằng `wc -l data/processed/chunks.jsonl`.

### 3.6. Bộ kiểm thử và đo truy xuất (GĐ 2–3)

```bash
make titles LIMIT=20                      # (cần LLM) tiêu đề tạm cho Điều không tiêu đề, rồi make index lại
make draft-questions DOC_IDS="139264" LIMIT=30   # (cần LLM + kho đã index) bản nháp nhóm 1–2
make testset-check                        # kiểm schema data/testset/questions.jsonl
make testset-split                        # gán dev/test (25/75, phân tầng theo nhóm, seed 42)
make eval-retrieval                       # Recall@k / MRR / nDCG, cấu hình hybrid, split dev
make eval-retrieval CONFIG=semantic       # so sánh: semantic | sparse | hybrid
```

Schema câu hỏi và ràng buộc xem `src/lawrag/eval/README.md`. `testset-check` in bảng số câu
theo nhóm và theo split; `eval-retrieval` cần kho đã `make index`, in bảng theo nhóm ra màn hình
(dán vào `docs/notes/retrieval-results.md`) và ghi chi tiết từng câu vào
`docs/results/retrieval-<config>-<split>.json`. Chỉ chạy `SPLIT=test` một lần khi đã chốt tham
số trên dev.

---

## 4. Cơ sở dữ liệu và dịch vụ nền

Cần Docker. Bản đầy đủ gồm cài Docker, tạo khóa Langfuse, hình dạng collection Qdrant, sao lưu và sự cố hay gặp nằm ở
[docs/setup-ha-tang.md](setup-ha-tang.md); dưới đây chỉ là bốn lệnh tối thiểu.

```bash
make up                                     # Qdrant, PostgreSQL, Langfuse
docker compose -f docker/docker-compose.yml exec postgres \
  psql -U lawrag -c "CREATE DATABASE langfuse;"     # chỉ lần đầu
make migrate                                # tạo 10 bảng
make down                                   # dừng khi xong
```

| Dịch vụ | Cổng | Dùng làm gì |
|---|---|---|
| Qdrant | 6333 | vector dense + sparse, hybrid search |
| PostgreSQL | 5432 | metadata, quan hệ văn bản, phiên, log, hàng đợi leo thang |
| Langfuse | 3000 | trace từng bước của Agent, token, độ trễ |

Sửa schema thì sinh migration mới, làm được offline vì Alembic chạy autogenerate trên SQLite:

```bash
make migration M="add bang moi"
```

---

## 4a. Hỏi thử Agent và chạy API (GĐ 4–5)

Cần đủ ba thứ: `.env` có `LLM_BASE_URL` / `LLM_MODEL` / `LLM_API_KEY` / `LLM_PROVIDER_KIND` trỏ
vào provider (dev) hoặc vLLM (demo), Qdrant đã `make index`, PostgreSQL đã `make migrate` +
`make load-db`, và nhóm phụ thuộc `models`.

```bash
make ask Q="Người lao động làm thêm giờ ngày lễ được trả ít nhất bao nhiêu?"
```

In từng bước (hiểu câu hỏi → truy xuất → lọc hiệu lực → chấm → soạn → kiểm trích dẫn → tự kiểm)
rồi `[answered] <ms> ms, <n> lượt tool` và câu trả lời có mục "Căn cứ". Nếu Agent hỏi lại thì in
câu hỏi kèm lệnh `--resume <thread_id>`. Mỗi câu ghi một dòng vào bảng `query_logs`; câu
`no_basis` thêm một dòng `escalations`. Checkpoint lưu ở `data/checkpoints.sqlite`.

Chạy backend:

```bash
make api          # http://localhost:8080/docs
curl -s localhost:8080/health
curl -s localhost:8080/status | jq
curl -s localhost:8080/invoke -H 'content-type: application/json' \
  -d '{"question": "Trợ cấp thôi việc tính thế nào?"}' | jq '.outcome, .citations[].citation'
```

`make api` khởi động được cả khi LLM / Qdrant tắt: `/health` báo `llm_ready: false`, `/invoke`
trả 503 kèm lỗi, `/status` và `/escalations` vẫn chạy (chỉ cần PostgreSQL). Khi chạy đánh giá
đặt `HITL_ENABLED=false`; cấu hình ablation dùng `SELF_CRITIQUE_ENABLED=false`,
`MAX_ITERATIONS=1`, hoặc `python -m lawrag.api.cli --baseline`.

Giao diện (cửa sổ khác, backend phải đang chạy):

```bash
make ui           # http://localhost:8501; trang "Quan tri" ở thanh bên
```

Kiểm tra: hỏi một câu, khung "Đang xử lý…" hiện từng bước rồi câu trả lời có mục Trích dẫn (mở ra
thấy nguyên văn và link vbpl.vn). Trang quản trị phải hiện đúng số văn bản như `make load-db` in
ra và danh sách leo thang sau khi hỏi một câu ngoài kho.

## 4b. Đánh giá (GĐ 6)

Cần bộ câu hỏi đã chia dev/test (mục 3.6) và LLM như mục 4a. Ba bước, mỗi bước một lệnh:

```bash
make run-agent CONFIG=agentic SPLIT=dev                        # chạy Agent, ghi docs/results/run-agentic-dev.jsonl
make eval-citation RUN=docs/results/run-agentic-dev.jsonl      # độ đo tất định, in bảng theo nhóm
make eval-answer RUN=docs/results/run-agentic-dev.jsonl LIMIT=20   # judge Qwen3-32B, thử 20 câu trước
```

`run-agent` in `<config>: <n> câu, <k> lỗi`; số lỗi phải là 0, lỗi từng câu nằm trong cột `error`
của file jsonl. `eval-citation` in bảng có cột đúng outcome, route, cit. P / cit. R, từ chối, số
đúng, p50/p95; với bộ dev đầu tiên thì cit. R của nhóm 1 phải cao hơn hẳn nhóm 2 (nhóm 2 là
multi-hop). `eval-answer` cần `JUDGE_BASE_URL` trỏ vào vLLM Qwen3-32B (card 48 GB); chấm 20 câu
rồi so tay trước khi chạy cả bộ. Sáu cấu hình ablation chạy trên `SPLIT=test` một lần duy nhất
khi đã chốt tham số, tên cấu hình xem `src/lawrag/eval/README.md`.

---

## 5. Cấu hình `.env`

Ba biến quyết định LLM chạy ở đâu; code không đổi giữa các môi trường.

Khi phát triển, gọi mô hình host sẵn:

```ini
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_MODEL=qwen/qwen3-14b
LLM_API_KEY=sk-...
LLM_PROVIDER_KIND=openrouter
```

Khi đánh giá và demo, trỏ vào vLLM tự host trên GPU thuê:

```ini
LLM_BASE_URL=http://<ip-pod>:8000/v1
LLM_MODEL=Qwen/Qwen3-14B-AWQ
LLM_API_KEY=EMPTY
LLM_PROVIDER_KIND=vllm
```

Các biến khác đáng chú ý: `SNAPSHOT_DATE` (ngày chụp kho, đi vào mọi chunk),
`HITL_ENABLED` (tắt khi chạy đánh giá tự động), `MAX_ITERATIONS` và `MAX_TOOL_CALLS_TOTAL`
(ngân sách gọi tool), `POSTGRES_DSN`, `QDRANT_URL`.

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
Bốn thứ không chạy được nếu thiếu Docker: `make up`, `make migrate`, `make index` (cần Qdrant;
đặt `QDRANT_URL=":memory:"` thì chạy được nhưng chỉ mục mất khi tiến trình kết thúc, chỉ để thử
lệnh) và `make load-db` (cần PostgreSQL; thử được trên SQLite bằng `--dsn`, xem mục 3.3).
`make reindex` gộp cả hai nên cũng cần Docker.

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
