# `processing` — biến đổi dữ liệu offline

Đọc `data/raw`, sinh ra `data/processed`. **Không gọi mạng, không ghi vào `data/raw`.** Nhờ vậy
đổi logic là chạy lại, không phải crawl lại, và test chạy được ở bất cứ đâu.

## Các module

| Module | Việc |
|---|---|
| `cleaner.py` | Chuẩn hóa Unicode NFC, gộp khoảng trắng, bỏ đoạn trùng liền kề, bỏ bảng/style/script. Giữ nguyên `id` và `class` của thẻ. |
| `parser.py` | Tách Phần / Chương / Mục / Điều / Khoản / Điểm. Hai đường đi, chọn tự động. |
| `chunker.py` | Chunking phân cấp parent-child, gắn chuỗi ngữ cảnh, metadata và hiệu lực cấp Điều. |
| `pipeline.py` | Lệnh chạy cả ba bước trên cho toàn bộ kho (`make process`). |
| `relations.py` | Chuẩn hóa cạnh quan hệ văn bản, gắn nhãn từ bảng mã, tra được hai chiều. |
| `validity.py` | Suy hiệu lực cấp Điều và phát hiện mâu thuẫn trong dữ liệu hiệu lực của nguồn. |
| `definitions.py` | Trích bảng thuật ngữ từ điều "Giải thích từ ngữ". |
| `abbreviations.py` | Bảng khai triển từ viết tắt lao động và bảng đồng nghĩa đời thường → thuật ngữ luật (`SYNONYMS`), nối vào truy vấn trước khi tìm (`expand_query`). |
| `knowledge.py` | Lệnh dựng ba bảng tra cứu trên (`make knowledge`). |
| `indexer.py` | Đọc `chunks.jsonl`, embedding BGE-M3 dense + sparse theo lô, upsert vào Qdrant (`make index`). Hình dạng collection lấy từ `storage/qdrant.py`, mô hình qua protocol `Embedder` của `retrieval/embedder.py`. |
| `loader.py` | Nạp 7 bảng kho tri thức vào PostgreSQL (`make load-db`): documents/articles/clauses từ raw JSON, ba bảng dẫn xuất từ đầu ra của `knowledge`. Id Điều/Khoản đặt giống `chunk_id`. |
| `stats.py` | Thống kê kho từ các file đã sinh: số văn bản theo loại và hiệu lực, số Điều/Khoản/chunk, phân bố độ dài chunk → `docs/notes/corpus-stats.md` (`make stats`). |
| `titles.py` | Bước tùy chọn duy nhất gọi LLM: sinh `generated_title` / `generated_summary` cho Điều không có tiêu đề, ghi lại `chunks.jsonl` (`make titles`). Chỉ vào `embedding_text`, không vào `text` hay trích dẫn. |

## Parser đi hai đường

**Đường chính — đọc class.** Văn bản mới trên gateway đã được nguồn gắn sẵn cấu trúc: mỗi đoạn là
một thẻ `<p>` có id UUID và class `prov-part`, `prov-chapter`, `prov-section`, `prov-article`,
`prov-clause`, `prov-item`. Đây là bộ xương do chính nguồn dựng, chính xác hơn mọi regex.

**Đường dự phòng — regex "Điều N."** cho văn bản cũ (HTML thường, bọc `<div>`, không có class).
Mọi Điều lấy bằng đường này được đánh dấu `from_fallback_parser=True`, và số văn bản đi đường dự
phòng được đếm và in ra để biết mà soi kỹ.

Hai điều parser **không** làm, vì làm là sai:

- Không đoán số Điều khi tiêu đề không có số. Có văn bản cũ ghi trống chữ "Điều". Khi đó parser
  giữ thứ tự xuất hiện làm khóa và ghi cảnh báo, thay vì tự điền số.
- Không tự sửa khi số Điều nhảy cóc. `check_article_numbers()` chỉ báo cáo, người quyết định.

Một cái bẫy đã gặp và đã chặn: câu bắt đầu bằng chữ "Phần" (ví dụ "Phần tiếp theo của khoản hai")
từng bị nhận nhầm là tiêu đề Phần. Nay tiêu đề bắt buộc phải có ký hiệu thứ tự đi kèm
("Chương I", "Mục 1", "Phần thứ nhất").

## Chunker

Đơn vị chunk mặc định là **một Điều**, đúng đề cương mục 3.1. Chỉ khi Điều dài quá ngưỡng mới
tách xuống từng Khoản, và khi đó mỗi chunk Khoản giữ `parent_id` trỏ về Điều cha để bước sinh câu
trả lời lấy lại được toàn văn.

