.PHONY: setup lint format test up down reindex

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

test:             ## Run pytest
	.venv/bin/pytest

up:               ## Start Qdrant, PostgreSQL, Langfuse
	docker compose -f docker/docker-compose.yml up -d

down:             ## Stop services
	docker compose -f docker/docker-compose.yml down

reindex:          ## Rebuild index from data/raw (implemented in phase 2)
	$(PY) -m lawrag.data.indexer
