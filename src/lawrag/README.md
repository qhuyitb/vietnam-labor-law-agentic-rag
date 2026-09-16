# `src/lawrag` — bản đồ mã nguồn

Hệ thống Agentic RAG hỏi đáp pháp luật lao động. Mã nguồn chia theo **chức năng**: mỗi package
trả lời một câu hỏi khác nhau.

| Package | Trả lời câu hỏi | Gọi mạng | Tài liệu |
|---|---|---|---|
| `vbpl/` | Lấy dữ liệu ở đâu | **có** | [vbpl/README.md](vbpl/README.md) |
| `processing/` | Biến đổi dữ liệu thế nào | không | [processing/README.md](processing/README.md) |
| `storage/` | Dữ liệu nằm ở đâu, hình dạng gì | không | [storage/README.md](storage/README.md) |
| `retrieval/` | Tìm điều luật liên quan thế nào | không | [retrieval/README.md](retrieval/README.md) |
| `tools/` | Agent gọi được những gì | không | [tools/README.md](tools/README.md) |
| `agent/` | Điều phối ra sao | không | [agent/README.md](agent/README.md) |
| `eval/` | Đo chất lượng thế nào | không | [eval/README.md](eval/README.md) |
| `api/` | Phục vụ qua HTTP thế nào | không | [api/README.md](api/README.md) |
| `ui/` | Người dùng thấy gì | không | [ui/README.md](ui/README.md) |

Hai module nằm ở tầng gốc vì mọi package đều dùng:

| Module | Nội dung |
|---|---|
| `config.py` | Toàn bộ cấu hình lúc chạy (pydantic-settings). Mọi module đọc qua `get_settings()`, không đọc thẳng `os.environ`. |
| `schemas.py` | `Chunk` và `ChunkMetadata` — hợp đồng dữ liệu giữa `processing/` và `retrieval/`. Đặt ở gốc để `retrieval/` không phải import ngược vào `processing/`. |

## Ba ranh giới phải giữ

1. **Chỉ `vbpl/` được gọi mạng.** Mọi package khác chỉ đọc ghi file và cơ sở dữ liệu. Nhờ vậy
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
data/raw/{docs,history,diagrams}/*.json      ← vbpl/discover.py, vbpl/crawler.py, vbpl/delta.py
      │  processing/pipeline.py, processing/knowledge.py
      ▼
data/processed/chunks.jsonl + 3 bảng tra cứu ← processing/{cleaner,parser,chunker,relations,validity,definitions}.py
      │  processing/indexer.py           processing/loader.py
      ▼                                  ▼
Qdrant (vector, storage/qdrant.py)       PostgreSQL (10 bảng, storage/models.py)
      │  retrieval/ (dense + sparse + RRF + rerank)        │  tools/ tra cứu
      ▼                                                    ▼
tools/ (8 tool)  →  agent/ (11 node, LangGraph)  →  api/ (FastAPI)  →  ui/ (Streamlit)
                                                           │
                                                   eval/ (bộ kiểm thử, Recall@k, ablation, judge)
```

Mọi bước trong hình đều là lệnh `make` (xem `Makefile`) và có test offline; phần cần LLM,
Qdrant hay PostgreSQL thật chạy được với bản giả trong `tests/`.

Cách chạy từng bước: [docs/huong-dan-chay.md](../../docs/huong-dan-chay.md).