Ngưỡng tính bằng **ký tự** (mặc định 3000) chứ không bằng token, vì đếm token cần tokenizer của
mô hình embedding mà bước này phải chạy được khi chưa tải mô hình. 3000 ký tự tiếng Việt rơi vào
khoảng 1000 token, còn rất xa giới hạn 8192 của BGE-M3; ngưỡng này để tránh chunk quá loãng chứ
không phải để tránh tràn.

Mỗi chunk mang chuỗi ngữ cảnh `Tên văn bản > Chương > Mục > Điều N. Tên điều`. Chuỗi này chỉ được
nối vào trước nội dung khi embedding (`Chunk.embedding_text`), **không** trộn vào trường `text`.
Tách hai trường để không bao giờ trích dẫn nhầm phần ngữ cảnh tự thêm thành nội dung điều luật.

## Hiệu lực cấp Điều và mâu thuẫn dữ liệu

`effStatus` của nguồn chỉ nói trạng thái cả văn bản. Với văn bản "hết hiệu lực một phần" thì
`effTo` rỗng và không trường nào nói Điều nào đã chết. `validity.py` ghép hai nguồn và ghi rõ
nguồn nào vào cột `source`:

| Nguồn | Độ tin | Ghi chú |
|---|---|---|
| `history[].expiryProvisions` | chắc chắn | Nguồn nói thẳng "Khoản 3, Điều 9, Chương II". Chỉ khoảng một phần tư văn bản có. |
| Cạnh quan hệ chiều vào mã 1/5/6/10/11/12 | suy luận | Biết ai tác động, chưa biết vào Điều nào. |

Hai cái bẫy của `history` đã xử lý: `createdDate` chỉ là ngày pháp lý khi `createdBy` là `Job`
(dòng do `Admin` nhập mang thời điểm gõ dữ liệu), và mã có hậu tố `HHL1P1..4` chỉ tin phần tiền tố.

Bảy phép kiểm tra mâu thuẫn, **chỉ đánh dấu chứ không sửa dữ liệu**, vì nguồn là cơ quan nhà nước.

`make process` gọi `build_validity` cho từng văn bản rồi truyền kết quả vào `chunk_document`, nên
ba trường sau có sẵn trong payload Qdrant, không phải tra bảng lúc truy xuất:

| Trường của chunk | Ý nghĩa |
|---|---|
| `article_eff_effect` | hiệu lực riêng của Điều hoặc Khoản này. `None` nghĩa là **theo cấp văn bản**, không phải "còn hiệu lực" |
| `repealed_by_doc_id` | văn bản đã sửa hoặc bãi bỏ điều khoản này |
| `validity_conflict` | cờ cấp văn bản, bật cho mọi chunk của văn bản có dữ liệu hiệu lực mâu thuẫn |

Ba quy tắc gán đã cài trong `chunker.py` và có test ở `tests/processing/test_chunk_validity.py`:

1. Sự kiện ghi ở cấp Điều áp cho mọi Khoản của Điều đó. Chiều ngược lại thì không: "bãi bỏ khoản 3
   Điều 60" không nói gì về khoản 1.
2. Một Điều dính nhiều sự kiện thì lấy mức nặng nhất, theo thứ tự còn hiệu lực < chưa có hiệu lực
   < hết hiệu lực một phần < hết hiệu lực toàn bộ.
3. Sự kiện suy từ cạnh văn bản sửa đổi (`source="amending_edge"`) **không** được gán cho Điều nào,
   vì nó chỉ biết ai tác động chứ không biết tác động vào đâu. Gán bừa sẽ đánh dấu sai cả văn bản.
Hai phép trong đó sinh ra từ lỗi thật đã gặp: một Luật hết hiệu lực toàn bộ sau chưa đầy 400 ngày
(ca Luật Bảo hiểm xã hội 41/2024), và history từng ghi hết hiệu lực toàn bộ rồi sửa lại (ca Bộ
luật Lao động 2019).

## Cách chạy

```bash
make process     # làm sạch, tách cấu trúc, chunk -> chunks.jsonl
make knowledge   # quan hệ, hiệu lực cấp Điều, thuật ngữ -> 3 bảng + danh sách mâu thuẫn
make index       # embedding chunks.jsonl bằng BGE-M3 -> collection Qdrant
make load-db     # 7 bảng kho tri thức -> PostgreSQL (cần make migrate trước)
make reindex     # cả chuỗi từ data/raw: process -> knowledge -> index --recreate -> load-db
make stats       # thống kê kho -> docs/notes/corpus-stats.md (không cần mô hình hay Docker)
make titles      # (LLM) tiêu đề tạm cho Điều không tiêu đề; LIMIT=20 ONLY_MISSING=1 để thử / tiếp tục
```

