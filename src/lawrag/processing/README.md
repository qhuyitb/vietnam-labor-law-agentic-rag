# `processing` — biến đổi dữ liệu offline

Đọc `data/raw`, sinh ra `data/processed`. **Không gọi mạng, không ghi vào `data/raw`.** Nhờ vậy
đổi logic là chạy lại, không phải crawl lại, và test chạy được ở bất cứ đâu.

## Các module

| Module | Việc |
|---|---|
| `cleaner.py` | Chuẩn hóa Unicode NFC, gộp khoảng trắng, bỏ đoạn trùng liền kề, bỏ bảng/style/script. Giữ nguyên `id` và `class` của thẻ. |
| `parser.py` | Tách Phần / Chương / Mục / Điều / Khoản / Điểm. Hai đường đi, chọn tự động. |
| `chunker.py` | Chunking phân cấp parent-child, gắn chuỗi ngữ cảnh và metadata. |
| `pipeline.py` | Lệnh chạy cả ba bước cho toàn bộ kho. |
| `indexer.py` | *(chưa có)* Embedding BGE-M3 dense + sparse, nạp vào Qdrant. |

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

## Cách chạy

```bash
make process
```

Dạng đầy đủ và các cờ:

```bash
.venv/bin/python -m lawrag.processing.pipeline
.venv/bin/python -m lawrag.processing.pipeline --doc-ids 139264 175027
.venv/bin/python -m lawrag.processing.pipeline --limit 20
.venv/bin/python -m lawrag.processing.pipeline --max-article-chars 4000
```

## Đầu ra

| File | Nội dung |
|---|---|
| `data/processed/chunks.jsonl` | mỗi chunk một dòng, theo schema `lawrag.schemas.Chunk` |
| `data/processed/parser_report.jsonl` | mỗi văn bản một dòng: số Điều, số Khoản, số chunk, có dùng parser dự phòng không, danh sách cảnh báo |
| `data/processed/parser_issues.txt` | chỉ những văn bản có cảnh báo: `id, số hiệu, class|fallback, cảnh báo` |

Lệnh ghi đè toàn bộ đầu ra mỗi lần chạy.

## Test

```bash
.venv/bin/pytest tests/processing -q
```

Fixture ở `tests/processing/fixtures/`: `modern_law.html` (kiểu mới, có class `prov-*`) và
`legacy_doc.html` (kiểu cũ, dùng `div`, có đoạn trùng và số Điều nhảy cóc). Sau khi crawl dữ liệu
thật thì thay hai fixture này bằng HTML thật của 1 luật, 2 nghị định, 2 thông tư.
