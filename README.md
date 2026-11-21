# vietnam-labor-law-agentic-rag

Hệ thống Agentic RAG hỗ trợ tra cứu và hỏi đáp pháp luật lao động Việt Nam. Một Single Agent
lõi ReAct đặt trong LangGraph StateGraph 11 node, truy xuất hybrid trên Qdrant, lọc hiệu lực và
kiểm tra trích dẫn tất định, LLM Qwen3-14B tự host bằng vLLM. Không dùng API thương mại ở bất kỳ
khâu nào.

Đề cương: `docs/De_cuong_so_bo_v2.docx`. Kế hoạch: `TODO.md`. Quy ước: `CLAUDE.md`.

## Kiến trúc

![Kiến trúc hệ thống](docs/img/architecture.drawio.svg)

Số trong ngoặc là thứ tự các bước khi xử lý một câu hỏi, từ (1) người dùng hỏi tới (15) trả lời
stream về giao diện. Dây nét liền có hiệu ứng chạy là luồng chính; dây nét đứt là luồng ghi lại
(lịch sử, kết quả, hàng đợi leo thang) hoặc quan sát (trace, đo tải). File `docs/img/architecture.drawio.svg` có nhúng sẵn diagram: mở bằng draw.io
để sửa, lưu lại là README cập nhật theo.

Sơ đồ chi tiết luồng node của Agent (Hình 2), pipeline dữ liệu (Hình 1) và kiến trúc triển khai
(Hình 3) nằm trong đề cương.

## Điểm chính

- **Tool và node tách bạch.** 8 tool (`search_legal`, `keyword_search`, `get_document`,
  `get_document_status`, `get_related_documents`, `lookup_definition`, `check_source`,
  `calculate`) là thứ Agent tự chọn. Các bước bảo đảm độ tin cậy (`filter_validity`, `rerank`,
  `grade_context`, `verify_citations`, `self_critique`) là node bắt buộc.
- **Hiệu lực hai cấp**, ở cả văn bản và Điều; lọc theo thời điểm áp dụng `as_of`.
- **Chặn ảo giác tất định**: `verify_citations` đối chiếu từng trích dẫn với ngữ cảnh, không dựa
  vào LLM. Không có nhánh trả lời bằng kiến thức nội tại; hết căn cứ thì cảnh báo và liệt kê văn
  bản liên quan.
- **Bốn loại kết quả** ghi vào state: `answered`, `clarify`, `refused`, `no_basis`. HITL nhẹ:
  `interrupt()` hỏi lại khi ngữ cảnh mơ hồ, câu không trả lời được vào hàng đợi leo thang.
- **`calculate`** là bộ đánh giá biểu thức số học an toàn (AST whitelist, không `eval`), kết quả
  kèm `doc_id` của điều luật chứa công thức.
- **Ngân sách tool**: 4 lượt mỗi lần `agent_retrieve`, 3 vòng ngoài, 12 lượt cho cả câu hỏi.
- **Dữ liệu** lấy từ gateway JSON của vbpl.vn (không cào HTML), raw không bao giờ xóa, chunk =
  1 Điều gắn chuỗi ngữ cảnh; kho hiện khoảng 2.150 văn bản, 32.700 chunk.
- **Hạ tầng** chạy Docker Compose trên máy cá nhân (Qdrant, PostgreSQL, Redis, service
  embedding/rerank CPU); GPU chỉ thuê theo buổi cho vLLM; demo mở ra ngoài bằng Cloudflare Tunnel.

## Tài liệu

