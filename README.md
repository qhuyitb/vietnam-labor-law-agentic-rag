# vietnam-labor-law-agentic-rag

Agentic RAG system for looking up and answering questions about Vietnamese labor law.
Single ReAct agent inside a LangGraph state graph, hybrid retrieval over Qdrant, deterministic
validity filtering and citation verification, self-hosted Qwen3-14B.

Thesis outline: `docs/De_cuong_so_bo_v2.docx`. Work plan: `TODO.md`. Conventions: `CLAUDE.md`.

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
| Nhật ký thực hiện | [docs/notes/worklog.md](docs/notes/worklog.md) |
| Chỗ thực tế khác đề cương | [docs/notes/deviations.md](docs/notes/deviations.md) |
| Khảo sát nguồn dữ liệu vbpl.vn | [docs/notes/vbpl-survey.md](docs/notes/vbpl-survey.md) |
| Tóm tắt 5 bài nền tảng và cách áp dụng | [docs/notes/papers/](docs/notes/papers/README.md) |
| Quy ước code và git | [CLAUDE.md](CLAUDE.md) |

## Quick start

```bash
make setup           # venv + editable install + copy .env.example to .env
make lint test       # ruff + offline pytest, the same selection CI runs
make test-all        # also tests marked models / integration / llm, see tests/README.md
```

## Data pipeline (phase 2)

```bash
make gateway-check   # once, at home: confirms the gateway facts in docs/notes/vbpl-survey.md
make discover        # seeds in data/testset/document_list.csv -> data/raw/discovered.jsonl + edges.jsonl
make crawl           # -> data/raw/docs/{id}.json, data/raw/history/{id}.json, manifest.jsonl
make process         # clean + parse + chunk -> data/processed/chunks.jsonl, parser_issues.txt
make index           # embed chunks with BGE-M3 and upsert dense + sparse vectors into Qdrant
make load-db         # documents, articles, relations, validity, definitions -> PostgreSQL
```

All four are resumable; nothing under `data/raw/` is ever deleted by a script.
Full walkthrough with expected outputs and checks: [docs/huong-dan-chay.md](docs/huong-dan-chay.md).

## Layout

```
src/lawrag/
  config.py      settings (pydantic-settings)
  schemas.py     Chunk / ChunkMetadata, the contract between processing and retrieval
  vbpl/          the data source: gateway client, code tables, discovery, crawler
  processing/    pure transforms over data/raw: cleaner, parser, chunker, pipeline
  storage/       data/raw layout and the SQLAlchemy tables
  retrieval/     semantic, keyword, hybrid (RRF), rerank, filters
  tools/         the agent's 8 tools
  agent/         state, nodes, graph, prompts
  eval/          test set and metrics
  api/ ui/       FastAPI backend and Streamlit front end
tests/           mirrors src (tests/vbpl, tests/processing, tests/storage)
alembic/         migrations
docker/          docker-compose.yml
docs/            thesis outline, diagrams, notes, results
data/            raw / processed (ignored), testset (committed)
```

Only `vbpl/` talks to the network. `processing/` reads `data/raw` and never writes to it, so
changing the parsing logic means re-running `make process`, not re-crawling.
