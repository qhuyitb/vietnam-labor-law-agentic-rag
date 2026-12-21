# CLAUDE.md

Hướng dẫn cho Claude Code khi làm việc trong repo này. Đọc trước khi làm bất cứ việc gì.

## Dự án

Đồ án: **Xây dựng hệ thống Agentic RAG hỗ trợ tra cứu và hỏi đáp pháp luật lao động Việt Nam.**

Tài liệu gốc là `docs/De_cuong_so_bo_v2.docx` (đề cương sơ bộ). Mọi quyết định thiết kế bên dưới
lấy từ đề cương đó. Khi đề cương và code mâu thuẫn, hỏi người dùng rồi sửa cả hai cho khớp.

Kế hoạch công việc nằm ở `TODO.md`. Xem mục "Quy trình làm việc" bên dưới.

## Trạng thái hiện tại

Trên `main` (cập nhật 30/09/2026): GĐ 2 gần xong trên dữ liệu thật (`vbpl/` discover, crawl,
coverage, delta; `processing/` cleaner, parser, chunker, knowledge, indexer, loader; `storage/`
11 bảng + Qdrant; kho ~2.150 văn bản, ~32.700 chunk). GĐ 3 có code `retrieval/` (semantic,
keyword, hybrid, filters, rerank) chưa chạy với mô hình thật. GĐ 4–6 (`agent/`, `tools/`, `api/`,
`ui/`, `eval/`) chưa có logic; bản nháp chạy nhanh nằm ở branch `dev`, khi mâu thuẫn thì `main`
là chuẩn. Xem `TODO.md` để biết việc kế tiếp.

## Quyết định đã chốt (không mở lại trừ khi người dùng yêu cầu)

