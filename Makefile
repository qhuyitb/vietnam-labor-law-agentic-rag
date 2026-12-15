.PHONY: setup lock lint format test test-all up down gateway-check discover crawl coverage delta update-check update-fetch process generate-article-metadata metadata-pull metadata-push knowledge formula-audit formula-scope formula-cards-check corpus-stats migrate migration index index-payload index-sync validity-roll load-db reindex llm-check langfuse-check data-pull data-pull-raw data-push index-pull index-ensure index-push search rerank-check testset eval-retrieval eval-tune eval-plots eval-citations eval-compare eval-cv eval-answers judge-sheet judge-agree judge-det baseline-dev agent-dev testset-batch4 testset-hitl agent-hitl api demo-fallback demo-primary modal-up modal-down judge-up judge-down modal-session create-admin reset-password purge-old api-up api-down monitoring-up monitoring-down loadtest-api loadtest loadtest-report admin-traffic airflow-up airflow-down mail-up mail-down eval-repeats

PY ?= .venv/bin/python
PIP ?= .venv/bin/pip
HF ?= .venv/bin/hf

# Snapshot dữ liệu thô dùng chung cả nhóm trên Hugging Face; mỗi snapshot là một tag.
HF_DATASET ?= qhuyisthebest/vietnam-labor-law-vbpl
# 2026-10-01: snapshot gốc. 2026-12-06: sau lượt DAG `mode=incremental` đầu tiên, kho của demo và lượt đo chính 06/12.
SNAPSHOT ?= 2026-12-06
# Index Qdrant: file `qdrant/<INDEX_NAME>-<INDEX_ID>.snapshot`, tag `index-<INDEX_ID>`. INDEX_ID đổi mỗi khi
# chunks.jsonl đổi (cùng raw, code xử lý khác): `2026-10-01` là bản đầu, `2026-10-01-v2` sau khi giữ bảng,
# `2026-10-01-v3` cùng vector với v2, payload sửa hiệu lực cấp Điều (make index-payload), `2026-10-01-v4`
# cùng vector, payload thêm `superseded_by_doc_id`, `2026-10-01-v5` cùng vector, payload sửa hiệu lực cấp
# Điều chỉ chết một Điểm hoặc mang mã chưa kiểm chứng (PR #49). v1–v4 đã xóa 2026-10-07.
# `2026-10-01-v6` embedding lại toàn bộ 2026-10-22 (GPU), 664 Điều không tiêu đề có tiêu đề máy sinh (PR #60).
# `2026-10-01-v7` cùng vector và payload với v6, định dạng Qdrant 1.19 (2026-10-23): snapshot v6 tạo bằng
# Qdrant 1.12 không khôi phục được vào 1.19, nên v6 đã được nâng qua từng bản phụ 1.13 → 1.19 rồi chụp lại.
# `2026-10-01-v8` cùng vector, payload hiệu lực đọc từ câu chữ và `validity_hint` (PR #76, deviation #50),
# Qdrant 1.19. v6 đã xóa 2026-10-23; v7 xóa sau khi INDEX_ID chuyển sang v8.
# `2026-10-01-v9` embedding lại toàn bộ 2026-10-26 (GPU) sau khi #100 nối lại chữ bị tách ở 874 văn bản:
# 32.729 chunk (v8 có 32.731), tiêu đề máy sinh của 15 Điều sinh lại. v8 vẫn còn trên HF.
# `2026-10-01-v10` cùng vector với v9, payload thêm `eff_to_inferred`, `eff_to_inferred_by` (deviation #63, PR #110)
# cho bộ lọc `as_of` trong truy vấn (#111) và bỏ ký tự điều khiển C0 khỏi `text` (#115), 2026-10-27.
# `2026-10-01-v11` = v10 + vá công thức NĐ 145/2020 (văn bản 152668 embedding lại trên CPU 17/11, 32.731 chunk)
# + payload hiệu lực sau #135 (bỏ cờ mâu thuẫn khi history đã sửa) và #137 (bãi bỏ một phần), 2026-11-22.
# `2026-10-01-v12` = v11 + vá công thức NĐ 158/2025 Điều 23.1, 24.2 (văn bản 178757 embedding lại trên CPU 28/11,
# 32.731 chunk, chỉ đổi `178757:23:1` và `178757:24`). v12 là kho của lượt đo 29/11.
# `2026-10-01-v13` = v12 vector, payload sau #155 và #176 (2026-12-06), kho demo trước lượt cập nhật.
# Snapshot mới thì đánh số lại từ v1: `2026-12-06-v1` = kho sau lượt DAG `mode=incremental` 06/12 (raw tag
# `snapshot-2026-12-06`): v13 + 870 chunk mới, 330 chunk đổi chữ embedding trên CPU (`index-sync`).
# `2026-12-06-v2` = chạy lại DAG `rebuild` sau khi bỏ 3 cờ "văn bản cùng tên ban hành sau" gắn nhầm (33.325 point);
# lượt đo chính 06/12 (`docs/results/cv-20261206-final.md`) chạy trên bản này.
# COLLECTION là collection nhận index khi restore (đổi được để thử vào collection tạm).
QDRANT_URL ?= http://localhost:6333
COLLECTION ?= labor_law
INDEX_DIR ?= data/index
INDEX_NAME ?= labor_law
INDEX_ID ?= $(SNAPSHOT)-v2
INDEX_FILE = $(INDEX_NAME)-$(INDEX_ID).snapshot
# Backend FastAPI (make api); 127.0.0.1 vì demo ra ngoài đi qua Cloudflare Tunnel, không mở cổng LAN
API_HOST ?= 127.0.0.1
API_PORT ?= 8090

