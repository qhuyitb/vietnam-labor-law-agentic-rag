# vietnam-labor-law-agentic-rag

Agentic RAG system for looking up and answering questions about Vietnamese labor law.
Single ReAct agent inside a LangGraph state graph, hybrid retrieval over Qdrant, deterministic
validity filtering and citation verification, self-hosted Qwen3-14B.

Thesis outline: `docs/De_cuong_so_bo_v2.docx`. Work plan: `TODO.md`. Conventions: `CLAUDE.md`.

## Quick start

```bash
make setup          # venv + editable install + copy .env.example to .env
make up             # Qdrant, PostgreSQL, Langfuse via Docker Compose
make lint test
```

Edit `.env` to point `LLM_BASE_URL` / `LLM_MODEL` at either a hosted Qwen3-14B endpoint (dev)
or a self-hosted vLLM server (demo/eval). The code is identical in both modes.

## Data pipeline (phase 2)

```bash
make gateway-check   # once, at home: confirms the gateway facts in docs/notes/vbpl-survey.md
make discover        # seeds in data/testset/document_list.csv -> data/raw/discovered.jsonl + edges.jsonl
make crawl           # -> data/raw/docs/{id}.json, data/raw/history/{id}.json, manifest.jsonl
make process         # clean + parse + chunk -> data/processed/chunks.jsonl, parser_issues.txt
```

All three are resumable; nothing under `data/raw/` is ever deleted by a script.
`python -m lawrag.data.crawler --limit 20` tries a slice first.

## Layout

```
src/lawrag/
  config.py      settings (pydantic-settings)
  data/          crawler, cleaner, parser, chunker, indexer
  retrieval/     semantic, keyword, hybrid (RRF), rerank, filters
  tools/         8 agent tools
  agent/         state, nodes, graph, prompts
  eval/          test set and metrics
  api/           FastAPI
  ui/            Streamlit
tests/           pytest
docker/          docker-compose.yml
docs/            thesis outline, diagrams, notes, results
data/            raw / processed (ignored), testset (committed)
```