- **LLM:** Qwen3-14B ở mọi môi trường, chỉ khác nơi chạy.
  - Dev, test, eval và demo: **đều self-host** Qwen3-14B AWQ int4 bằng vLLM trên GPU thuê theo
    buổi, 1 card 24GB (máy cá nhân yếu nên không chạy LLM trên máy). Không dùng API host sẵn
    khi dev hay test (deviation #38).
    Bật tool calling (parser hermes), structured output theo JSON schema, tắt thinking mode
    ở mọi node (deviation #60), context 16k. **Mọi số liệu đánh giá đo trên bản self-host.**
  - Code không đổi giữa hai chế độ. Chỉ đổi `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` trong `.env`.
  - **Không dùng API thương mại (Gemini/GPT/Claude) ở bất kỳ khâu nào.** Provider host Qwen3-14B
    (OpenRouter/DeepInfra hoặc tương đương) **chỉ** là **dự phòng khẩn cấp ngày demo** khi pod GPU
    lỗi (`make demo-fallback`, #23), không dùng lúc dev, test hay eval.
  - LLM-as-judge: Qwen3-32B AWQ tự host bằng vLLM, temperature 0, tắt thinking (người dùng chốt
    14/12, quay lại đúng đề cương; Jev qua API của deviation #79 đã bỏ, chỉ giữ cờ `JUDGE_BACKEND=jev`
    để tái lập số cũ). Lưu ý khi báo cáo: Qwen chấm Qwen. Độ đo tất định (Recall@k, trích dẫn,
    đủ căn cứ, kết quả số) là bằng chứng chính, judge chỉ bổ trợ.
  - LLM hệ thống giữ temperature 0,1 (gần tất định, tránh greedy) và đổi seed 42–46 giữa các lượt
    đo lặp để đo độ dao động (người dùng chốt 14/12).
- **GPU thuê theo buổi, không dài hạn:** RunPod với network volume (trọng số + cache biên dịch)
  và pod template cố định; script `gpu-up` / `gpu-down` qua API; tạo pod mới mỗi lần, terminate
  khi xong, không stop/start. Danh sách card dự phòng 4090 → 3090 → A5000 → L4.
  Vast.ai là đường đã chạy thật; Modal là lựa chọn thêm (`make modal-up` / `modal-down`,
  deviation #99). Judge Qwen3-32B cần card 48GB (Modal L40S qua `make judge-up` / `judge-down`,
  hoặc Vast), chạy sau buổi đo trên các file jsonl đã lưu.
- **Hạ tầng ứng dụng:** Qdrant, PostgreSQL, Redis, FastAPI, giao diện Next.js chạy Docker Compose
  trên máy cá nhân; **không có VPS**, demo mở ra Internet bằng Cloudflare Quick Tunnel,
  CD dừng ở build/push image lên GHCR (deviation #27). Embedding câu hỏi chạy CPU trong tiến trình API,
  không tách service (#81), phải kiểm vector khớp bản đã index (#25). **Reranker: dev chạy CPU trong tiến trình, eval và demo chạy trên GPU box
  cạnh vLLM** (TEI bản GPU, `RERANKER_BACKEND=tei`, kiểm `make rerank-check` trước khi bật; TEI bản
  CPU hết RAM với bge-reranker-v2-m3, deviation #30). GPU box chạy vLLM (bật prefix caching, #21)
  và reranker.
  Langfuse dùng Langfuse Cloud gói Hobby ở mọi khâu (deviation #12); số liệu báo cáo lấy từ
  `query_logs` và `docs/results`, không lấy từ trace trên Cloud (chỉ giữ 30 ngày).
- **Thiết kế tổng quát, API stateless (#20, #22):** PostgreSQL giữ state bền (PostgresSaver,
  sessions, query_logs, escalations); Redis chỉ giữ state nóng dùng chung (cache kết quả truy
  xuất sau interface `Cache`, rate limit). Không cache câu trả lời, không để lịch sử hội thoại ở
  Redis. `cache_enabled=false` khi đánh giá.
- **Vận hành:** Airflow điều phối pipeline dữ liệu, mỗi task gọi lại một lệnh `make` (#26);
  Prometheus + Grafana + Locust chỉ bật trong buổi đo tải (#24). Không dùng LiteLLM: dự phòng
  ngày demo là `make demo-fallback` đổi env và restart API (#23).
- **Embedding:** BGE-M3 (dense + sparse) → Qdrant, một collection cho hybrid search.
  **Reranker:** bge-reranker-v2-m3. Fine-tune embedding là tùy chọn, chỉ làm nếu Recall@k thấp.
- **Kiến trúc Agent:** Single Agent, lõi ReAct, đặt trong LangGraph StateGraph gồm 11 node:
  contextualize, route, plan (ba node này gộp thành 1 lượt gọi LLM), agent_retrieve,
  filter_validity, rerank, grade_context (3 mức kiểu CRAG), expand_or_rewrite, generate,
  verify_citations (tất định), self_critique.
- **Tool và node là hai thứ khác nhau.** Tool là thứ Agent tự chọn gọi. Node là bước bắt buộc.
  Mọi bước bảo đảm độ tin cậy (filter_validity, rerank, grade_context, verify_citations,
  self_critique) phải là node, không được cài thành tool.
- **8 tool:** search_legal, keyword_search, get_document, get_document_status,
  get_related_documents, lookup_definition, check_source, calculate. Không thêm tool mới nếu chưa hỏi.
  Tool thiết kế theo cấu trúc chung của văn bản pháp luật, không đặc thù lao động.
- **Không có web search.** Căn cứ pháp lý chỉ lấy từ kho. `check_source(ref)` chỉ được gọi khi
  get_document không thấy: tìm số hiệu/tên trên vbpl.vn, trả về "không tồn tại" hoặc
  "tồn tại nhưng chưa nạp" kèm link. Không tải, không nạp văn bản lúc chạy.
- **HITL dạng nhẹ, hai chỗ:** (1) hết vòng lặp mà ngữ cảnh vẫn "mơ hồ" thì `interrupt()`
  hỏi người dùng thêm chi tiết rồi truy xuất tiếp; (2) câu không trả lời được thì lưu vào
  PostgreSQL kèm ngữ cảnh và lý do (hàng đợi leo thang), có trang admin xem.
  Không cài vòng chuyên gia trả lời rồi nạp ngược vào kho (hướng phát triển).
  Khi chạy đánh giá phải tắt HITL bằng cờ `hitl_enabled=false`.
- **Bốn loại kết quả đầu ra** phải được ghi vào state (`outcome`): answered, clarify,
  refused (ngoài phạm vi), no_basis. Bảng kết quả đánh giá tách theo bốn loại này.
- **calculate:** bộ đánh giá biểu thức số học an toàn, tuyệt đối không dùng `eval`.
  LLM trích công thức từ điều luật, tool tính. Kết quả trả về kèm doc_id của điều luật.
- **Ngân sách gọi tool:** tối đa 4 lượt/lần chạy agent_retrieve, 3 vòng truy xuất ngoài,
  12 lượt tool cho toàn bộ một câu hỏi. Tool call trùng (cùng tool, cùng tham số) trả từ cache
  và kết thúc vòng trong ngay.
- **Không có nhánh cho LLM trả lời câu hỏi pháp lý bằng kiến thức nội tại.** Hết vòng lặp
  hoặc không có căn cứ thì trả lời kèm cảnh báo và liệt kê văn bản liên quan.
- **Dữ liệu:** vbpl.vn, văn bản trung ương về lao động, ưu tiên văn bản hợp nhất, snapshot
  có ghi ngày. Chunk = 1 Điều, tách xuống Khoản nếu quá dài, gắn chuỗi ngữ cảnh
  (Tên văn bản > Chương > Mục > tên Điều). Trạng thái hiệu lực ở cả cấp văn bản và cấp Điều.
- **Đánh giá:** bộ kiểm thử 150–200 câu, 5 nhóm, chia dev/test. LLM-as-judge là Qwen3-32B
  tự host (từ 14/12, deviation #79 cập nhật). Baseline "LLM không RAG" dùng đúng Qwen3-14B AWQ.

## Nguồn dữ liệu (kết quả khảo sát, chi tiết ở docs/notes/vbpl-survey.md)

- vbpl.vn mới là Next.js, HTML trang không có nội dung. **Không cào HTML trang web.**
- Lấy dữ liệu qua gateway JSON công khai, không token:
  `https://vbpl-bientap-gateway.moj.gov.vn/api/qtdc/public/doc/{id}` (+ `/history`, `/diagram`).
  Gửi kèm header `Referer: https://vbpl.vn/` và User-Agent giống trình duyệt.
- Toàn văn là HTML trong `documentContent.content`; văn bản mới có `<p id="<uuid>" class="prov-chapter|prov-article|prov-clause|prov-item">`.
  Parser đọc class trước, regex "Điều N." chỉ là đường dự phòng cho văn bản cũ, và phải log văn bản nào đi đường dự phòng.
- Quan hệ văn bản: `referenceType` là số, tra bảng ở docs/notes/vbpl-survey.md mục 5. Gặp mã lạ thì dừng, không gán mặc định.
- Trạng thái hiệu lực của nguồn có lỗi thật (Luật BHXH 41/2024 bị ghi hết hiệu lực). `filter_validity` phải đối chiếu effStatus với cạnh chiều vào 1/10/12 và gắn cờ mâu thuẫn.
- Lỗi 4xx từ gateway là vĩnh viễn, không retry. Tuần tự, ≥ 0,3 s giữa request.
- Lưu raw JSON theo id trong `data/raw/`, không bao giờ xóa; mọi lọc áp dụng lúc đọc.

## Công nghệ

Python 3.12+, LangGraph + LangChain, FastAPI, Next.js (React, giao diện; thay Streamlit từ 27/10, deviation #65; khu quản trị dùng shadcn/ui + Tailwind v4 + Recharts từ 27/11, trang công khai chuyển sau, deviation #85), Qdrant, PostgreSQL, vLLM,
Langfuse Cloud, Redis, Airflow, Prometheus + Grafana, Locust, RAGAS, Docker Compose,
GitHub Actions, Cloudflare Tunnel. Không dùng pyvi/underthesea: BGE-M3 không cần tách từ,
chuẩn hóa tiếng Việt là NFC trong cleaner (deviation #31).
Thu thập dữ liệu: `requests` gọi gateway JSON (Playwright chỉ khi cần cây điều khoản).

## Cấu trúc repo

Chia theo **chức năng**, không gom chung vào một thư mục `data/`. Mỗi package trả lời một câu hỏi
khác nhau: lấy dữ liệu ở đâu, biến đổi nó thế nào, lưu nó ra sao.

```
src/lawrag/
  config.py          cấu hình tập trung (pydantic-settings), mọi module đọc từ đây
  schemas.py         hợp đồng dữ liệu dùng chung: Chunk, ChunkMetadata

  vbpl/              NGUỒN — mọi thứ dính tới vbpl.vn, và chỉ ở đây mới gọi vbpl.vn
    client.py        client gateway JSON (doc / history / diagram / doc all) + lệnh check
    vocab.py         bảng mã referenceType và effStatus đóng băng, fail-loud khi mã lạ
    discover.py      mở rộng từ luật gốc theo quan hệ văn bản -> discovered.jsonl, edges.jsonl
    crawler.py       tải raw JSON, resume được -> data/raw, manifest.jsonl

  processing/        BIẾN ĐỔI — hàm thuần từ data/raw, không gọi mạng, chạy lại thoải mái
    cleaner.py       làm sạch HTML, chuẩn hóa NFC, giữ id và class prov-*
    parser.py        tách Phần/Chương/Mục/Điều/Khoản/Điểm, có đường dự phòng regex
    chunker.py       chunk 1 Điều, tách xuống Khoản khi dài, gắn chuỗi ngữ cảnh
    pipeline.py      lệnh chạy cả ba bước: data/raw -> data/processed/chunks.jsonl
    indexer.py       embedding + nạp Qdrant
    loader.py        nạp văn bản, Điều, quan hệ, hiệu lực, thuật ngữ vào PostgreSQL

  storage/           LƯU TRỮ — hình dạng dữ liệu nằm ở đâu
    raw.py           bố cục thư mục data/raw, đọc ghi json/jsonl
    models.py        19 bảng PostgreSQL (SQLAlchemy), Base cho Alembic
    db.py            DSN -> engine (driver psycopg 3), dùng chung cho loader và Alembic

  retrieval/         semantic, keyword, hybrid (RRF), lọc metadata, rerank
  tools/             8 tool của Agent
  agent/             state, nodes/, prompts/, graph
  eval/              bộ kiểm thử và script đo
  api/               FastAPI

web/                 giao diện Next.js (app Node riêng, chỉ gọi api/ qua HTTP; xem web/README.md)
tests/               gương của src: tests/vbpl, tests/processing, tests/storage
  processing/fixtures/   HTML mẫu (kiểu mới có class prov-*, kiểu cũ dùng div)
alembic/             migration (sinh offline bằng SQLite: make migration M="...")
docker/              docker-compose.yml, Dockerfile.airflow
dags/                DAG Airflow điều phối pipeline dữ liệu, mỗi task gọi một lệnh make (deviation #26)
docs/                đề cương, hình, notes, results
data/                raw / processed (không commit), testset (có commit)
```

Ba ranh giới phải giữ:
- Chỉ `vbpl/` được gọi vbpl.vn (nguồn dữ liệu ngoài). Package khác cần tra nguồn thì gọi hàm
  của `vbpl/`, ví dụ `tools/check_source.py` gọi `vbpl/lookup.py`. `processing/` và `storage/`
  chỉ đọc ghi file và cơ sở dữ liệu. Gọi LLM, Qdrant, PostgreSQL là hạ tầng, không tính.
- `processing/` không bao giờ ghi vào `data/raw`; đổi logic thì chạy lại, không crawl lại.
- `schemas.py` là hợp đồng giữa processing và retrieval, nên nó ở tầng gốc chứ không nằm trong
  package nào, tránh việc retrieval phải import ngược vào processing.

## Lệnh thường dùng

```bash
make setup      # tạo .venv, pip install -e ".[dev]", copy .env.example -> .env
make lint       # ruff check + format check
make format     # ruff format + fix
make test       # pytest, chỉ test offline (đúng tập CI chạy)
make test-all   # cả test mang marker models / integration / llm, xem tests/README.md
make up / down  # docker compose: Qdrant, PostgreSQL (container lawrag-postgres-1, lawrag-qdrant-1)
```

Máy này có `uv` (`~/.local/bin/uv`, chỉ dùng cho tool CLI cá nhân), nhưng môi trường
dự án vẫn là `.venv` tạo bằng `make setup`; Docker đã cài và `make up` đã chạy. Dùng `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`.
Trước khi commit phải chạy `make lint test` và pass.

## Quy ước code

- Provider (bf16) và self-host (AWQ) dùng cùng code. Gói cách tắt thinking mode
  (vLLM: `chat_template_kwargs.enable_thinking`; OpenRouter: `reasoning`) vào một hàm trong
  `agent/llm.py`, đọc từ config. Cố định temperature, seed, max_tokens trong config.

- Môi trường là `.venv` trong repo (tạo bằng `make setup`). **Không** `pip install` vào Python
  hệ thống (máy này chặn theo PEP 668).
- Lint/format: `ruff` (đã loại `*.md` khỏi phạm vi, xem lý do trong `pyproject.toml`). Test: `pytest`. Type hint cho mọi hàm public.
- **Chạy `make lint test` trước mỗi commit**, không chỉ `pytest`. CI chạy cả `ruff format --check` nên bỏ qua bước format là CI đỏ.
- Mỗi tool trả về kết quả có cấu trúc (pydantic model) gồm doc_id, số hiệu, vị trí điều khoản,
  nguyên văn, trạng thái hiệu lực.
- **Docstring và comment viết bằng tiếng Việt**, giữ nguyên thuật ngữ tiếng Anh (tool, node,
  embedding, rerank, structured output, endpoint, retry, snapshot). Tên biến, hàm, log và help
  của CLI thì tùy: mô tả cho người đọc bằng tiếng Việt, còn định danh giữ tiếng Anh.
  Commit message vẫn hoàn toàn bằng tiếng Anh.
- Prompt đặt trong `src/lawrag/agent/prompts/`, không viết inline trong node.
- Ví dụ few-shot trong prompt lấy từ tình huống lao động.
- Không hard-code đường dẫn, API key, endpoint. Tất cả qua `config.py`.
- Test bắt buộc cho: parser cấu trúc (liên tục số Điều), chunker, từng tool, calculate,
  verify_citations, filter_validity.

## Quy ước tài liệu

- **Mỗi package trong `src/lawrag/` có một `README.md`** gồm: package này trả lời câu hỏi gì,
  bảng các module và việc của từng module, những quyết định thiết kế phải giữ, **cách chạy**
  (lệnh `make` và dạng đầy đủ kèm cờ), đầu ra sinh ra file nào, và cách chạy test của package đó.
  Thêm module mới thì cập nhật bảng module trong README của package đó ngay trong cùng commit.
- Package chưa cài đặt vẫn có README ghi rõ "chưa cài đặt", thuộc giai đoạn nào trong `TODO.md`,
  và sẽ gồm những gì.
- `docs/huong-dan-chay.md` là hướng dẫn chạy tổng, đi từ máy trắng tới lúc có kho dữ liệu.
  Thêm lệnh `make` mới thì bổ sung vào đó, kèm đầu ra và cách kiểm tra kết quả đúng.
- `src/lawrag/README.md` là bản đồ mã nguồn, giữ cho khớp khi thêm hoặc đổi tên package.

- Sửa docx bằng script `python-docx` chạy trong venv ở scratchpad, thao tác ở mức run
  để giữ định dạng. Backup trước khi sửa. Sau khi sửa, convert sang PDF bằng
  `soffice --headless --convert-to pdf` để chắc file không hỏng.
- Hình vẽ nguồn là file `.drawio`. Ảnh trong docx là PNG nhúng, người dùng tự xuất và thay.
- `docs/Hinh1_pipeline_v2.drawio` = Hình 1, `docs/Hinh2_kien_truc_v2.drawio` = Hình 2,
  `docs/Hinh3_trien_khai_v2.drawio` = Hình 3 (kiến trúc triển khai, mục 4.5),
  `docs/img/architecture.drawio.svg` = sơ đồ kiến trúc bản draw.io đánh số 15 bước (SVG có nhúng
  diagram, mở bằng draw.io để sửa; nhãn để `html=0`, không `whiteSpace=wrap` để không sinh
  `foreignObject`; nền tối vẽ sẵn, xuất với `--theme light` để khóa màu). Không xóa.
- `docs/img/architecture.svg` = sơ đồ kiến trúc động hiện trong README (từ 27/11), SVG viết tay có
  CSS animation, sinh bằng `python docs/img/build_architecture.py`. Không sửa tay file SVG: sửa
  toạ độ, nhãn trong script rồi chạy lại. Đổi thành phần kiến trúc thì cập nhật cả hai sơ đồ.

## Quy trình làm việc

- **Không có nhật ký riêng.** Tiến độ chỉ ghi ở ba chỗ, mỗi chỗ một việc: `TODO.md` (làm gì,
  xong chưa, sản phẩm ở file nào, kèm số liệu chạy thật ngắn gọn), `docs/notes/deviations.md`
  (chỗ khác đề cương), `git log` (làm khi nào). Số liệu chạy thật dài thì ghi vào tài liệu của
  bước đó (`docs/thu-thap-du-lieu-review.md`, `docs/results/`), không lập file nhật ký.
- **Bám sát đề cương và TODO.md.** Không tự đổi thiết kế, không tự sửa docx, không làm việc
  ngoài TODO. Khi cài đặt hoặc khảo sát cho kết quả **khác với đề cương** (cách làm không khả
  thi, nguồn dữ liệu khác, con số khác, kỹ thuật khác), ghi ngay một dòng vào
  `docs/notes/deviations.md` (mục đề cương | đề cương viết | thực tế | đề xuất | trạng thái
  `chờ`) rồi làm tiếp theo cách gần đề cương nhất. Người dùng sẽ quyết định sửa docx hay đổi
  ý tưởng; chỉ đổi trạng thái dòng đó khi họ đã quyết. **Soát deviation thường xuyên**: sau mỗi
  đầu việc, đọc lại mục đề cương liên quan và tự hỏi lựa chọn vừa làm (thư viện, phương án chọn
  trong số đề cương liệt kê, con số, cách gọi tên) còn khớp nghĩa đen không; lệch cả chữ cũng ghi,
  ở mức `ghi nhận` nếu không cần quyết định.
- **Script chính của đồ án phải là code trong repo, người dùng tự chạy.** Mọi bước thuộc
  pipeline (thu thập từ gateway, làm sạch, parser, chunking, đánh chỉ mục, truy xuất, agent,
  đánh giá) viết thành module trong `src/lawrag/` có entry point CLI hoặc target Makefile, có test
  offline, có ghi cách chạy. Không coi WebFetch hay Python chạy tay từ phía Claude là sản phẩm
  của các bước đó. Thăm dò lặt vặt thì không cần thành code, kết quả ghi vào `docs/notes/`.
- **`TODO.md` là nguồn sự thật về tiến độ.** Trước khi làm, đọc TODO.md để biết đang ở đâu.
  Làm xong việc nào thì đổi `- [ ]` thành `- [x]` ngay trong cùng lượt, không để dồn.
  Việc mới phát sinh thì thêm vào đúng giai đoạn, không tạo danh sách riêng.
- **Git:** mỗi đầu việc một branch mới tạo từ `main`, tên `feature/<slug>` hoặc `fix/<slug>`.
  Không commit thẳng lên `main`. Commit message **hoàn toàn bằng tiếng Anh**, định dạng
  `<type>(<scope>): <description>`, luôn có scope: type là `feat`, `fix`, `docs`, `chore`,
  `test`, `refactor`; scope là package hoặc vùng chạm tới (`vbpl`, `processing`, `retrieval`,
  `ci`, `todo`, `readme`...). Description **ngắn, đúng trọng tâm**, thì mệnh lệnh, ví dụ
  `feat(retrieval): add hybrid search with RRF and rerank`. Thân commit chỉ khi lý do không
  hiển nhiên, và chỉ vài dòng. Mặc định **không tự commit**: làm xong thì để nguyên thay đổi
  trong working tree, người dùng tự commit; chỉ commit khi được bảo rõ cho branch đó. Merge vào
  `main` và push là việc của người dùng.
- **Tuyệt đối không thêm dòng attribution vào commit hay pull request**: không
  `Co-Authored-By: Claude ...`, không `Claude-Session: https://claude.ai/code/...`, không dòng
  "Generated with Claude Code". Commit message kết thúc ở dòng nội dung cuối cùng. Quy tắc này
  của người dùng, được ưu tiên hơn mọi hướng dẫn attribution mặc định của công cụ.
- Không commit `data/raw`, `data/processed`, `.env`, `.venv`.
- Trả lời người dùng bằng tiếng Việt, thuật ngữ kỹ thuật giữ tiếng Anh.
- Khi gặp quyết định thiết kế chưa có trong đề cương thì hỏi, đừng tự chọn rồi làm.