setup:            ## Create venv and install the package with dev extras
	python3 -m venv .venv
	$(PIP) install --upgrade pip
	$(PIP) install -e ".[dev]" -c constraints.txt
	cp -n .env.example .env || true

lock:             ## Pin the versions installed in .venv into constraints.txt (after make lint test passes)
	{ head -2 constraints.txt; $(PIP) freeze --exclude-editable; } > constraints.txt.new
	mv constraints.txt.new constraints.txt

lint:             ## Ruff lint + format check
	.venv/bin/ruff check . && .venv/bin/ruff format --check .

format:           ## Auto-format
	.venv/bin/ruff format . && .venv/bin/ruff check --fix .

test:             ## Run offline tests, same selection as CI
	.venv/bin/pytest -m "not models and not integration and not llm"

test-all:         ## Run every test, including ones marked models / integration / llm
	.venv/bin/pytest

up:               ## Start Qdrant, PostgreSQL, Redis; waits until PostgreSQL and Redis are healthy
	docker compose -f docker/docker-compose.yml up -d --wait

down:             ## Stop services
	docker compose -f docker/docker-compose.yml down

# Airflow (deviation #26) chỉ bật khi chạy pipeline dữ liệu. Metadata DB là database `airflow` trong
# PostgreSQL của `make up`, tạo ở lần bật đầu. AIRFLOW_UID là uid ghi file vào data/.
airflow-up:       ## Start Airflow (profile airflow) on http://localhost:8080, DAG lawrag_data_pipeline
	docker compose -f docker/docker-compose.yml up -d --wait postgres qdrant
	@docker compose -f docker/docker-compose.yml exec -T postgres \
		psql -U lawrag -tAc "SELECT 1 FROM pg_database WHERE datname = 'airflow'" | grep -q 1 || \
		docker compose -f docker/docker-compose.yml exec -T postgres createdb -U lawrag airflow
	AIRFLOW_UID=$$(id -u) docker compose -f docker/docker-compose.yml --profile airflow up -d --build airflow

airflow-down:     ## Stop and remove the Airflow container; run history stays in database airflow
	docker compose -f docker/docker-compose.yml --profile airflow rm -s -f airflow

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

update-check:     ## Phase 2: what vbpl published or republished since the last update (by publicDate); writes nothing
	$(PY) -m lawrag.vbpl.updates --dry-run $(ARGS)

update-fetch:     ## Phase 2: fetch new/republished/affected docs into data/raw, then run discover crawl ... (ARGS=--full refetches all)
	$(PY) -m lawrag.vbpl.updates $(ARGS)

process:          ## Phase 2: clean, parse and chunk data/raw -> data/processed/chunks.jsonl
	$(PY) -m lawrag.processing.pipeline

generate-article-metadata: ## Phase 2: generate resumable titles/summaries for untitled Articles via configured LLM
	$(PY) -m lawrag.processing.generate_article_metadata $(ARGS)

metadata-pull:  ## Download shared generated Article metadata from the HF dataset
	@if [ -f data/processed/generated_article_metadata.jsonl ]; then \
		echo "Cache đã tồn tại; hãy sao lưu hoặc dời file rồi chạy lại để tránh ghi đè"; exit 1; fi
	$(HF) download $(HF_DATASET) processed/generated_article_metadata.jsonl --repo-type dataset --local-dir data