Dạng đầy đủ và các cờ:

```bash
.venv/bin/python -m lawrag.processing.pipeline
.venv/bin/python -m lawrag.processing.pipeline --doc-ids 139264 175027
.venv/bin/python -m lawrag.processing.pipeline --limit 20
.venv/bin/python -m lawrag.processing.pipeline --max-article-chars 4000

.venv/bin/python -m lawrag.processing.indexer                  # upsert, chạy lại không sinh bản trùng
.venv/bin/python -m lawrag.processing.indexer --limit 50       # chạy thử vài chunk
.venv/bin/python -m lawrag.processing.indexer --recreate       # xóa collection cũ rồi nạp lại từ đầu
.venv/bin/python -m lawrag.processing.indexer --batch-size 8   # máy ít RAM

.venv/bin/python -m lawrag.processing.loader                               # nạp cả kho
.venv/bin/python -m lawrag.processing.loader --doc-ids 139264              # chỉ một văn bản
.venv/bin/python -m lawrag.processing.loader --dsn sqlite:///tmp.sqlite    # thử trên SQLite
```

`index` cần nhóm phụ thuộc `models` (`pip install -e ".[models]"`, kéo theo torch) và Qdrant
đang chạy ở `QDRANT_URL`. Lần đầu tải BGE-M3 (~2,2 GB) về cache Hugging Face. Với
`QDRANT_URL=":memory:"` lệnh vẫn chạy nhưng chỉ mục mất khi tiến trình kết thúc, chỉ dùng để
thử.

`load-db` cần bảng đã tạo bằng `make migrate` (loader không tự tạo bảng, schema do Alembic
quản) và ba file của `make knowledge`. Nạp lại là xóa văn bản cũ theo `doc_id` rồi ghi mới;
`--doc-ids` chỉ thay phần thuộc các văn bản đó và **không** đụng bảng `doc_relations`, vì quan hệ
là của cả kho. Ba bảng vận hành (`sessions`, `query_logs`, `escalations`) không bao giờ bị
loader chạm tới.

## Đầu ra

| File | Nội dung |
|---|---|
| `data/processed/chunks.jsonl` | mỗi chunk một dòng, theo schema `lawrag.schemas.Chunk`, đã gắn hiệu lực cấp Điều |
| `data/processed/parser_report.jsonl` | mỗi văn bản một dòng: số Điều, số Khoản, số chunk, có dùng parser dự phòng không, có mâu thuẫn hiệu lực không, số chunk có hiệu lực riêng, danh sách cảnh báo |
| `data/processed/parser_issues.txt` | chỉ những văn bản có cảnh báo: `id, số hiệu, class|fallback, cảnh báo` |
| `data/processed/relations.jsonl` | cạnh quan hệ đã chuẩn hóa, nguồn của tool `get_related_documents` |
| `data/processed/article_status.jsonl` | sự kiện hiệu lực cấp Điều, nguồn của node `filter_validity` |
| `data/processed/definitions.jsonl` | bảng thuật ngữ, nguồn của tool `lookup_definition` |
| `data/processed/validity_conflicts.txt` | văn bản có dữ liệu hiệu lực mâu thuẫn, chờ người duyệt |
| collection Qdrant `QDRANT_COLLECTION` | mỗi chunk một point: vector `dense` + `sparse`, payload là Chunk làm phẳng (`make index`) |
| PostgreSQL `POSTGRES_DSN` | 7 bảng kho tri thức: `snapshots`, `documents`, `articles`, `clauses`, `doc_relations`, `article_status`, `definitions` (`make load-db`) |

Lệnh ghi đè toàn bộ đầu ra mỗi lần chạy. Riêng `index` là upsert: chunk cùng `chunk_id` được
ghi đè, chunk đã bị bỏ khỏi `chunks.jsonl` **vẫn còn** trong collection cho tới khi chạy
`--recreate` (`make reindex` luôn dùng `--recreate`).

## Test

```bash
.venv/bin/pytest tests/processing -q
```

Fixture ở `tests/processing/fixtures/`: `modern_law.html` (kiểu mới, có class `prov-*`) và
`legacy_doc.html` (kiểu cũ, dùng `div`, có đoạn trùng và số Điều nhảy cóc). Sau khi crawl dữ liệu
thật thì thay hai fixture này bằng HTML thật của 1 luật, 2 nghị định, 2 thông tư.
