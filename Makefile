.PHONY: setup lint format test test-all up down gateway-check discover crawl coverage delta process knowledge migrate migration index load-db reindex llm-check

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

up:               ## Start Qdrant, PostgreSQL; waits until PostgreSQL is healthy
	docker compose -f docker/docker-compose.yml up -d --wait

down:             ## Stop services
	docker compose -f docker/docker-compose.yml down

gateway-check:    ## Phase 1: verify gateway facts (needs network); writes docs/notes/gateway-check.json
	$(PY) -m lawrag.vbpl.client check --doc-id 139264 --out docs/notes/gateway-check.json

discover:         ## Phase 2: walk relations from the seed laws -> data/raw/discovered.jsonl
	$(PY) -m lawrag.vbpl.discover

crawl:            ## Phase 2: fetch /doc and /history for every discovered id -> data/raw/docs, history
	$(PY) -m lawrag.vbpl.crawler

coverage:         ## Phase 2: page the whole vbpl catalog, list labor documents discover missed -> data/raw/coverage_gap.jsonl
	$(PY) -m lawrag.vbpl.coverage $(ARGS)

delta:            ## Phase 2: report what changed upstream since the last crawl; downloads nothing
	$(PY) -m lawrag.vbpl.delta

process:          ## Phase 2: clean, parse and chunk data/raw -> data/processed/chunks.jsonl
	$(PY) -m lawrag.processing.pipeline

knowledge:        ## Phase 2: relations, article-level validity and definitions -> data/processed
	$(PY) -m lawrag.processing.knowledge

migrate:          ## Apply Alembic migrations to POSTGRES_DSN (needs the database up)
	.venv/bin/alembic upgrade head

migration:        ## Autogenerate a migration offline against SQLite: make migration M="add x"
	ALEMBIC_URL=sqlite:///.tmp-schema.sqlite .venv/bin/alembic revision --autogenerate -m "$(M)"
	rm -f .tmp-schema.sqlite

index:            ## Phase 2: embed data/processed/chunks.jsonl with BGE-M3 and upsert into Qdrant
	$(PY) -m lawrag.processing.indexer

load-db:          ## Phase 2: load documents, articles, relations, validity, definitions into PostgreSQL
	$(PY) -m lawrag.processing.loader

reindex:          ## Phase 2: rebuild everything from data/raw (process, knowledge, index --recreate, load-db)
	$(PY) -m lawrag.processing.pipeline
	$(PY) -m lawrag.processing.knowledge
	$(PY) -m lawrag.processing.indexer --recreate
	$(PY) -m lawrag.processing.loader

llm-check:        ## Phase 1: test chat, thinking off, structured output and tool calling on LLM_BASE_URL (needs network)
	$(PY) -m lawrag.agent.llm_check $(ARGS)