metadata-push:  ## Upload generated Article metadata cache to the shared HF dataset
	@test -s data/processed/generated_article_metadata.jsonl || \
		(echo "không thấy cache; chạy make generate-article-metadata trước"; exit 1)
	$(HF) upload $(HF_DATASET) data/processed/generated_article_metadata.jsonl processed/generated_article_metadata.jsonl --repo-type dataset --commit-message "Update generated Article metadata"

formula-audit:    ## Phase 2: list chunks/images where vbpl lost a formula; patched ones from processing/formula_patches.py
	$(PY) -m lawrag.processing.formula_patches --audit $(ARGS)

formula-scope:    ## Phase 4: tier-1 scope of formula cards (6 core laws + docs linked by code 3/9) -> data/formula_cards/coverage.csv, keeps labels
	$(PY) -m lawrag.agent.formula_scope $(ARGS)

formula-cards-check: ## Phase 4: check formula cards in data/formula_cards against chunks.jsonl (quotes, numbers, AST)
	$(PY) -m lawrag.agent.formula_cards check $(ARGS)

knowledge:        ## Phase 2: relations, article-level validity and definitions -> data/processed
	$(PY) -m lawrag.processing.knowledge

corpus-stats:     ## Phase 2: corpus statistics from chunks.jsonl and data/raw -> docs/notes/corpus-stats.md
	$(PY) -m lawrag.processing.stats --index-tag index-$(INDEX_ID) $(ARGS)

migrate:          ## Apply Alembic migrations to POSTGRES_DSN (needs the database up)
	$(PY) -m alembic upgrade head

migration:        ## Autogenerate a migration offline against SQLite: make migration M="add x"
	rm -f .tmp-schema.sqlite
	ALEMBIC_URL=sqlite:///.tmp-schema.sqlite .venv/bin/alembic upgrade head
	ALEMBIC_URL=sqlite:///.tmp-schema.sqlite .venv/bin/alembic revision --autogenerate -m "$(M)"
	rm -f .tmp-schema.sqlite

index:            ## Phase 2: embed data/processed/chunks.jsonl with BGE-M3 and upsert into Qdrant
	$(PY) -m lawrag.processing.indexer

index-payload:    ## Phase 2: rewrite Qdrant payloads from chunks.jsonl, keep vectors (refuses if embedded text changed)
	$(PY) -m lawrag.processing.indexer --payload-only

index-sync:       ## Phase 2: embed only new/changed chunks on CPU, drop stale points, rewrite payloads (stops above 2000 chunks)
	$(PY) -m lawrag.processing.indexer --sync $(ARGS)

validity-roll:    ## Phase 2: roll document-level validity labels to today (VN time) in PostgreSQL and Qdrant (ARGS="--dry-run --today YYYY-MM-DD")
	$(PY) -m lawrag.processing.validity_roll $(ARGS)

load-db:          ## Phase 2: load documents, articles, relations, validity, definitions into PostgreSQL
	$(PY) -m lawrag.processing.loader

reindex:          ## Phase 2: rebuild everything from data/raw (process, knowledge, index --recreate, load-db)
	$(PY) -m lawrag.processing.pipeline
	$(PY) -m lawrag.processing.knowledge
	$(PY) -m lawrag.processing.indexer --recreate
	$(PY) -m lawrag.processing.loader

search:           ## Phase 3: real retrieval on the indexed corpus: make search Q="câu hỏi" [ARGS=--mode no-rerank]
	$(PY) -m lawrag.retrieval.search "$(Q)" $(ARGS)

testset:          ## Phase 3: question sheet (CSV) -> data/testset/questions.jsonl, every label checked against the corpus
	$(PY) -m lawrag.eval.testset $(ARGS)

eval-retrieval:   ## Phase 3: Recall@k, MRR, nDCG on the test set (semantic, no-rerank, hybrid) -> docs/results/retrieval
	$(PY) -m lawrag.eval.retrieval_eval $(ARGS)

eval-tune:        ## Phase 3: grid over top_k, rrf_k, rerank on/off; pick by dev -> docs/results/retrieval/*-tune.json
	$(PY) -m lawrag.eval.retrieval_tune $(ARGS)

