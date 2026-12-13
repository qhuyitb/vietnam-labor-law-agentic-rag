# `storage` — dữ liệu nằm ở đâu

Định nghĩa hình dạng chỗ chứa dữ liệu. Không chứa logic nghiệp vụ, không gọi mạng.

| Module | Việc |
|---|---|
| `raw.py` | Bố cục thư mục `data/raw` và các hàm đọc ghi json/jsonl. |
| `models.py` | 19 bảng PostgreSQL (SQLAlchemy 2.0). `Base.metadata` là nguồn cho Alembic. |
| `db.py` | Biến `POSTGRES_DSN` thành engine SQLAlchemy; đổi `postgresql://` sang driver psycopg 3 (dự án không cài psycopg2). Loader và Alembic cùng dùng. |
| `qdrant.py` | Hình dạng collection Qdrant: hai named vector `dense` và `sparse`, payload là Chunk làm phẳng, id point là UUID5 của `chunk_id`. Dùng chung cho indexer và retrieval. `ensure_payload_indexes` (và `make index-ensure`) bổ sung payload index còn thiếu cho collection đã có, ví dụ khôi phục từ snapshot cũ. `make_client(url, timeout)` nhận `QDRANT_TIMEOUT_S`. |

## Bố cục `data/raw` (`raw.py`)

```
data/raw/
  docs/{id}.json         payload /doc/{id}
  history/{id}.json      payload /doc/{id}/history
  diagrams/{id}.json     payload /doc/{id}/diagram
  discovered.jsonl       danh sách văn bản trong phạm vi, kèm nguồn gốc
  edges.jsonl            các cạnh quan hệ
  manifest.jsonl         tóm tắt metadata mỗi văn bản đã tải
  failed_ids.txt         id hỏng vĩnh viễn (4xx) kèm lý do
```

Nguyên tắc: tách **tải về** khỏi **diễn giải**. Không bước nào trong pipeline được xóa
`data/raw`; loại trừ văn bản là bỏ qua lúc đọc, không phải xóa file.

## 19 bảng (`models.py`)

Kho tri thức, dựng lại được từ `data/raw`:

| Bảng | Nội dung |
|---|---|
| `snapshots` | mỗi lần thu thập một dòng, để kho nói được "dữ liệu tính đến ngày nào" |
| `documents` | một văn bản một dòng |
| `articles` | một Điều một dòng, kèm Phần/Chương/Mục và chuỗi ngữ cảnh |
| `clauses` | một Khoản một dòng, trỏ về Điều cha |
| `doc_relations` | cạnh quan hệ, đã chuẩn hóa chiều (văn bản tác động luôn là `source`) |
| `external_documents` | tên và số hiệu của văn bản ở đầu cạnh mà kho không nạp, lấy từ `name` trong `/diagram` (số hiệu tách từ tên, không có dạng số/năm/ký hiệu thì rỗng); tool `get_related_documents` trả kèm |
| `article_status` | sự kiện hiệu lực cấp Điều: điều nào chết, từ khi nào, do văn bản nào |
| `definitions` | thuật ngữ từ điều "Giải thích từ ngữ", nguồn của tool `lookup_definition` |

Vận hành, không dựng lại được:

| Bảng | Nội dung |
|---|---|
| `users` | tài khoản: email (chữ thường, không trùng), mật khẩu đã băm scrypt, tên hiển thị (không trùng, khóa so trùng `display_name_key`), thời điểm xác minh email, vai trò `user` hoặc `admin` (admin chỉ cấp bằng `make create-admin`), `is_active` (khóa), ai khóa, khi nào, vì sao, lần đăng nhập gần nhất |
| `auth_tokens` | phiên đăng nhập: chỉ lưu SHA-256 của token trong cookie, có hạn dùng; đăng xuất là xóa dòng |
| `email_tokens` | link một lần gửi qua email: xác minh email (`verify`, 24 giờ) hoặc đặt lại mật khẩu (`reset`, 30 phút); chỉ lưu SHA-256 của token, `used_at` khi đã dùng |
| `sessions` | hội thoại (`session_id` cũng là `thread_id` của checkpointer); `user_id` có khi người hỏi đã đăng nhập, khách thì trống; `title` là câu hỏi đầu tiên |
| `messages` | từng lượt hỏi và trả lời của hội thoại thuộc tài khoản; lượt trả lời lưu JSON `Answer` (trích dẫn, cảnh báo...) vì checkpoint chỉ giữ 12 lượt chữ |
| `query_logs` | mỗi câu hỏi một dòng: `outcome` (trống khi câu chạy lỗi), `error` (mã lỗi), `awaiting`, `clarify_question`, `reply` (câu dừng ở hỏi lại), số vòng lặp, số lượt tool, token, độ trễ, JSON `Answer` đã trả (để xem lại câu trả lời được đánh giá, kể cả của khách) |
| `escalations` | hàng đợi leo thang: câu hỏi không trả lời được, kèm ngữ cảnh và lý do. Câu trùng (cùng câu hỏi đã chuẩn hóa qua `question_key`, cùng lý do, còn chưa xử lý) được gộp: tăng `occurrences`, cập nhật `last_seen_at`. Quản trị viên đánh dấu đã xử lý: `resolved_at`, `resolved_by`, `resolution_note` |
| `disabled_documents` | văn bản quản trị viên cho ngừng sử dụng (lý do, ai, khi nào); node `filter_validity` bỏ đoạn của chúng ở mỗi câu hỏi. Không có khóa ngoại tới `documents` vì `make load-db` xóa rồi chèn lại `documents` |
| `answer_feedback` | đánh giá của người dùng cho một câu trả lời (một dòng `query_logs` có nhiều nhất một đánh giá): `up`/`down`, lý do (JSON), ghi chú, trạng thái xử lý. Xóa hội thoại thì `user_id` về NULL, đánh giá còn lại làm số liệu |
| `site_feedback` | góp ý chung từ cổng thông tin: loại, nội dung, email (khách) hoặc tài khoản, trạng thái xử lý |
| `admin_actions` | nhật ký thao tác quản trị (chỉ thêm): khóa, mở khóa, ngừng, dùng lại văn bản, xử lý câu leo thang, và các lệnh trên máy (cấp, thu hồi quyền, đặt lại mật khẩu, `admin_id` NULL). Giữ lịch sử mà trạng thái hiện tại đã xóa |

