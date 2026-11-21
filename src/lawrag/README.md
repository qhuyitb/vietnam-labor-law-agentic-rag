# `src/lawrag` — bản đồ mã nguồn

Hệ thống Agentic RAG hỏi đáp pháp luật lao động. Mã nguồn chia theo **chức năng**: mỗi package
trả lời một câu hỏi khác nhau.

| Package | Trả lời câu hỏi | Gọi vbpl.vn | Tài liệu |
|---|---|---|---|
| `vbpl/` | Lấy dữ liệu ở đâu | **có** | [vbpl/README.md](vbpl/README.md) |
| `processing/` | Biến đổi dữ liệu thế nào | không | [processing/README.md](processing/README.md) |
| `storage/` | Dữ liệu nằm ở đâu, hình dạng gì | không | [storage/README.md](storage/README.md) |
| `retrieval/` | Tìm điều luật liên quan thế nào | không | [retrieval/README.md](retrieval/README.md) |
| `tools/` | Agent gọi được những gì | qua `vbpl/` (`check_source`) | [tools/README.md](tools/README.md) |
| `agent/` | Điều phối ra sao | không | [agent/README.md](agent/README.md) |
| `eval/` | Đo chất lượng thế nào | không | [eval/README.md](eval/README.md) |
| `api/` | Phục vụ qua HTTP thế nào (FastAPI: `/invoke`, `/stream`, `/resume`, `/auth/*`, `/conversations`, `/feedback/*`, `/public/*`, `/admin/*`, `/health`, `/ready`) | không | [api/README.md](api/README.md) |

Các module nằm ở tầng gốc vì nhiều package cùng dùng:

| Module | Nội dung |
|---|---|
| `config.py` | Toàn bộ cấu hình lúc chạy (pydantic-settings). Mọi module đọc qua `get_settings()`, không đọc thẳng `os.environ`. |
| `domain.py` | Định nghĩa lĩnh vực: từ khóa tiêu đề lao động, nhận biết văn bản địa phương. Dùng chung cho `vbpl/discover.py` (tải hàng xóm nào) và `processing/scope.py` (văn bản nào vào kho). |
| `schemas.py` | `Chunk` và `ChunkMetadata` — hợp đồng dữ liệu giữa `processing/` và `retrieval/`. Đặt ở gốc để `retrieval/` không phải import ngược vào `processing/`. |
| `numbers.py` | `numbers_in`: đọc số viết kiểu tiếng Việt ("1.500.000", "1,5 triệu", "500 nghìn"), bỏ số hiệu và số Điều/Khoản/năm. Dùng chung cho `eval/citation_eval.py` (chấm con số) và `agent/calc_check.py` (soát phép tính), để `agent/` không import vào `eval/`. |

## Ba ranh giới phải giữ

1. **Chỉ `vbpl/` được gọi vbpl.vn.** Package khác cần tra nguồn thì gọi hàm của `vbpl/`
   (`tools/check_source.py` gọi `vbpl/lookup.py`), không tự gửi request. Gọi LLM, Qdrant,
   PostgreSQL là hạ tầng, không thuộc ranh giới này. Nhờ vậy
   toàn bộ test chạy offline, và đổi nguồn dữ liệu chỉ phải sửa một package.
2. **`processing/` không bao giờ ghi vào `data/raw`.** Nó là hàm thuần từ raw sang processed.
   Đổi logic parse thì chạy lại `make process`, không phải crawl lại.
3. **Tool và node là hai thứ khác nhau.** Tool là thứ Agent tự quyết định gọi. Node là bước bắt
   buộc của graph. Mọi bước bảo đảm độ tin cậy (lọc hiệu lực, rerank, chấm ngữ cảnh, kiểm tra
   trích dẫn, tự phản tỉnh) phải là node trong `agent/nodes/`, không được cài thành tool.

## Luồng dữ liệu

```
vbpl.vn gateway
      │  vbpl/client.py
      ▼
data/raw/{docs,history,diagrams}/*.json      ← vbpl/discover.py, vbpl/crawler.py
      │  processing/pipeline.py
      ▼
data/processed/chunks.jsonl                  ← processing/{cleaner,parser,chunker}.py
      │  processing/indexer.py, processing/loader.py
      ▼
Qdrant (vector) + PostgreSQL (metadata)      ← storage/qdrant.py, storage/models.py
      │  retrieval/
      ▼
tools/  →  agent/  →  api/  →  web/ (giao diện Next.js, ngoài src/lawrag)
```

Giao diện người dùng thấy là app Next.js ở thư mục `web/` của gốc repo (deviation #65), chỉ gọi
`api/` qua HTTP: [web/README.md](../../web/README.md).

Cách chạy từng bước: [docs/huong-dan-chay.md](../../docs/huong-dan-chay.md).