eval-plots:       ## Phase 3: charts from retrieval results -> docs/results/figures (needs the eval extra)
	$(PY) -m lawrag.eval.plots $(or $(FILES),$$(ls -t docs/results/retrieval/*.json | head -2)) $(ARGS)

eval-citations:   ## Phase 6: citation, numeric-answer and baseline outcome metrics -> docs/results
	$(PY) -m lawrag.eval.citation_eval $(ARGS)

eval-compare:     ## Phase 6: per-question A vs B (agent vs baseline): win/loss/tie, McNemar, bootstrap CI -> docs/results
	$(PY) -m lawrag.eval.compare_runs $(ARGS)

eval-cv:          ## Phase 6: stratified 5-fold CV over all questions: mean ± std per fold, bootstrap CI, McNemar (deviation #91)
	$(PY) -m lawrag.eval.cv $(ARGS)

eval-repeats:     ## Phase 6: repeated runs on the balanced split: mean ± std over runs, McNemar vs the first label (deviation #97)
	$(PY) -m lawrag.eval.repeats $(ARGS)

eval-answers:     ## Phase 6: answer quality with TypeSafe Jev (score|summary|compare|check) -> docs/results/judge
	$(PY) -m lawrag.eval.answer_eval $(ARGS)

judge-sheet:     ## Phase 6: sample 30 answers for hand labelling -> data/testset/judge_labels.csv (refuses to overwrite)
	$(PY) -m lawrag.eval.judge_agreement sheet $(ARGS)

judge-agree:     ## Phase 6: Jev vs hand labels, kappa/Spearman/false-accept -> docs/results/judge/agreement.md
	$(PY) -m lawrag.eval.judge_agreement agree $(ARGS)

judge-det:       ## Phase 6: judge vs deterministic composite correctness on every judged answer -> docs/results/judge/judge-vs-det.md
	$(PY) -m lawrag.eval.judge_agreement det $(ARGS)

testset-hitl:     ## Phase 6: clarify (HITL) sheet -> data/testset/questions_hitl.jsonl, labels checked against the corpus
	SNAPSHOT_DATE=$${SNAPSHOT_DATE:-2026-01-01} $(PY) -m lawrag.eval.testset --csv data/testset/questions_hitl.csv --out data/testset/questions_hitl.jsonl $(ARGS)

testset-batch3:   ## Phase 6: batch 3 sheet (150 questions, official test after the freeze) -> data/testset/questions_batch3.jsonl
	SNAPSHOT_DATE=$${SNAPSHOT_DATE:-2026-01-01} $(PY) -m lawrag.eval.testset --csv data/testset/questions_batch3.csv --out data/testset/questions_batch3.jsonl $(ARGS)

testset-batch4:   ## Phase 6: batch 4 sheet (47 questions so every group has 75, issue #166, all split test) -> data/testset/questions_batch4.jsonl
	SNAPSHOT_DATE=$${SNAPSHOT_DATE:-2026-01-01} $(PY) -m lawrag.eval.testset --csv data/testset/questions_batch4.csv --out data/testset/questions_batch4.jsonl --split test $(ARGS)

agent-hitl:       ## Phase 6: run the agent with HITL on, answering clarify questions from the sheet (needs vLLM, PostgreSQL)
	INDEX_ID=$(INDEX_ID) $(PY) -m lawrag.agent.run_baseline --hitl --split all --limit 0 $(ARGS)

baseline-dev:     ## Phase 4: run the baseline graph on 10 dev questions (needs vLLM up) -> docs/results/baseline
	INDEX_ID=$(INDEX_ID) $(PY) -m lawrag.agent.run_baseline --split dev --limit 10 $(ARGS)

agent-dev:        ## Phase 4: run the agent graph (v0: as_of + filter_validity + verify) on 10 dev questions (needs vLLM up)
	INDEX_ID=$(INDEX_ID) $(PY) -m lawrag.agent.run_baseline --graph agent --split dev --limit 10 $(ARGS)

rerank-check:     ## Phase 3: remote (tei or vllm) reranker must match the in-process one before enabling it
	$(PY) -m lawrag.retrieval.rerank_check $(ARGS)

llm-check:        ## Phase 1: test chat, thinking off, structured output and tool calling on LLM_BASE_URL (needs network)
	$(PY) -m lawrag.agent.llm_check $(ARGS)

langfuse-check:   ## Phase 1: verify the Langfuse Cloud keys in .env (prints OK/host only, never the keys)
	$(PY) -m lawrag.agent.langfuse_check

data-pull:        ## Raw data + Qdrant index of snapshot $(SNAPSHOT) from HF, then make up (public, no token)
	$(MAKE) data-pull-raw
	$(MAKE) up
	$(MAKE) index-pull

data-pull-raw:    ## Download data/raw of snapshot $(SNAPSHOT) from the HF dataset
	@if [ -n "$$(ls -A data/raw 2>/dev/null | grep -v '^.gitkeep$$')" ]; then \
		echo "data/raw đã có dữ liệu; dời nó sang chỗ khác rồi chạy lại (không bao giờ ghi đè raw)"; exit 1; fi
	$(HF) download $(HF_DATASET) --repo-type dataset --revision snapshot-$(SNAPSHOT) --include "raw/*" --local-dir data
	@echo "manifest: $$(wc -l < data/raw/manifest.jsonl) văn bản, snapshot $(SNAPSHOT)"

data-push:        ## Upload data/raw to the HF dataset and tag it snapshot-$(SNAPSHOT) (needs hf auth login)
	$(HF) upload $(HF_DATASET) data/raw raw --repo-type dataset --delete "*" --commit-message "Add raw snapshot $(SNAPSHOT)"
	$(HF) repos tag create $(HF_DATASET) snapshot-$(SNAPSHOT) --repo-type dataset

index-pull:       ## Download the Qdrant index $(INDEX_ID) from HF and restore it (Qdrant must be up)
	@if curl -sf "$(QDRANT_URL)/collections/$(COLLECTION)" >/dev/null; then \
		echo "Qdrant đã có collection $(COLLECTION); muốn thay bằng index trên HF thì xóa trước:"; \
		echo "  curl -X DELETE $(QDRANT_URL)/collections/$(COLLECTION)"; exit 1; fi
	$(HF) download $(HF_DATASET) qdrant/$(INDEX_FILE) --repo-type dataset --revision index-$(INDEX_ID) --local-dir $(INDEX_DIR)
	curl -sf -X POST "$(QDRANT_URL)/collections/$(COLLECTION)/snapshots/upload?priority=snapshot" \
		-F "snapshot=@$(INDEX_DIR)/qdrant/$(INDEX_FILE)" >/dev/null
	@curl -sf "$(QDRANT_URL)/collections/$(COLLECTION)" | $(PY) -c \
		"import sys,json; r=json.load(sys.stdin)['result']; print('index:', r['points_count'], 'point,', r['status'])"
	$(MAKE) index-ensure

create-admin:     ## Phase 5: grant admin to EMAIL (creates the account if missing, asks for its password): make create-admin EMAIL=you@example.com
	$(PY) -m lawrag.api.manage create-admin --email $(EMAIL)

reset-password:   ## Phase 5: set a new password for EMAIL (asks for it) and log out all its sessions: make reset-password EMAIL=user@example.com
	$(PY) -m lawrag.api.manage reset-password --email $(EMAIL)

purge-old:        ## Phase 5: count data older than RETENTION_DAYS (query text, escalations, guest threads); delete with ARGS=--apply, other age with ARGS="--days 30"
	$(PY) -m lawrag.api.manage purge-old $(ARGS)

api:              ## Phase 5: run the FastAPI backend on API_HOST:API_PORT; ARGS="--reload" while editing code
	$(PY) -m uvicorn lawrag.api.main:app --host $(API_HOST) --port $(API_PORT) $(ARGS)

api-up:           ## Phase 5: build and run the API container (profile api) on 127.0.0.1:API_PORT; ui of web/ reaches it as http://api:8090
	docker compose -f docker/docker-compose.yml --profile api up -d --build --wait api

api-down:         ## Phase 5: stop and remove the API container
	docker compose -f docker/docker-compose.yml --profile api rm -s -f api

# Dự phòng ngày demo (deviation #23): đổi endpoint LLM bằng `.env.override` (config.py và compose đọc
# sau .env), không sửa .env. Container api đang chạy thì tạo lại riêng nó; chạy bằng `make api` thì in
# lời nhắc chạy lại. Xong in /ready để thấy LLM đang trỏ đâu.
define restart_api
	@if docker compose -f docker/docker-compose.yml --profile api ps --status running --services 2>/dev/null | grep -qx api; then \
		INDEX_ID=$(INDEX_ID) docker compose -f docker/docker-compose.yml --profile api up -d --no-deps --force-recreate --wait api && \
		$(PY) -c "import json, urllib.request; d = json.load(urllib.request.urlopen('http://127.0.0.1:$(API_PORT)/ready', timeout=15)); print('ready:', d['status'], '| llm:', d['checks']['llm'])"; \
	else \
		echo "container api không chạy: nếu API đang chạy bằng 'make api' thì dừng (Ctrl+C) và chạy lại 'make api'"; \
	fi
endef

demo-fallback:    ## Phase 6: switch the LLM to the hosted fallback in .env.demo-fallback (writes .env.override) and restart the API
	@test -f .env.demo-fallback || { echo "thiếu .env.demo-fallback: cp .env.demo-fallback.example .env.demo-fallback rồi điền LLM_API_KEY"; exit 1; }
	@! grep -qE '^LLM_API_KEY=(changeme)?\s*$$' .env.demo-fallback || { echo "LLM_API_KEY trong .env.demo-fallback chưa điền khóa thật"; exit 1; }
	cp .env.demo-fallback .env.override
	@echo "đang dùng LLM dự phòng (.env.override); quay về vLLM: make demo-primary"
	$(restart_api)

demo-primary:     ## Phase 6: back to the self-hosted vLLM in .env (removes .env.override) and restart the API
	rm -f .env.override
	@echo "đang dùng LLM trong .env (vLLM tự host)"
	$(restart_api)

# GPU trên Modal (deviation #99): vLLM + reranker chung một card A10, app ở deploy/modal_gpu.py.
# Cần modal CLI (uv tool install modal), `modal token new` và secret lawrag-gpu (docs/huong-dan-chay.md
# mục 3.7.2). Container còn sống là tính tiền GPU; rảnh 10 phút thì Modal tự tắt, xong buổi thì modal-down.
MODAL ?= modal
MODAL_APP ?= lawrag-gpu

modal-up:         ## Phase 6: deploy vLLM + reranker on one Modal A10, wake the container, print the env vars to export
	@command -v $(MODAL) >/dev/null || { echo "chưa có modal CLI: uv tool install modal (rồi modal token new)"; exit 1; }
	@log=$$(mktemp); $(MODAL) deploy deploy/modal_gpu.py 2>&1 | tee $$log; \
	llm=$$(grep -o 'https://[^ ]*lawrag-llm[^ ]*\.modal\.run' $$log | head -1); \
	rerank=$$(grep -o 'https://[^ ]*lawrag-rerank[^ ]*\.modal\.run' $$log | head -1); rm -f $$log; \
	if [ -z "$$llm" ] || [ -z "$$rerank" ]; then echo "không thấy hai URL *.modal.run: deploy lỗi, xem log phía trên"; exit 1; fi; \
	echo "đánh thức container (lần đầu tải ~12 GB trọng số vào Volume, tới 20 phút; các lần sau vài phút)..."; \
	code=000; for i in $$(seq 1 15); do \
		code=$$(curl -s -o /dev/null -w '%{http_code}' -m 170 -H "Authorization: Bearer $${LLM_API_KEY:-none}" "$$llm/health"); \
		if [ "$$code" = 200 ] || [ "$$code" = 401 ]; then break; fi; sleep 10; done; \
	case $$code in \
		200) echo "LLM sẵn sàng, LLM_API_KEY trong shell khớp secret";; \
		401) echo "LLM sẵn sàng nhưng trả 401: chưa export LLM_API_KEY hoặc khác giá trị trong secret lawrag-gpu";; \
		*) echo "chưa sẵn sàng (HTTP $$code): xem log bằng 'modal app logs $(MODAL_APP)', chạy lại make modal-up"; exit 1;; \
	esac; \
	echo ""; echo "LLM:      $$llm/v1"; echo "Reranker: $$rerank/<LLM_API_KEY>"; \
	echo "Trong shell đã export LLM_API_KEY (giá trị của secret), đặt thêm:"; \
	echo "  export LLM_BASE_URL=$$llm/v1 LLM_MODEL=Qwen/Qwen3-14B-AWQ LLM_PROVIDER_KIND=vllm"; \
	echo "  export RERANKER_BACKEND=vllm RERANKER_URL=\"$$rerank/\$$LLM_API_KEY\""; \
	echo "rồi make llm-check && make rerank-check trước khi đo; xong buổi: make modal-down"

modal-down:       ## Phase 6: stop the Modal app (no GPU billed afterwards; weights stay in the Volume)
	$(MODAL) app stop $(MODAL_APP) -y
	@echo "đã dừng; kiểm bằng: $(MODAL) app list (lawrag-gpu phải là stopped)"

# Judge Qwen3-32B-AWQ trên Modal (deviation #79): app riêng lawrag-judge, một card L40S, deploy/modal_judge.py.
# Dùng chung secret lawrag-gpu với modal-up; rảnh 5 phút thì Modal tự tắt, xong buổi chấm thì judge-down.
JUDGE_APP ?= lawrag-judge

judge-up:         ## Phase 5: deploy the Qwen3-32B judge on one Modal L40S, wake the container, print the env vars to export
	@command -v $(MODAL) >/dev/null || { echo "chưa có modal CLI: uv tool install modal (rồi modal token new)"; exit 1; }
	@log=$$(mktemp); $(MODAL) deploy deploy/modal_judge.py 2>&1 | tee $$log; \
	url=$$(grep -o 'https://[^ ]*lawrag-judge[^ ]*\.modal\.run' $$log | head -1); rm -f $$log; \
	if [ -z "$$url" ]; then echo "không thấy URL *.modal.run: deploy lỗi, xem log phía trên"; exit 1; fi; \
	echo "đánh thức container (lần đầu tải ~19 GB trọng số vào Volume, tới 20 phút; các lần sau vài phút)..."; \
	code=000; for i in $$(seq 1 15); do \
		code=$$(curl -s -o /dev/null -w '%{http_code}' -m 170 -H "Authorization: Bearer $${LLM_API_KEY:-none}" "$$url/health"); \
		if [ "$$code" = 200 ] || [ "$$code" = 401 ]; then break; fi; sleep 10; done; \
	case $$code in \
		200) echo "judge sẵn sàng, LLM_API_KEY trong shell khớp secret";; \
		401) echo "judge sẵn sàng nhưng trả 401: chưa export LLM_API_KEY hoặc khác giá trị trong secret lawrag-gpu";; \
		*) echo "chưa sẵn sàng (HTTP $$code): xem log bằng 'modal app logs $(JUDGE_APP)', chạy lại make judge-up"; exit 1;; \
	esac; \
	echo ""; echo "Judge: $$url/v1"; \
	echo "Trong shell đã export LLM_API_KEY (giá trị của secret), đặt thêm:"; \
	echo "  export JUDGE_BACKEND=qwen JUDGE_BASE_URL=$$url/v1 JUDGE_MODEL=Qwen/Qwen3-32B-AWQ JUDGE_API_KEY=\"\$$LLM_API_KEY\""; \
	echo "rồi make eval-answers ARGS=\"check --file <run.jsonl>\" trước khi chấm; xong buổi: make judge-down"

judge-down:       ## Phase 5: stop the Modal judge app (no GPU billed afterwards; weights stay in the Volume)
	$(MODAL) app stop $(JUDGE_APP) -y
	@echo "đã dừng; kiểm bằng: $(MODAL) app list (lawrag-judge phải là stopped)"

# Một buổi GPU trên Modal không cần ngồi canh: hàng đợi job (deploy/session_jobs.toml), chặn chi phí ước
# lượng ở 29 USD (credit 30), tự dừng app khi xong, bị ngắt hay chạm ngưỡng. Cần LLM_API_KEY trong shell.
modal-session:    ## Phase 6: run the queued Modal GPU jobs under a spend cap, stop the apps when done (ARGS="--phase measure|judge --dry-run")
	$(PY) deploy/modal_session.py $(ARGS)

# Buổi đo tải (deviation #24): monitoring-up -> loadtest-api -> loadtest (lặp với USERS khác) -> monitoring-down.
# VLLM_METRICS: địa chỉ /metrics của vLLM trên GPU thuê, ví dụ http://1.2.3.4:41234 (cổng public của Vast)
# hoặc http://host.docker.internal:8000 (SSH tunnel bind 0.0.0.0 trên máy); để trống thì chỉ đo API.
VLLM_METRICS ?=
USERS ?= 1
SPAWN ?= 1
TIME ?= 5m
LOADTEST_ENDPOINT ?= invoke
# Cache truy xuất của API khi đo: true|false; `make loadtest-api CACHE=...` rồi `make loadtest CACHE=...`
CACHE ?= false
LABEL ?= $(shell date +%Y%m%d)-$(LOADTEST_ENDPOINT)-cache-$(CACHE)

mail-up:          ## Mailpit for dev mail (SMTP 127.0.0.1:1025, inbox http://localhost:8025); set MAIL_BACKEND=smtp in .env
	docker compose -f docker/docker-compose.yml --profile mail up -d mailpit

mail-down:        ## Stop Mailpit (caught mails are dropped)
	docker compose -f docker/docker-compose.yml --profile mail rm -s -f mailpit

monitoring-up:    ## Phase 5: Prometheus (127.0.0.1:9090) + Grafana (127.0.0.1:3001) for a load-test session: make monitoring-up VLLM_METRICS=http://<ip>:<port>
	@mkdir -p docker/monitoring/targets
	@if [ -z "$(VLLM_METRICS)" ]; then echo '[]' > docker/monitoring/targets/vllm.json; \
	else url="$(VLLM_METRICS)"; \
		case "$$url" in *://*) scheme=$${url%%://*}; rest=$${url#*://};; *) scheme=http; rest=$$url;; esac; \
		printf '[{"targets": ["%s"], "labels": {"__scheme__": "%s"}}]\n' "$${rest%%/*}" "$$scheme" \
			> docker/monitoring/targets/vllm.json; fi
	@echo "vLLM target: $$(cat docker/monitoring/targets/vllm.json)"
	docker compose -f docker/docker-compose.yml --profile monitoring up -d prometheus grafana

monitoring-down:  ## Phase 5: stop Prometheus and Grafana (their data volumes stay)
	docker compose -f docker/docker-compose.yml --profile monitoring rm -s -f prometheus grafana

loadtest-api:     ## Phase 6: (re)start the API container for load tests: rate limit, HITL and Langfuse off; CACHE=true|false
	LOADTEST_CACHE=$(CACHE) docker compose -f docker/docker-compose.yml -f docker/docker-compose.loadtest.yml --profile api up -d --build --wait api

loadtest:         ## Phase 6: Locust headless against the API container: make loadtest USERS=4 TIME=5m [LOADTEST_ENDPOINT=stream] -> docs/results/loadtest
	@mkdir -p docs/results/loadtest
	LOCUST_UID=$$(id -u) LOADTEST_ENDPOINT=$(LOADTEST_ENDPOINT) docker compose -f docker/docker-compose.yml --profile loadtest run --rm locust \
		-f /mnt/locustfile.py --headless --host http://api:8090 -u $(USERS) -r $(SPAWN) -t $(TIME) \
		--csv /mnt/results/$(LABEL)-u$(USERS) --only-summary --exit-code-on-error 0
	$(PY) -m lawrag.eval.loadtest_report

loadtest-report:  ## Phase 6: table of p50/p95/throughput per run from docs/results/loadtest/*_stats.csv -> summary.md
	$(PY) -m lawrag.eval.loadtest_report

admin-traffic:    ## Phase 6: ask ~50 testset questions through the running API (HITL on) so /admin has real data -> data/admin_traffic; ARGS=--dry-run prints the plan
	$(PY) -m lawrag.eval.admin_traffic --api http://$(API_HOST):$(API_PORT) $(ARGS)

index-ensure:     ## Create payload indexes the running Qdrant collection is missing (after index-pull)
	$(PY) -m lawrag.storage.qdrant

index-push:       ## Snapshot the Qdrant collection, upload it to HF and tag index-$(INDEX_ID) (needs hf auth login)
	@mkdir -p $(INDEX_DIR)/qdrant
	@name=$$(curl -sf -X POST "$(QDRANT_URL)/collections/$(COLLECTION)/snapshots" | \
		$(PY) -c "import sys,json; print(json.load(sys.stdin)['result']['name'])") && \
	curl -sf -o $(INDEX_DIR)/qdrant/$(INDEX_FILE) "$(QDRANT_URL)/collections/$(COLLECTION)/snapshots/$$name" && \
	curl -sf -X DELETE "$(QDRANT_URL)/collections/$(COLLECTION)/snapshots/$$name" >/dev/null
	@ls -lh $(INDEX_DIR)/qdrant/$(INDEX_FILE)
	$(HF) upload $(HF_DATASET) $(INDEX_DIR)/qdrant/$(INDEX_FILE) qdrant/$(INDEX_FILE) --repo-type dataset --commit-message "Add Qdrant index $(INDEX_ID)"
	$(HF) repos tag create $(HF_DATASET) index-$(INDEX_ID) --repo-type dataset