## Collection Qdrant (`qdrant.py`)

Một collection `labor_law` giữ đồng thời vector dense (1024 chiều, cosine) và sparse (IDF) của
BGE-M3, để hybrid search chạy trong cùng một truy vấn. Payload là toàn bộ `Chunk` làm phẳng: các
trường của `Chunk` và của `ChunkMetadata` cùng một mức, ngày tháng thành chuỗi ISO, giá trị `None`
giữ nguyên để điều kiện `is_null` của Qdrant bắt được. `payload_to_chunk()` dựng lại đúng `Chunk`
đã nạp, không cần đọc lại `chunks.jsonl`.

Id point là UUID5 sinh từ `chunk_id`, nên nạp lại là upsert. `ensure_collection()` chỉ tạo khi
chưa có; `recreate=True` mới xóa, dành cho `make reindex`. Bản in-memory (`:memory:`) không có
payload index, qdrant-client chỉ cảnh báo, nên `ensure_collection` bỏ qua bước đó khi client là
local.

## Hai quy ước trong schema

1. **Khóa chính là id từ nguồn**, không dùng id tự tăng. Nạp lại nhiều lần là ghi đè, không sinh
   bản trùng. `documents.doc_id` là id gateway; `articles.article_id` là `{doc_id}:{số Điều}` và
   `clauses.clause_id` là `{article_id}:{số Khoản}`, trùng `chunk_id` trong Qdrant để join thẳng
   (uuid của thẻ `prov-*` không dùng được vì văn bản cũ đi đường regex không có uuid).
2. **Hiệu lực lưu cả mã gốc lẫn nghĩa quy chuẩn** (`eff_status_code` và `eff_effect`), vì mã có
   hậu tố như `HHL1P3` chưa rõ nghĩa chữ số cuối, không được tự suy diễn. Cột `validity_conflict`
   đánh dấu văn bản mà nguồn ghi mâu thuẫn, đã gặp thật với Luật Bảo hiểm xã hội 41/2024. Cột
   `superseded_by_doc_id` (2026-10-07) ghi văn bản đã thay thế cả văn bản này, cùng quy tắc và cùng giá
   trị với trường của chunk trong Qdrant (`processing/validity.superseded_by`). Cột `validity_hint`
   (2026-10-23, migration `26ad5bb0135b`) ghi cảnh báo hiệu lực không đủ chắc để loại (văn bản cùng
   tên ban hành sau; hướng dẫn văn bản nay đã hết hiệu lực), cùng giá trị với trường của chunk.
   Cột `eff_to_inferred`, `eff_to_inferred_by` (2026-10-27, migration `54119b9780d4`) ghi ngày hết
   hiệu lực suy từ văn bản thay trực tiếp khi nguồn để trống `eff_to`, và văn bản đó
   (`processing/validity.inferred_eff_to`); `eff_to` luôn là ngày của nguồn. Cột
   `replaced_directly_by_doc_id` (migration `7c47bc0202ca`) ghi văn bản thay trực tiếp văn bản đã chết
   (`processing/validity.direct_replacer`), khác `superseded_by_doc_id` là văn bản cuối chuỗi.

## Cách chạy

```bash
make up                       # PostgreSQL lên trước (cần Docker)
make migrate                  # alembic upgrade head, tạo 19 bảng
make migration M="add bang x" # sinh migration mới, autogenerate offline trên SQLite
make index-ensure             # tạo payload index Qdrant còn thiếu (python -m lawrag.storage.qdrant)
```

Cài Docker, sao lưu và các lệnh psql hay dùng: xem
[docs/setup-ha-tang.md](../../../docs/setup-ha-tang.md).

Alembic lấy URL theo thứ tự: biến `ALEMBIC_URL` (dùng khi autogenerate offline), rồi
`POSTGRES_DSN` trong `.env`.

## Test

```bash
.venv/bin/pytest tests/storage -q
```

Bảng chạy trên SQLite trong bộ nhớ, collection chạy trên Qdrant in-memory, nên không cần PostgreSQL hay Docker. Nhưng migration thì vẫn phải chạy thử
một lần trên PostgreSQL thật, vì SQLite bỏ qua một số ràng buộc.
