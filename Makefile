.PHONY: setup lint format test test-all up down gateway-check discover crawl delta process knowledge migrate migration index load-db stats testset-check testset-split eval-retrieval ask api ui run-agent eval-citation eval-answer titles draft-questions reindex

PY ?= .venv/bin/python
PIP ?= .venv/bin/pip

setup:            ## Create venv and install the package with dev extras
	python3 -m venv .venv
	$(PIP) install --upgrade pip
	$(PIP) install -e ".[dev]"
	cp -n .env.example .env || true

lint:             ## Ruff lint + format check
	.venv/bin/ruff check . && .venv/bin/ruff format --check .

format:           ## Auto-format
	.venv/bin/ruff format . && .venv/bin/ruff check --fix .

test:             ## Run offline tests, same selection as CI
	.venv/bin/pytest -m "not models and not integration and not llm"

test-all:         ## Run every test, including ones marked models / integration / llm
	.venv/bin/pytest

up:               ## Start Qdrant, PostgreSQL, Langfuse
	docker compose -f docker/docker-compose.yml up -d

down:             ## Stop services
	docker compose -f docker/docker-compose.yml down

gateway-check:    ## Phase 1: verify gateway facts (needs network); writes docs/notes/gateway-check.json
	$(PY) -m lawrag.vbpl.client check --doc-id 139264 --out docs/notes/gateway-check.json

discover:         ## Phase 2: walk relations from the seed laws -> data/raw/discovered.jsonl
	$(PY) -m lawrag.vbpl.discover

crawl:            ## Phase 2: fetch /doc and /history for every discovered id -> data/raw/docs, history
	$(PY) -m lawrag.vbpl.crawler

delta:            ## Phase 2: report what changed upstream since the last crawl; downloads nothing
	$(PY) -m lawrag.vbpl.delta

process:          ## Phase 2: clean, parse and chunk data/raw -> data/processed/chunks.jsonl
	$(PY) -m lawrag.processing.pipeline

knowledge:        ## Phase 2: relations, article-level validity and definitions -> data/processed
	$(PY) -m lawrag.processing.knowledge

migrate:          ## Apply Alembic migrations to POSTGRES_DSN (needs the database up)
	.venv/bin/alembic upgrade head

migration:        ## Autogenerate a migration offline against SQLite: make migration M="add x"
	rm -f .tmp-schema.sqlite
	ALEMBIC_URL=sqlite:///.tmp-schema.sqlite .venv/bin/alembic upgrade head
	ALEMBIC_URL=sqlite:///.tmp-schema.sqlite .venv/bin/alembic revision --autogenerate -m "$(M)"
	rm -f .tmp-schema.sqlite

index:            ## Phase 2: embed data/processed/chunks.jsonl with BGE-M3 and upsert into Qdrant
	$(PY) -m lawrag.processing.indexer

load-db:          ## Phase 2: load documents, articles, relations, validity, definitions into PostgreSQL
	$(PY) -m lawrag.processing.loader

stats:            ## Phase 2: corpus statistics from data/processed -> docs/notes/corpus-stats.md
	$(PY) -m lawrag.processing.stats

titles:           ## Phase 2 (LLM): draft titles for articles without one -> generated_title in chunks.jsonl
	$(PY) -m lawrag.processing.titles $(if $(LIMIT),--limit $(LIMIT),) $(if $(ONLY_MISSING),--only-missing,)

draft-questions:  ## Phase 2 (LLM): draft group 1-2 questions per article -> data/testset/questions.draft.jsonl
	$(PY) -m lawrag.eval.draft_questions $(if $(DOC_IDS),--doc-ids $(DOC_IDS),) $(if $(LIMIT),--limit $(LIMIT),)

testset-check:    ## Phase 2: validate data/testset/questions.jsonl and print counts per group
	$(PY) -m lawrag.eval.testset validate

testset-split:    ## Phase 3: assign dev/test split (stratified by group, fixed seed) in questions.jsonl
	$(PY) -m lawrag.eval.testset split

eval-retrieval:   ## Phase 3: Recall@k / MRR / nDCG on the dev split: make eval-retrieval CONFIG=hybrid SPLIT=dev
	$(PY) -m lawrag.eval.retrieval_eval --config $(or $(CONFIG),hybrid) --split $(or $(SPLIT),dev)

run-agent:        ## Phase 6: run one ablation config on a split: make run-agent CONFIG=agentic SPLIT=test
	$(PY) -m lawrag.eval.run_agent --config $(or $(CONFIG),agentic) --split $(or $(SPLIT),dev)

eval-citation:    ## Phase 6: deterministic metrics on a run file: make eval-citation RUN=docs/results/run-agentic-dev.jsonl
	$(PY) -m lawrag.eval.citation_eval --run $(RUN)

eval-answer:      ## Phase 6: LLM-as-judge (Qwen3-32B) on a run file: make eval-answer RUN=... [LIMIT=20]
	$(PY) -m lawrag.eval.answer_eval --run $(RUN) --limit $(or $(LIMIT),0)

ask:              ## Phase 4: ask one question from the CLI: make ask Q="..." (needs LLM, Qdrant, PostgreSQL)
	$(PY) -m lawrag.api.cli "$(Q)"

api:              ## Phase 5: run the FastAPI backend on :8080 (starts even when the LLM is down)
	.venv/bin/uvicorn lawrag.api.main:app --host 0.0.0.0 --port 8080

ui:               ## Phase 5: run the Streamlit UI on :8501 (needs make api running; LAWRAG_API_URL to point elsewhere)
	.venv/bin/streamlit run src/lawrag/ui/app.py --server.port 8501

reindex:          ## Phase 2: rebuild everything from data/raw: process, knowledge, index --recreate, load-db
	$(PY) -m lawrag.processing.pipeline
	$(PY) -m lawrag.processing.knowledge
	$(PY) -m lawrag.processing.indexer --recreate
	$(PY) -m lawrag.processing.loader