| Cần gì | Đọc file nào |
|---|---|
| Cài đặt và chạy từng bước | [docs/huong-dan-chay.md](docs/huong-dan-chay.md) |
| Dựng Docker, PostgreSQL, Qdrant; khóa Langfuse Cloud | [docs/setup-ha-tang.md](docs/setup-ha-tang.md) |
| Fine-tune mô hình embedding (tùy chọn) | [docs/fine-tune-embedding.md](docs/fine-tune-embedding.md) |
| Bản đồ mã nguồn và ranh giới giữa các package | [src/lawrag/README.md](src/lawrag/README.md) |
| Tổng quan một package cụ thể | `README.md` trong chính package đó |
| Đề cương đồ án | [docs/De_cuong_so_bo_v2.docx](docs/De_cuong_so_bo_v2.docx) |
| Việc cần làm, tiến độ | [TODO.md](TODO.md) |
| Chỗ thực tế khác đề cương | [docs/notes/deviations.md](docs/notes/deviations.md) |
| Khảo sát nguồn dữ liệu vbpl.vn | [docs/notes/vbpl-survey.md](docs/notes/vbpl-survey.md) |
| Kết quả thu thập trên dữ liệu thật | [docs/thu-thap-du-lieu-review.md](docs/thu-thap-du-lieu-review.md) |
| Tóm tắt 5 bài nền tảng và cách áp dụng | [docs/notes/papers/](docs/notes/papers/README.md) |
| Quy ước code và git | [CLAUDE.md](CLAUDE.md) |

## Bắt đầu nhanh

```bash
make setup           # tạo .venv, pip install -e ".[dev]", copy .env.example -> .env
make lint test       # ruff + pytest offline, đúng tập CI chạy
make test-all        # thêm test có marker models / integration / llm, xem tests/README.md
make up              # Qdrant + PostgreSQL bằng Docker Compose, xem docs/setup-ha-tang.md
```

## Pipeline dữ liệu (GĐ 2)

```bash
make gateway-check   # một lần: xác nhận gateway đúng như docs/notes/vbpl-survey.md
make discover        # seed data/testset/document_list.csv -> data/raw/discovered.jsonl, edges.jsonl
make crawl           # -> data/raw/docs/{id}.json, history/{id}.json, manifest.jsonl (resume được)
make coverage        # đối chiếu độ phủ với toàn bộ danh mục nguồn
make delta           # nguồn đã đổi gì so với snapshot đang có
make process         # clean + parse + chunk -> data/processed/chunks.jsonl, parser_issues.txt
make knowledge       # quan hệ, hiệu lực, định nghĩa -> data/processed/*.jsonl
make index           # BGE-M3 dense + sparse -> Qdrant (chạy trên GPU thuê theo buổi)
make load-db         # văn bản, Điều, quan hệ, hiệu lực, định nghĩa -> PostgreSQL
make reindex         # chạy lại cả chuỗi process -> knowledge -> index --recreate -> load-db
```

Mọi bước đều resume được; không script nào xóa gì trong `data/raw/`. Hướng dẫn đầy đủ kèm đầu ra
mong đợi và cách kiểm tra: [docs/huong-dan-chay.md](docs/huong-dan-chay.md).

## Tiến độ

GĐ 2 (kho dữ liệu) gần xong trên dữ liệu thật. GĐ 3 (truy xuất) đã có code, chưa chạy với mô
hình thật. GĐ 4–6 (Agent, ứng dụng, đánh giá) chưa cài đặt trên `main`; bản nháp chạy nhanh nằm ở
branch `dev`. Chi tiết từng việc: [TODO.md](TODO.md).

## Bố cục repo

```
src/lawrag/
  config.py      cấu hình tập trung (pydantic-settings)
  schemas.py     Chunk / ChunkMetadata, hợp đồng giữa processing và retrieval
  vbpl/          NGUỒN: client gateway, bảng mã, discover, crawler, coverage, delta
  processing/    BIẾN ĐỔI: cleaner, parser, chunker, knowledge, indexer, loader, pipeline
  storage/       LƯU TRỮ: bố cục data/raw, 18 bảng SQLAlchemy, Qdrant
  retrieval/     semantic, keyword, hybrid (RRF), filters, rerank
  tools/         8 tool của Agent
  agent/         state, nodes, prompts, graph
  eval/          bộ kiểm thử và độ đo
  api/ ui/       FastAPI và giao diện Next.js
tests/           gương của src
alembic/         migration
docker/          docker-compose.yml
docs/            đề cương, hình vẽ (.drawio, img/), notes, results
data/            raw / processed (không commit), testset (có commit)
```

Chỉ `vbpl/` được gọi mạng. `processing/` đọc `data/raw` và không bao giờ ghi vào đó, nên đổi
logic parse là chạy lại `make process`, không crawl lại.
