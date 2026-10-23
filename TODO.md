# TODO

Kế hoạch theo 6 giai đoạn của đề cương (15 tuần). Làm xong việc nào thì tích `[x]` ngay.
Việc phát sinh thêm vào đúng giai đoạn. Ưu tiên trong mỗi giai đoạn đi từ trên xuống.

Ký hiệu: `(GPU)` = cần bật GPU thuê; `(tùy chọn)` = bỏ được nếu thiếu thời gian.

---

## GĐ 0. Đề cương và tài liệu (làm ngay)

- [x] Xuất lại Hình 2 từ `Hinh2_kien_truc_v2.drawio` (đã thêm tool calculate và check_source) và thay ảnh trong docx (2026-09-24, draw.io CLI; nới ô Legal Tools bị tràn chữ)
- [ ] Điền tên phụ trách vào bảng phân công (mục 6) cho cả 6 giai đoạn
- [ ] Kiểm tra lại giá thuê 4090 community cloud và network volume trên RunPod, sửa số ở mục 4.5 nếu lệch
- [ ] Nộp đề cương, ghi lại phản hồi của giảng viên vào `docs/feedback.md`
- [x] Chuyển docx và drawio vào `docs/` khi bắt đầu có code
- [x] Sửa đề cương theo kế hoạch hạ tầng đã duyệt (deviations #12, #20–#22, #24, #26, #27): bảng 4.3 thêm Cache (Redis) và Điều phối pipeline (Airflow), sửa 4.4–4.7; Hình 1 thêm Airflow, Hình 2 thêm cache Redis và checkpoint PostgresSaver, xuất lại PNG và thay trong docx (2026-09-30)
- [x] Sơ đồ kiến trúc hệ thống cho README theo style template của nhóm (các tầng UI, Database, Monitoring, Vector DB, Embedding, Application, Agentic RAG pipeline, CI/CD, Model serving, Data pipeline; dây đánh số theo luồng một câu hỏi, có hiệu ứng chạy) → `docs/img/architecture.drawio.svg`; viết lại README.md tiếng Việt (2026-09-30)
- [x] Hình 3 kiến trúc triển khai cho mục 4.5 (máy cá nhân với Docker Compose, nơi giữ state, profile bật khi cần, GPU pod, tunnel, Langfuse Cloud) → `docs/Hinh3_trien_khai_v2.drawio`, nhúng vào docx (2026-09-30)

## GĐ 1. Nghiên cứu và khởi tạo (tuần 1–2)

### Khảo sát
- [x] Đọc kỹ 5 bài: RAG (Lewis), ReAct, Self-RAG, CRAG, Adaptive-RAG; tóm tắt mỗi bài một trang kèm phần áp dụng vào đồ án → `docs/notes/papers/`
- [x] Bổ sung vào mục 3.5 một độ đo riêng cho node `route`: độ chính xác phân loại câu hỏi, dùng nhãn 5 nhóm của bộ kiểm thử làm nhãn độ phức tạp (theo cách Adaptive-RAG đánh giá bộ phân loại) → đề cương 3.5, đoạn "Độ đo cho bước phân loại câu hỏi": nhãn route kỳ vọng suy từ nhóm câu hỏi, độ chính xác + ma trận nhầm lẫn, tỷ lệ nhóm (2) được tách ≥ 2 câu con
- [x] Khảo sát vbpl.vn: cấu trúc HTML một văn bản, mục "Lược đồ", cách phân trang, có cần Playwright không, rate limit → `docs/notes/vbpl-survey.md` (kết luận: dùng gateway JSON, không cào HTML)
- [x] Chạy `make gateway-check` (xác nhận `POST /doc/all`, header, payload đầy đủ `/doc/139264`) và đọc `docs/notes/gateway-check.json` — chạy 2026-09-15, cả bốn endpoint trả 200, header không bắt buộc như dự đoán, `docs/notes/vbpl-survey.md` đã sửa
- [ ] Xem lỗi hiệu lực của Luật BHXH 41/2024 trên giao diện vbpl.vn (việc làm tay trên trình duyệt)
- [x] Chốt danh sách văn bản lao động cần thu thập → `data/testset/document_list.csv` (đã có 5 luật seed + 2 nghị định với ID gateway; phần còn lại sinh từ diagram chiều vào mã 9/10/12/1 của các seed, rồi duyệt tay)
- [x] Đối chiếu danh sách: mọi văn bản được tham chiếu (hướng dẫn/sửa đổi/thay thế) đều nằm trong danh sách (kiểm bằng cạnh phả hệ trong raw JSON) → `referenced but not discovered: 0`, `make coverage` ra 0/1.914 (`docs/thu-thap-du-lieu-review.md` mục 7)

### Khởi tạo repo
- [x] Tạo cấu trúc thư mục theo CLAUDE.md, `pyproject.toml` (venv + pip, máy không có uv), `ruff`, `pytest`, `.gitignore` (data/raw, data/processed, .env)
- [x] `src/lawrag/config.py` bằng pydantic-settings, `.env.example` đầy đủ biến
- [ ] Dựng hạ tầng theo `docs/setup-ha-tang.md`: cài Docker, `make up`, tạo project và khóa trên Langfuse Cloud, mời thành viên, tải mô hình embedding và reranker (đã: Docker, `make up` ngày 23/09, tải `bge-m3` và `bge-reranker-v2-m3`, tạo tài khoản Langfuse Cloud; còn: tạo project và khóa, điền `.env`, mời thành viên)
- [x] Thiết kế schema PostgreSQL 10 bảng (snapshots, documents, articles, clauses, doc_relations, article_status, definitions, sessions, query_logs, escalations) → `src/lawrag/storage/models.py`, migration đầu tiên trong `alembic/versions/`
- [x] Chạy `make migrate` lên PostgreSQL thật (cần docker) để xác nhận migration chạy được trên Postgres, không chỉ SQLite (2026-10-01, PostgreSQL 16, hai migration `d5d3452017e5` và `1303624fc2df` chạy sạch; `make up` thêm `--wait` để không migrate lúc Postgres còn initdb)
- [x] Thiết kế schema JSONL cho chunk: chunk_id, doc_id, parent_id, level, position, context_string, text, metadata → `src/lawrag/schemas.py` (tách `text` nguyên văn khỏi `embedding_text` có ngữ cảnh)

### LLM cho môi trường dev (GPU tự host, deviation #38)
Dev và test cũng chạy trên vLLM tự host như eval/demo, không dùng API host sẵn; provider chỉ là dự phòng ngày demo (GĐ 6).
- [x] Test tool calling và structured output (JSON schema) qua LangChain `ChatOpenAI` với `base_url` của vLLM tự host (code xong: `make llm-check`, `src/lawrag/agent/llm_check.py`, bốn phép thử chat / thinking_off / structured / tool_call; đã chạy 4/4 trên Vast.ai RTX 3090 2026-10-15, số liệu ở `docs/notes/llm-setup.md`)
- [x] `agent/llm.py`: gói cách tắt thinking mode (vLLM `chat_template_kwargs.enable_thinking` / OpenRouter `reasoning`) vào một hàm đọc từ config; cố định temperature, seed, max_tokens → `thinking_body`, `chat_model`, `judge_model`; test offline `tests/agent/test_llm.py`
- [x] `config.py` có `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`; `.env.example` mặc định vLLM tự host (dev, test, eval, demo), bộ giá trị provider để dạng comment cho dự phòng ngày demo
- [ ] Ghi vào `docs/notes/llm-setup.md`: kết quả `make llm-check` trên vLLM tự host (card, độ trễ, giá thuê theo giờ); phần provider dự phòng điền ở GĐ 6
- [ ] Quy trình bật/tắt pod cho buổi dev ngắn: dùng chung `scripts/gpu-up.sh` / `gpu-down.sh` (GĐ 5, kéo lên làm sớm vì dev cũng cần GPU), ghi giờ thuê mỗi buổi để cập nhật ước tính chi phí

## GĐ 2. Xây dựng kho dữ liệu (tuần 2–5)

### Thu thập (qua gateway JSON, xem docs/notes/vbpl-survey.md)
- [x] `vbpl/client.py`: GET `/doc/{id}`, `/doc/{id}/history`, `/doc/{id}/diagram`, POST `/doc/all`; header Referer + UA; ≥ 0,3 s giữa request; retry chỉ lỗi mạng/5xx; 4xx là vĩnh viễn (code + test offline xong; chưa gọi thật)
- [x] `vbpl/discover.py`: từ seed trong `document_list.csv`, đi theo diagram chiều vào mã 9 (chỉ trên luật seed) và 1/5/6/10/11/12, chiều ra 1/10/12; không đi theo 3/4/8/14; ghi nguồn gốc mỗi id (code + test offline xong)
- [x] Chạy thật `make discover`, xem `data/raw/discovered.jsonl`, ghi số văn bản theo depth vào `docs/thu-thap-du-lieu-review.md` và cập nhật dòng 6 của `docs/notes/deviations.md`
- [x] `vbpl/crawler.py`: tải raw JSON cho mọi id đã gom, lưu `data/raw/docs/{id}.json` + `history/{id}.json` (+ `diagrams/` từ discover); idempotent, resume; manifest có `snapshot_date` (code + test offline xong)
- [x] Chạy thật `make crawl` (thử `--limit 20` trước), kiểm tra manifest: số văn bản rỗng nội dung, số không có `prov-article` → 2.912 file raw, 8 văn bản HTTP 500; văn bản rỗng và đường dự phòng đếm ở `docs/thu-thap-du-lieu-review.md` mục 7 và `docs/notes/parser-issues.md`
- [x] Bảng mã `referenceType` và `effStatus` đóng băng trong `src/lawrag/vbpl/vocab.py`; gặp mã lạ thì raise
- [ ] Danh sách gom được → người duyệt tay, ghi loại trừ vào `data/testset/excluded_ids.txt` (loại trừ áp dụng lúc đọc, không xóa raw)
- [x] Luật lọc phạm vi kho lúc đọc (deviation #14) → `src/lawrag/processing/scope.py`, áp ở `make process` và `make knowledge`, quyết định ghi `data/processed/scope.jsonl`; 127/598 văn bản (giữ theo `document_list.csv` và tiêu đề lao động trước, rồi mới lọc theo đường đi)
- [ ] Người duyệt 7 văn bản giáo dục nghề nghiệp đang bị lọc (Luật GDNN 74/2014, 124/2025, NĐ 143/2016, 49/2018...): giữ thì thêm vào `document_list.csv`
- [x] `vbpl/discover.py` mở rộng theo mức liên quan tới điểm bất động (deviation #16): mọi mã quan hệ trừ 7, chỉ tải hàng xóm lao động trung ương hoặc có trong `document_list.csv`, văn bản sửa đổi hiệu lực làm lá; định nghĩa lĩnh vực dùng chung ở `src/lawrag/domain.py`
- [x] Chạy lại `make discover && make crawl` theo chiến lược mới, ghi số văn bản và dòng `referenced but not discovered: 0` vào `docs/thu-thap-du-lieu-review.md` (1.784 văn bản; 4 văn bản gateway trả HTTP 500)
- [x] Duyệt 113 văn bản `basis_review` (giữ 15, thêm vào `document_list.csv` ngày 2026-09-24) trong `data/processed/scope.jsonl` (lấy luật lao động làm căn cứ nhưng không do Bộ LĐTBXH ban hành, ví dụ TT 46/2016/TT-BYT, NĐ 43/2021): giữ thì thêm id vào `document_list.csv`
- [x] Code đối chiếu độc lập độ phủ → `src/lawrag/vbpl/coverage.py`, `make coverage`: lật toàn bộ danh mục `POST /doc/all` (tìm theo `keyword` không dùng được, xem `docs/notes/vbpl-survey.md` mục 10), lọc bằng `lawrag.domain`, ra `data/raw/coverage_gap.jsonl`
- [x] Chạy thật `make coverage`: 1.914 ứng viên, 544 văn bản không có quan hệ nối tới kho, 22 văn bản có cạnh (15 do lỗi Unicode NFD trong tên diagram, đã sửa ở `domain.py`)
- [x] Discover lấy danh mục làm điểm xuất phát thứ hai (deviation #18), chỉ văn bản `VBQPPL`
- [x] Chạy lại `make discover && make crawl`, kiểm `make coverage ARGS=--offline` ra 0, `make process && make knowledge` (2.380 văn bản gom, độ phủ 0; 8 văn bản gateway trả HTTP 500)
- [x] Chạy lại `make process && make knowledge` sau khi thêm luật `not_normative` và đọc bảng khi toàn văn nằm trong bảng (2.190 văn bản, 34.044 chunk, 464 văn bản mâu thuẫn hiệu lực)
- [x] Discover mở rộng theo vai trò (tài liệu review nhóm): chỉ seed, seed-old và văn bản có tiêu đề lao động mở rộng; văn bản hướng dẫn chỉ thêm
- [x] Chạy lại `make discover && make process && make knowledge` theo quy tắc mở rộng mới, cập nhật số liệu vào `docs/thu-thap-du-lieu-review.md` (gom 2.318, kho 2.156 văn bản, 32.694 chunk)
- [x] Sửa docx mục 3.1 (nguồn, thu thập, làm sạch, phân tích cấu trúc, chunking), 4.3 dòng thu thập, 4.4 rủi ro hiệu lực theo deviation #1, #2, #3, #5, #6, #15, #16, #17, #18; đã xuất PDF kiểm tra (12 trang)
- [ ] Xuất lại PDF đề cương nộp/gửi giảng viên từ bản docx mới
- [x] (tùy chọn) Bổ sung seed từ 12 shard sitemap trung ương theo từ khóa slug và từ `POST /doc/all` keyword để đo recall → thay bằng `make coverage` lật toàn bộ danh mục nguồn (deviation #18)
- [ ] Lấy thêm 6 trường metadata nguồn đang có mà mình chưa lưu: người ký, chức danh, ngành, lĩnh vực, phạm vi áp dụng, ngày đăng công báo (không tốn request, xem `docs/notes/related-work-data.md` mục 4)
- [ ] Đối chiếu tay 5 văn bản mẫu với congbao.chinhphu.vn để xác nhận toàn văn khớp, ghi kết quả vào báo cáo
- [x] `make delta`: so sánh với `manifest.jsonl` của snapshot trước, in ra văn bản mới, văn bản đổi nội dung (theo `content_hash`), văn bản biến mất khỏi nguồn. Không tự tải lại, chỉ báo cáo và in lệnh cần chạy → `src/lawrag/vbpl/delta.py`, hai chế độ: probe qua gateway và `--old` so hai manifest offline
- [x] Snapshot thô dùng chung trên Hugging Face (deviation #28): dataset public `qhuyisthebest/vietnam-labor-law-vbpl`, tag `snapshot-2026-10-01` (2.313 văn bản, 7.299 file, ~440 MB); `make data-pull` / `make data-push` trong `Makefile`, hướng dẫn ở `docs/huong-dan-chay.md` mục 2.0
- [x] Đẩy snapshot collection Qdrant lên cùng dataset (thư mục `qdrant/`) sau khi `make index` trên GPU; `make data-pull` restore vào Qdrant và kiểm số point khớp `chunks.jsonl` → `make index-push` / `make index-pull`, tag `index-2026-10-01` (241.676.800 byte); tải lại từ HF và nạp vào collection tạm ra 32.715 point `green` (2026-10-01)
- [x] Bẫy của delta: văn bản tự hết hiệu lực đúng ngày `effTo` đã ghi sẵn thì `lastmod` **không đổi** → delta luôn gọi lại `/doc/{id}/history` cho **mọi** văn bản, kể cả văn bản đã hết hiệu lực (BLLĐ 45/2019 từng được trả ngược về còn hiệu lực), và so bằng `history_hash` riêng
- [x] Thêm `content_hash` vào `manifest.jsonl` ở bước crawl để phân biệt đổi thật với đổi vặt → `src/lawrag/vbpl/fingerprint.py`, ba vân tay `content_hash` / `meta_hash` / `history_hash`, bỏ qua `viewCount`, `updatedDate`, `aiResults`

### Làm sạch và phân tích cấu trúc
- [x] `processing/cleaner.py`: chuẩn hóa Unicode NFC, khoảng trắng, loại đoạn trùng liền kề, bỏ bảng/style/script; giữ nguyên id và class `prov-*`
- [x] `processing/parser.py`: tách Phần/Chương/Mục/Điều/Khoản/Điểm theo class `prov-*` và id UUID; đường dự phòng regex cho HTML cũ, đánh dấu `from_fallback_parser`
- [x] Kiểm tra tự động số Điều liên tục và Điều không có số → `data/processed/parser_report.jsonl` và `parser_issues.txt` (lệnh `make process`)
- [x] Parser nhận biết Phụ lục, khối chữ ký (Nơi nhận) và văn bản "ban hành kèm theo" để không dính vào Điều cuối (deviation #15) → `parser.py` (`ParsedAppendix`), `chunker.py` (chunk `level="appendix"`, `chunk_id` không trùng)
- [x] Tách Điều của văn bản ban hành kèm theo (Quy chế, Quy định, Danh mục) thành chunk riêng → mỗi Điều một chunk phụ lục, số Điều nằm trong `appendix_label` (không lẫn với Điều của văn bản ban hành); "DANH MỤC … (Ban hành kèm theo …)" cũng nhận là văn bản kèm theo (2026-10-02)
- [x] Tách chunk Khoản của luật sửa đổi trích nguyên chương trong ngoặc kép theo "Điều N." bên trong → cắt an toàn ưu tiên ranh giới "Điều N." được trích, mảnh vẫn trích dẫn theo Điều/Khoản của luật sửa đổi (2026-10-02)
- [x] Làm sạch chuỗi chấm điền mẫu (`... ... ...`, `……`) ở `cleaner.py` và cắt dòng đơn dài quá ngưỡng (phụ lục TT 134/2021 một dòng 16.377 ký tự) → 0 chunk còn chuỗi chấm, chunk dài nhất 8.938 ký tự (2026-10-02)
- [x] Giữ bảng nội dung thay vì xóa mọi bảng (mức lương tối thiểu vùng, danh mục trang bị bảo hộ… nằm trong bảng): mỗi hàng thành dòng `| ô | ô |` đúng chỗ trong Điều/Khoản; bỏ bảng quốc hiệu và bảng ký tên; bảng dàn trang một cột thì gỡ khung → `make process` 2026-10-02: 33.844 chunk (cũ 32.715), 1.767 chunk có bảng, nội dung tăng 7,6%, không văn bản nào hụt nội dung, cảnh báo parser 174 → 143
- [x] Chạy lại `make process && make knowledge && make load-db` trên `main` sau khi merge, index lại trên GPU (chunk đã đổi) rồi `make index-push` (tag `index-2026-10-01-v2`, `INDEX_ID` trong Makefile)
- [x] Sửa lỗi parser P1–P7 trong `docs/notes/parser-issues.md` (bỏ sót thẻ `h*`, Khoản bị bỏ khi chưa có Điều, Điều bị nguồn gắn nhầm class, "Điêu", Điều trích dẫn ở 88/2015, phụ lục dính khoản, văn bản cũ chia mục La Mã), mỗi lỗi một test từ HTML thật
- [ ] Kiểm tra thủ công 5 văn bản mẫu (1 luật, 2 nghị định, 2 thông tư) sau khi chạy `make process` trên dữ liệu thật, ghi lỗi vào `docs/notes/parser-issues.md` (đã có soát tự động toàn kho: số "Điều N." trong HTML so với số Điều trong chunk; còn kiểm tay)
- [x] Test pytest cho parser với fixture HTML kiểu mới và kiểu cũ → `tests/processing/fixtures/`, `test_parser.py`
- [ ] Bổ sung fixture từ HTML thật sau khi crawl (1 luật, 2 nghị định, 2 thông tư) để thay fixture tự dựng
- [x] Sinh tiêu đề/tóm tắt cho 664 Điều parser báo "không có tiêu đề"; cache `data/processed/generated_article_metadata.jsonl` (664 dòng, Qwen3-14B-AWQ) không commit vào Git, đã đẩy lên HF dataset 2026-10-22 (`make metadata-pull` để lấy; kiểm lại: 664/664 khớp hash nguyên văn với `data/raw`). Chỉ dùng cho embedding/hiển thị, không dùng làm nội dung trích dẫn
- [x] Soát thủ công mẫu tiêu đề/tóm tắt do máy sinh → 20 Điều (15 trước 2010, 5 từ 2010, seed 20261022) ở `docs/notes/generated-metadata-review.md`, soát xong 2026-10-22 (PR #68): **15 đạt, 4 tóm tắt thiếu ý (#1, #14, #19, #20), 1 tiêu đề thêm ý không có trong nguồn (#6, `11591:21`)**. Không có mẫu nào bịa số liệu hay đối tượng. Quyết định: giữ nguyên 664 Điều (tiêu đề là phần đi vào embedding, 19/20 đúng; tóm tắt thiếu ý không sai nghĩa), chỉ sinh lại #6; thêm luật "không thêm hành động/cách xử lý không có trong Điều" vào `prompts/article_metadata.md`
- [ ] (GPU) Sinh lại metadata cho `11591:21` với prompt đã sửa ở buổi vLLM tới: xóa dòng `article_id` đó khỏi `data/processed/generated_article_metadata.jsonl`, `make generate-article-metadata` (chỉ sinh Điều thiếu cache), soát lại, rồi `make process`, `.venv/bin/python -m lawrag.processing.indexer --chunk-id 11591:21` (một chunk, không embedding lại kho), `.venv/bin/python -m lawrag.processing.loader --doc-ids 11591`, `make metadata-push`
- [x] Chạy lại `make index` và `make load-db` sau khi ghép metadata (2026-10-22): `make process` 32.731 chunk, metadata 664 Điều (701 chunk), 0 cache lệch; `make load-db` 664/19.648 Điều có `generated_*`; embedding lại trên Vast RTX 3090 (`--recreate`, dừng ở 7.328 chunk vì timeout tunnel trên 5G rồi `--resume`), 32.731 point, kiểm vector khớp cosine 1,00000; index HF tag `index-2026-10-01-v6` (`INDEX_ID` trong Makefile), khoảng 0,30 USD
- [x] Thêm trường `generated_title` và `generated_summary` vào `ChunkMetadata` và bảng `articles`; `embedding_text` dùng chúng khi Điều không có tiêu đề, `text` và `citation` thì không

### Chunking và metadata
- [x] `processing/chunker.py`: chunk = 1 Điều, tách xuống Khoản khi vượt ngưỡng ký tự, gắn chuỗi ngữ cảnh và `parent_id`; `text` nguyên văn tách khỏi `embedding_text`
- [x] Sinh metadata đầy đủ từ raw JSON: doc_id, số hiệu, loại, cơ quan, ngày ban hành, ngày hiệu lực, effStatus, vị trí, `domain` (đã có trong `build_metadata`) và hiệu lực cấp Điều suy từ `expiryProvisions` + cạnh sửa đổi → `make process` gọi `build_validity` rồi truyền vào `chunk_document`, chunk có `article_eff_effect`, `repealed_by_doc_id`, `validity_conflict`
- [ ] Thêm trường "văn bản liên quan" vào metadata chunk (hiện quan hệ chỉ nằm ở `relations.jsonl`, chunk chưa mang theo) — quyết định sau khi có indexer, vì payload Qdrant không nên phình
- [x] Kiểm tra mâu thuẫn hiệu lực (7 phép kiểm tra, gồm cả ca Luật BHXH 41/2024 và ca BLLĐ 2019) → `processing/validity.py`, `data/processed/validity_conflicts.txt`; văn bản bị thay thế nhưng `effTo` còn sau ngày snapshot không tính là mâu thuẫn (2026-10-01, ca TT 17/2025 và 20/2025/TT-BNV lúc snapshot 24/09)
- [x] Bảng quan hệ văn bản: chuẩn hóa chiều (văn bản tác động = source), khử trùng, gắn nhãn từ bảng mã, tra được hai chiều → `processing/relations.py`
- [x] Bảng định nghĩa thuật ngữ: trích điều "Giải thích từ ngữ" → `processing/definitions.py`
- [x] Bảng khai triển từ viết tắt lao động (33 mục) → `processing/abbreviations.py`; còn phải nối vào bước chuẩn hóa truy vấn ở GĐ 3
- [x] Test pytest cho chunker (kích thước, parent–child, context string) → `tests/processing/test_chunker.py`
- [x] Lệnh chạy bước xử lý offline: `make process` (raw → chunks.jsonl + báo cáo parser) → `src/lawrag/processing/pipeline.py`

### Đánh chỉ mục
- [x] `processing/indexer.py`: embedding BGE-M3 dense + sparse → Qdrant một collection, payload = Chunk làm phẳng theo `storage/qdrant.py` (code + 7 test trên Qdrant in-memory với embedder giả; chưa chạy với BGE-M3 thật)
- [x] Indexer: sắp chunk theo độ dài trước khi chia batch, thêm `--resume` bỏ qua chunk_id đã có trong Qdrant → `processing/indexer.py`
- [x] (GPU) Chạy `make index` trên GPU thuê theo buổi (deviation #13), embedding câu hỏi và reranker vẫn chạy CPU → 2026-10-01, Vast.ai RTX 3090, khoảng 13 phút, 32.715 point trong Qdrant máy cá nhân, kiểm đủ từng `chunk_id` (`docs/notes/retrieval-results.md`); Qdrant cần `ulimits.nofile` 65535 trong compose
- [x] Nạp metadata, quan hệ, định nghĩa, trạng thái vào PostgreSQL → `processing/loader.py`, `make load-db` (6 bảng kho tri thức + `snapshots`; chạy trên PostgreSQL thật 2026-10-01, snapshot 2026-10-01: 2.156 văn bản, 19.881 Điều/mục, 54.710 Khoản, 32.298 quan hệ, 9.498 sự kiện hiệu lực, 757 thuật ngữ; bỏ ràng buộc `uq_article_doc_number` vì văn bản chia phần A/B đánh lại mục I, II)
- [x] Script `make reindex` chạy lại toàn bộ pipeline từ `data/raw` (process → knowledge → index --recreate → load-db); `make index` chỉ chạy bước embedding
- [x] Soát trước khi đánh chỉ mục lại (2026-10-05): embedding bị FlagEmbedding cắt ở 512 token (18,5% chunk, 15,2% số token không được embedding) → truyền `EMBEDDING_MAX_LENGTH=8192`; khoản trích trong văn bản sửa đổi thành Điều giả (P8); số tiền, đề mục con thành Khoản ở đường regex (P9); chunker bỏ đoạn dẫn trước Khoản đầu (P10, 357 Điều, 163 nghìn ký tự) → `docs/notes/parser-issues.md`; kho 33.844 → 32.731 chunk, cảnh báo 143 → 101
- [x] (GPU) Đánh chỉ mục lại kho 32.731 chunk với `EMBEDDING_MAX_LENGTH=8192` (`make process`, `make knowledge`, `make load-db`, rồi indexer `--recreate` trên GPU), kiểm số point = số dòng `chunks.jsonl`, rồi `make index-push` → 2026-10-05, Vast.ai, 18 phút 51 giây; 32.731 point `green`; vector GPU so với embedding lại trên CPU (8192 token) cosine 1,0000 ở 2 chunk dài (so với bản cắt 512: 0,83 và 0,96); snapshot 253 MB lên HF tag `index-2026-10-01-v2`, sha256 khớp bản local
- [x] Indexer dừng khi upsert qua tunnel bị timeout (2026-10-22, 5G, dừng ở 7.328 chunk): thêm `QDRANT_TIMEOUT_S` (mặc định 60 s) cho mọi client Qdrant, indexer thử lại lỗi mạng 3 lần chờ 5/10/15 s; test `tests/processing/test_indexer.py`
- [ ] Thống kê kho: số văn bản, số Điều, số chunk, phân bố độ dài → `docs/notes/corpus-stats.md`

### Bộ kiểm thử (đợt 1)
- [x] Thiết kế schema câu hỏi: id, nhóm (1–5), câu hỏi, điều/khoản đúng (list), đáp án mẫu, giá trị số (nhóm 5), nhãn route kỳ vọng (từ chối / hỏi lại / truy xuất, đề cương 3.5), snapshot_date, người gán nhãn → dạng bảng cho người viết: cột ở `data/testset/questions_template.csv`, cách ghi ở `docs/huong-dan-viet-cau-hoi.md` (snapshot_date chung cả đợt: 2026-10-01); chuyển sang `questions.jsonl` khi có file câu hỏi
- [x] Bộ 50 câu viết lại từ văn bản gốc trên vbpl.vn/vanban.chinhphu.vn (Nguyễn Văn Quang, PR #33) thay bộ cũ trong `data/testset/questions_draft1.csv`, kèm bản đọc `questions_draft1_reference.md`; 42 câu đo truy xuất, nhãn khớp chính xác với kho (kiểm bằng `testset.check`, 2026-10-05); người duyệt Tô Quang Huy; q4-05 giữ nhãn "không có căn cứ" theo xác nhận của người viết và người duyệt (kho có TT 111/2013/TT-BTC nhưng nguồn ghi hết hiệu lực)
- [x] (Bộ cũ, đã thay bằng bộ viết lại ở PR #33; nhãn bộ cũ dựng theo hướng dẫn có dùng `make search`, không dùng số đo của nó) Viết và rà soát 50 câu đầu tiên, đủ 5 nhóm (15 / 10 / 10 / 8 / 7), nộp `data/testset/questions_draft1.csv`; chuyển sang `data/testset/questions.jsonl` để sau khi chốt bộ câu hỏi
- [x] Đợt 2: viết thêm 110 câu (tổng 160; nhóm 1/2/3/4/5 thêm 25/20/25/17/23, ưu tiên nhóm 3 và 5), nối vào `questions_draft1.csv`, duyệt chéo, `make testset`; hướng dẫn ở `docs/huong-dan-viet-cau-hoi.md` mục 8 → PR #53 (160 câu, 135 có nhãn truy xuất, dev 38)
- [ ] Sinh câu hỏi nháp cho nhóm 1 và 2 bằng nhắc theo khía cạnh (1–5 khía cạnh mỗi Điều, mỗi khía cạnh một câu), lọc bỏ câu có tham chiếu nội bộ; người duyệt lại toàn bộ. **Không** lọc câu theo việc retriever có tìm ra đoạn nguồn hay không (bản trước ghi "đoạn nguồn không nằm trong top 40"): lọc theo kết quả của chính hệ thống được đo là rò rỉ nhãn, Recall sẽ cao giả tạo; retriever chỉ được dùng để đánh dấu câu nghi mơ hồ cho người duyệt quyết
- [x] Sửa `docs/huong-dan-viet-cau-hoi.md`: căn cứ và đáp án lấy từ văn bản luật, kiểm có trong kho bằng tra chính xác (số hiệu, số Điều, `make testset`), không dùng `make search` vì dựng nhãn bằng chính hệ thống được đo là rò rỉ nhãn (2026-10-05); nhóm 4 "không có căn cứ" phải tra số hiệu văn bản điều chỉnh
- [x] (Bộ cũ, đã thay bằng bộ viết lại ở PR #33; nhãn bộ cũ dựng theo hướng dẫn có dùng `make search`, không dùng số đo của nó) Rà soát chéo 50 câu theo ủy quyền của Tô Quang Huy; so với bản nháp trước rà soát, 37/50 câu giữ nguyên (74%), 13 câu được chỉnh để làm rõ căn cứ/đáp án. Đây là mức trùng khớp giữa bản nháp và lượt rà soát AI, không phải phép đo độc lập giữa hai người.

## GĐ 3. Hệ thống truy xuất (tuần 5–7)

- [x] `retrieval/semantic.py`: tìm dense trên Qdrant (code + test với embedder giả trên Qdrant in-memory; chưa chạy với BGE-M3 thật)
- [x] `retrieval/keyword.py`: sparse của BGE-M3 trên cùng collection thay cho BM25 riêng; số hiệu trong câu hỏi thành lọc cứng, số Điều thành ưu tiên
- [x] `retrieval/hybrid.py`: gộp bằng RRF, khử trùng lặp
- [x] `retrieval/filters.py`: lọc metadata (hiệu lực mặc định còn hiệu lực theo cả hai cấp, loại văn bản, văn bản cụ thể, domain, cấp chunk); vị từ Python và Filter của Qdrant có test kiểm cho cùng kết quả
- [x] `retrieval/rerank.py`: bge-reranker-v2-m3 qua Protocol, giữ `RERANK_KEEP` chunk, trả `rerank_score` cho node grade_context (chưa chạy với model thật)
- [x] Chạy thử `Retriever.from_settings()` với BGE-M3 và reranker thật trên kho đã index; ghi thời gian embedding và rerank trên CPU vào `docs/notes/retrieval-results.md` → `make search` (2026-10-02): dense + sparse dưới 0,6 s, rerank 83–118 s mỗi câu trên CPU
- [x] Rerank trên CPU quá chậm (83–118 s/câu, 29 ứng viên, độ dài tối đa 8.192 token) → xếp cặp theo độ dài và chấm lô nhỏ, không cắt chữ, điểm giữ nguyên: 116 s xuống 42 s (đo câu làm thêm giờ ban đêm, 2026-10-02); TEI bản CPU hết RAM nên không dùng (deviation #30); phần còn lại là giới hạn tính toán của CPU, xử lý bằng chạy reranker trên GPU khi eval/demo
- [x] `make search` in độ dài thật của chunk và thêm cờ `--full` in toàn văn kèm `chunk_id`, vì đoạn 160 ký tự bị hiểu nhầm là chunk sai giới hạn (issue #30; kho thật: median 642, max 8.938 ký tự, không chunk nào vượt `OVERSIZE_CHARS` 9.000)
- [x] Thêm `RETRIEVAL_TOP_K`, `RRF_K`, `RERANK_KEEP` vào `.env.example` (10 / 60 / 8 theo lượt tune 2026-10-14)
- [ ] Ghim `qdrant-client` khớp server (đang cài 1.19.1, server `qdrant/qdrant:v1.12.4`, chạy là cảnh báo lệch phiên bản) hoặc nâng image Qdrant; nâng image thì kiểm snapshot trên HF còn restore được
- [x] `eval/retrieval_eval.py`: Recall@k, MRR, nDCG@k trên bộ kiểm thử → `make testset`, `make eval-retrieval`, `make eval-plots` (code + test; nhãn kiểm bằng tra chính xác, retriever chỉ dùng để đo); 2026-10-05 chạy trên 42 câu có nhãn của bộ 50 câu: hybrid R@5 0,74, R@8 0,82, MRR 0,66 (`docs/notes/retrieval-results.md`); 2026-10-14 chạy lại trên 135 câu có nhãn của bộ 160 câu, rerank bằng TEI trên GPU Vast.ai: hybrid R@5 0,79, R@8 0,87, MRR 0,76; rerank vẫn làm tệ nhóm 5 (R@5 0,88 → 0,63)
- [x] Chia bộ kiểm thử thành dev (~25%) và test (~75%); chỉ tune trên dev → `assign_split` tất định theo id (bộ 50 câu: 15 dev)
- [x] Sửa bộ lọc hiệu lực giữ điều khoản đã bị bãi bỏ: Điều/Khoản nêu tên trong `expiryProvisions` với mã `HHL1P*` mang `expired_partial` nên lọt bộ lọc mặc định (291 chunk, 110 thuộc văn bản hết hiệu lực toàn bộ) → `validity.provision_effect`, thêm `expired_clauses` cho Điều ngắn có Khoản chết (2026-10-07); áp vào kho bằng `make process && make knowledge && make load-db && make index-payload` (lệnh mới, ghi lại payload Qdrant không embedding lại), rồi chạy lại `make eval-retrieval`; đã đẩy index đã sửa lên HF tag `index-2026-10-01-v3` (`INDEX_ID` trong Makefile), nên `make data-pull` từ nay ra đúng payload
- [x] Sửa đọc số hiệu trong câu hỏi (`retrieval/keyword.py`): regex cắt cụt 253/2.037 số hiệu (QĐ-TTg, TTLT/…) rồi dùng bản cụt làm lọc cứng, nhánh sparse ra rỗng → regex nhận chữ thường, "/", "–", "&", "Ð" (còn 6 số hiệu nguồn viết lệch có dấu cách); tool truyền `doc_nums` thì giữ của tool; lọc ra rỗng thì tìm lại không lọc (2026-10-07). Còn lại: chuẩn hóa `doc_num` lưu trong payload (nguồn có "73/2008/TT- BTC", "Ð") để lọc khớp được cả số hiệu viết lệch
- [x] Sửa eval: mỗi chunk chỉ tính cho một nhãn nên câu hai nhãn cùng nằm trong một Điều ngắn (vd Điều 98 Khoản 1 và Khoản 2) không bao giờ vượt Recall 0,5 → nhãn dùng chung chunk khi không còn chunk khác khớp, nDCG chặn trên ở 1; bộ 50 câu hiện tại không có câu nào như vậy nên số đo cũ không đổi (2026-10-07)
- [ ] Tune top_k, trọng số RRF, ngưỡng rerank trên dev; ghi kết quả vào `docs/notes/retrieval-results.md` (bộ kiểm thử đã đủ 160 câu, dev 38 câu có nhãn, làm được; lượt đo 2026-10-14 cho thấy rerank vẫn làm tệ nhóm 5, R@5 0,88 → 0,63, nhưng giúp nhóm 2 và 3)
  - 2026-10-14: `make eval-tune` (`eval/retrieval_tune.py`, cache điểm rerank) chạy 32 cấu hình trên 135 câu: theo R@5 dev chọn `top20-rrf60-norerank` (dev 0,811, test 0,754), nhưng `top10-rrf60-rerank` tốt nhất trên test (R@5 0,826, MRR 0,734) và thắng MRR/R@8 dev; dev 38 câu không đủ phân định. Người dùng chốt `top10-rrf60-rerank`: `retrieval_top_k` mặc định 20 → 10, giữ rerank; chọn sau khi đã thấy số test nên ghi deviation #35; `rrf_k` không có tác dụng, giữ 60. Ngưỡng rerank cho `grade_context` chưa làm (cần agent)
- [ ] So sparse có và không có `Modifier.IDF` trên dev: collection đang bật IDF (`storage/qdrant.py`), nhân thêm IDF lên trọng số từ vựng BGE-M3 vốn đã học sẵn; đổi được sau khi index bằng `update_collection`, không phải embedding lại (đã thử trên Qdrant 1.12.4, 2026-10-05)
- [ ] Đo bước mở rộng viết tắt (`retrieval/abbreviations.py`, `Retriever` gọi ở mọi đường truy xuất, deviation #37): bộ 160 câu không có câu nào chứa viết tắt nên `eval-retrieval` trước và sau bước này ra cùng số. Viết 10–15 biến thể viết tắt của câu dev đã có (vd "NLĐ bị sa thải có được TCTV không"), nhãn chép từ câu gốc, đánh dấu là biến thể; chạy `eval-retrieval` trên nhóm này với và không với mở rộng, khóa chọn MRR đặt trước (#35)
- [ ] So sánh 3 cấu hình: semantic (dense), sparse BGE-M3 (thay cho BM25, deviation #11), hybrid+rerank (2026-10-05 đã đo semantic, hybrid không rerank, hybrid+rerank; còn thiếu sparse riêng)
- [ ] Interface `Cache` (get/set/ttl) với backend `InMemoryCache` (test, dev không Docker) và `RedisCache` (compose), chọn qua config; cache kết quả truy xuất và embedding truy vấn giữa các câu hỏi, khóa gồm truy vấn chuẩn hóa, bộ lọc, `as_of`, ngày snapshot; không cache câu trả lời; Redis lỗi thì bỏ qua cache; cờ `cache_enabled` (deviations #22)
- [ ] Tách embedding và reranker thành service riêng chạy CPU: `HttpEmbedder` / `HttpReranker` sau Protocol sẵn có, chọn qua config (in-process cho test và dev không Docker); reranker trên TEI; kiểm TEI có trả sparse BGE-M3 không, không thì bọc FlagEmbedding thành service riêng; **bắt buộc** test vector khớp với bản đánh chỉ mục (cosine ≈ 1 trên mẫu, sparse trùng trọng số) trước khi bật (deviations #25)
  - 2026-10-02: đã có `TEIReranker` + `RERANKER_BACKEND` + `make rerank-check`; thử TEI `cpu-1.9` với bge-reranker-v2-m3 thì bị OOM kill ở bước warm-up (8,6 GB, rồi hết cả giới hạn 7 GB khi hạ `--max-batch-tokens` 8192) vì repo không có ONNX, TEI chạy Candle ở độ dài 8.192 token; chưa đưa service vào compose (deviation #30). Phần embedder qua HTTP chưa làm
- [ ] (tùy chọn, GPU) Fine-tune BGE-M3, chỉ làm nếu Recall@5 < 0,85. Quy trình đầy đủ, ngưỡng quyết định giữ hay bỏ, và ba điều phải ghi vào báo cáo: `docs/fine-tune-embedding.md`

## GĐ 4. Agentic RAG (tuần 7–10)

Thứ tự ưu tiên giảm dần. Mỗi bước phải chạy được và có test trước khi sang bước sau.

### Nền tảng
- [x] `agent/llm.py`: client OpenAI-compatible trỏ vào vLLM, hàm gọi structured output theo pydantic schema, retry → `invoke_structured` (json_schema, JSON hỏng thì gửi lại câu hỏng kèm lỗi, hết lượt ném `StructuredOutputError`)
- [x] `agent/state.py`: State gồm question, standalone_question, chat_history, route_label, sub_questions, retrieved_chunks, iteration, retrieval_eval, draft_answer, citations, critique, final_answer, tool_call_count, outcome (answered/clarify/refused/no_basis), escalation_reason → `State` (TypedDict, không reducer cộng dồn), `ChatTurn`, `Citation` (chunk_id + quote để verify_citations đối chiếu), `Critique`, `new_state()`; nhãn route `retrieve`/`refuse`/`clarify` như bộ kiểm thử; test ghép cập nhật và round-trip checkpoint (2026-10-07)
- [x] 6 tool truy xuất trong `tools/`: search_legal, keyword_search, get_document (resolve cả số hiệu người dùng nhập), get_document_status, get_related_documents, lookup_definition; mỗi tool có pydantic schema đầu vào/đầu ra và test. Bốn tool mới lấy ý tưởng từ `dev`, điều chỉnh theo Retriever/PostgreSQL và schema dữ liệu thật ở `main`; test offline dùng Qdrant in-memory + SQLite fixture tổng hợp. Smoke test thật 2026-10-19: search tình huống làm thêm giờ trả 3 đoạn; keyword tìm Điều 98; quan hệ hướng dẫn trả 9 văn bản (4 chưa nạp); lookup_definition tìm “Người lao động” tại Điều 3 Khoản 1. Qdrant client 1.19.1 cảnh báo lệch server 1.12.4.
  - [x] `get_document` (+ `tools/base.py`, `tools/refs.py`; cột `documents.superseded_by_doc_id`, migration `6df39dd629fe`, loader điền cùng quy tắc với `make process`) (2026-10-07); chạy thử trên PostgreSQL thật: 100 số hiệu (sau chuẩn hóa) khớp nhiều văn bản, 90 là số hiệu cũ không năm dùng lại cho văn bản khác (34/TT-LB...), **10 là cùng một văn bản nguồn đăng hai id** (73/2008/TT-BTC, 26/2016/NĐ-CP, 32/2014/TT-BLĐTBXH...); tool trả danh sách ứng viên. Bản trùng còn làm trùng chunk khi truy xuất: cần quyết định có gộp/loại bản trùng ở bước scope không (hỏi trước khi làm)
  - [x] Tham khảo branch `dev` (2026-10-07): State thêm `retrieved`/`context` tách riêng, `tool_trace`, `tool_cache`, `truncated`, `missing_kind`, `warnings`, `related_docs`, `rejected_citations`, `regenerations`, `clarify_question`; tool dùng chung `Passage` (từ chunk lẫn từ PostgreSQL, cùng chuỗi trích dẫn), `get_document` nhận tên văn bản và tham số Điều/Khoản riêng, mục lục kèm hiệu lực, `ToolUnavailableError`
  - [x] `get_document_status` (+ `tools/resolve.py` dùng chung): ba lớp hiệu lực (nguồn / pipeline suy / nhãn `status`), hiệu lực Điều/Khoản, sự kiện history, văn bản sửa đổi/thay thế/bãi bỏ/đình chỉ/đính chính; chạy thử trên PostgreSQL thật: NĐ 27/2014 ra `superseded` bởi 145/2020; còn hạn chế đã biết: NĐ 90/2019 ra `in_force` vì nguồn thiếu cạnh thay thế, cờ mâu thuẫn bật cả với BLLĐ 2019 (2026-10-07)
- [x] Prompt mô tả cách chọn sáu tool truy xuất, điều kiện gọi tiếp và giới hạn căn cứ; có ví dụ few-shot từ tình huống lao động → `src/lawrag/agent/prompts/tool_selection.md`. Chưa nối vào graph vì baseline/ReAct graph chưa được cài.

### Bản cơ sở (baseline RAG, cũng là cấu hình so sánh số 3)
- [x] Graph: truy xuất 1 lần → rerank → generate (structured output: answer + citations) → trả về → `agent/graph.py` (`build_baseline_graph`, thêm bước `finalize` cho 4 outcome, cờ `verify`), `agent/nodes/{retrieve,rerank,generate,finalize}.py`, `agent/prompts/generate.md`, `agent/run_baseline.py` (`make baseline-dev`); test offline trong `tests/agent` (2026-10-22)
- [x] Chạy được end-to-end trên 10 câu dev (2026-10-22, vLLM Qwen3-14B-AWQ trên Vast RTX 3090 qua tunnel, rerank CPU): 10/10 `answered`, 9/10 trúng văn bản+Điều của nhãn, ~30 s/câu; lượt `--verify` loại 1 trích dẫn chép sai ở q3-06 và sinh lại thành công. Chạy luôn cả 43 câu dev: 42 `answered`, 34/43 trúng nhãn, 0 lỗi, 22 phút → `docs/results/baseline/dev-20261022-{135931,140715,141447}.jsonl`. Chưa có khóa Langfuse trong `.env` nên chạy không trace (việc GĐ 5)
  - Nhóm 3 (hiệu lực theo thời điểm) chỉ trúng 3/6: bộ lọc hiệu lực mặc định ẩn văn bản bị thay thế nên câu hỏi về quá khứ (q3-06 ngày 01/07/2024 lương tối thiểu) được trả lời bằng văn bản mới (293/2025), con số sai. Cần `as_of` ở `filter_validity`/`intake` (cấu hình 4)
  - Nhóm 4 (không có căn cứ trong kho) 4/5 câu vẫn `answered`: bản cơ sở không có `route`/`grade_context` nên trả lời bằng văn bản gần nghĩa. Dùng làm bằng chứng so sánh với cấu hình 4
  - q5-01 trích NĐ 145/2020 Điều 57 thay vì BLLĐ Điều 98 của nhãn: soát tay xem có phải căn cứ hợp lệ thay thế không, nếu có thì bổ sung nhãn

### Các node bảo đảm độ tin cậy
- [x] `verify_citations`: đối chiếu doc_id và số Điều/Khoản với ngữ cảnh, loại trích dẫn sai, yêu cầu sinh lại tối đa 1 lần; test → `agent/nodes/verify_citations.py` + `route_after_verify` (2026-10-14): kiểm passage_id trong `context`, doc_id, Điều, Khoản (cả Khoản nằm trong đoạn cấp Điều), quote khớp nguyên văn (NFC, chữ thường, `...` là chỗ lược; quote dài cho lệch chữ nhưng không cho lệch chữ số); trích dẫn đúng lấy trường hiển thị từ ngữ cảnh, trích dẫn sai mang `reject_reason`; `generate` tăng `regenerations` khi sinh lại. Đo trên 2.000 đoạn trích ngẫu nhiên từ kho: trích đúng khớp 2000/2000, đổi một chữ số bị loại 699/700; 11 test
- [x] Loại văn bản đã bị thay thế khỏi tìm kiếm mặc định: cạnh mã 12 chiều vào + văn bản thay thế trong kho đang còn hiệu lực → `superseded_by_doc_id` trên mọi chunk (`validity.superseded_by`, `make process`), bộ lọc mặc định loại; mã 1, văn bản thay thế ngoài kho hoặc đã hết hiệu lực, `effTo` tương lai thì chỉ gắn cờ. Snapshot 2026-10-01: 65 văn bản bị loại (2026-10-07). Áp vào kho: `make process && make index-payload`, rồi chạy lại `make eval-retrieval`; index đã sửa đẩy lên HF tag `index-2026-10-01-v4` (`INDEX_ID` trong Makefile), v3 đã xóa
- [x] Sửa hiệu lực cấp Điều bị nâng quá tay: chuỗi `expiryProvisions` nêu tới Điểm ("Điểm c, Khoản 1, Điều 5", 113253) làm chết cả Khoản; mã `HHL1P1/2/4` chưa kiểm chứng cũng bị nâng → `validity.provision_effect` chỉ nâng với `HHL1P`/`HHL1P3`/`TNHL1P` và khi không nêu Điểm, `expired_clauses` bỏ Khoản mang hiệu lực "một phần" (deviation #33). Snapshot 2026-10-01: 46 chunk trở lại tìm kiếm mặc định, 51 mục `expired_clauses` bị bỏ (2026-10-07). Áp vào kho: `make process && make knowledge && make load-db && make index-payload`, rồi chạy lại `make eval-retrieval` (đã chạy 2026-10-07 15:16: 126 danh sách top 8 không đổi; index đẩy lên HF tag `index-2026-10-01-v5`, `INDEX_ID` trong Makefile)
- [x] `keyword_search` và ứng viên hybrid trả `hidden_doc_nums` trực tiếp (thăm dò lại với `validity="all"`), không lưu trạng thái dùng chung trên `Retriever`; kết quả chính vẫn giữ bộ lọc hiệu lực.
- [x] Sửa regression của mục trên: Điều mang `expired_partial` trong văn bản hết hiệu lực toàn bộ lọt bộ lọc mặc định (32 chunk, ví dụ `113253:5:1` của 92/2009/NĐ-CP) → `filters.is_live`/`to_qdrant`: văn bản phải còn sống, hiệu lực cấp Điều chỉ làm chết thêm; sửa phía truy vấn, không cần ghi lại payload. Snapshot 2026-10-01: 18.534/32.731 chunk sống, Qdrant khớp Python (2026-10-07)
- [x] Dọn các lỗi còn lại sau review 2026-10-07: `superseded_by` bỏ cặp cạnh mã 12 trỏ vào nhau và văn bản thay thế ban hành trước (snapshot 2026-10-01: vẫn 65 văn bản, `chunks.jsonl` không đổi); `load-db --doc-ids` suy văn bản bị thay thế trên cả kho; `get_document_status` chỉ tới văn bản cuối chuỗi thay thế (A → B → C); `make index-ensure` (gọi cuối `index-pull`, và sau `--payload-only`) tạo payload index còn thiếu, collection đang chạy đã thêm `superseded_by_doc_id` (2026-10-07)
- [x] Tra tên văn bản theo viết tắt ("Điều 25 BLLĐ", "Luật ATVSLĐ", gõ không dấu "dieu 25 blld"): bảng `ABBREVIATIONS` trong `tools/refs.py` bung ra phần đầu tên trong kho rồi đi đường tra theo tên; kiểm trên PostgreSQL thật (2026-10-07)
- [x] `filter_validity`: không tin `effStatus` của nguồn: eval 2026-10-05 thấy NĐ 122/2015, 141/2017, 157/2018, 90/2019 (lương tối thiểu vùng, đã bị thay) vẫn ghi `in_force`; cạnh thay thế 1/10/12 chỉ có ở 141/2017 và 157/2018, 122/2015 và 90/2019 không có cạnh nào, nên cần thêm tín hiệu ngoài cạnh (chưa chọn, hỏi trước khi làm; `docs/notes/retrieval-results.md`); gắn nhãn hiệu lực hai cấp; tự lấy văn bản thay thế nếu điều khoản đã bị thay; quy tắc xung đột (văn bản cao hơn thắng, cùng cấp thì ban hành sau thắng, nêu cả hai); test → làm trong phạm vi graph agentic v0 (22/10): `agent/as_of.py` (`extract_as_of`, `extract_as_of_detail` kèm độ chính xác ngày/tháng/năm; bỏ ngày ban hành, ngày sinh, ngày vào làm, khoảng "từ ... đến nay"), `agent/nodes/validity.py` (`filter_validity` có/không `as_of`: không `as_of` thì bỏ Điều đã chết và văn bản bị thay thế, tìm văn bản thay thế theo id hoặc số hiệu, tối đa 3, chèn ngay sau đoạn bị thay; có `as_of` thì bỏ văn bản cũ khi văn bản thay nó trong ứng viên đã có hiệu lực; ghi chú cấp đoạn `validity_notes` chỉ vào prompt khi đoạn còn trong ngữ cảnh; cờ `validity_conflict`; node tạm `detect_as_of` kèm cảnh báo khi câu hỏi chỉ nêu năm/tháng), `retrieval/filters.py` (`valid_on`), `Passage.issue_date`, `agent/graph.py` (`build_agent_graph`), `make agent-dev`; test `tests/agent/test_as_of.py`, `test_filter_validity.py`, `test_agent_graph.py`
  - [ ] Với bộ lọc mặc định `in_force`, đường lấy văn bản thay thế chỉ chạy cho đoạn tới được node (văn bản bị thay thế đã bị lọc ẩn từ lúc truy xuất); kích hoạt từ văn bản bộ lọc ẩn (`hidden_doc_nums`) thuộc bước 3 (`agent_retrieve` / `get_document_status`)
- [x] `filter_validity`: không tin `effStatus` của nguồn, phần chưa xử lý: mã 1 (bãi bỏ có thể một phần) và văn bản cũ không có cạnh nào (122/2015, 90/2019); cần thêm tín hiệu ngoài cạnh (chưa chọn, hỏi trước khi làm; `docs/notes/retrieval-results.md`) → chốt 23/10: (A) đọc câu "thay thế / bãi bỏ / hết hiệu lực" của văn bản mới (`processing/text_relations.py`), cả văn bản thì loại như mã 12 và đi hết chuỗi thay thế, vài Điều thì thành hiệu lực cấp Điều/Khoản; (B) văn bản cùng tên ban hành sau và (C) hướng dẫn văn bản đã hết hiệu lực chỉ gắn `validity_hint` (ghi chú "cần kiểm"), không loại; deviation #50. Chạy thử trên `data/raw` (ra /tmp): 546 quan hệ, văn bản bị loại 63 → 126 (cả chuỗi lương tối thiểu 122/2015 … 74/2024 trỏ về 293/2025, TT 19/2014 ← TT 15/2024), 223 văn bản có cảnh báo (B 75, C 173), chunk trong tìm kiếm mặc định 18.759 → 17.922
  - [ ] Áp vào kho (người dùng chạy): `make migrate && make process && make knowledge && make load-db && make index-payload`; soát tay một mẫu `data/processed/text_relations.jsonl` (cột `evidence`) và `validity_hints.jsonl`; chạy lại `make eval-retrieval` so với lượt trước; đẩy index mới lên HF (tag mới, `INDEX_ID` trong Makefile) vì payload đổi
  - [ ] TT 19-LĐTBXH/TT năm 1990 và văn bản tương tự chỉ có cạnh "căn cứ" (mã 3) tới văn bản đã chết: chưa có tín hiệu (mã 3 thử rồi bỏ vì nhiễu)
  - Khi tự suy hiệu lực từ cạnh quan hệ: văn bản quy định chi tiết **không** chết theo văn bản được hướng dẫn bị thay thế/sửa đổi, mà tiếp tục có hiệu lực nếu không trái văn bản mới, trừ khi bị công bố hết hiệu lực (Điều 57 khoản 2 Luật 64/2025/QH15); đừng lan `superseded` theo cạnh mã 9
  - 2026-10-07 (eval chạy lại): văn bản đã có cạnh thay thế/bãi bỏ mà nguồn vẫn ghi còn hiệu lực chiếm ~18% chỗ trong top 8 của `hybrid` (TT 19/2014, NĐ 27/2014...; 105 văn bản đã nằm trong `validity_conflicts.txt`); văn bản thập niên 1990 hướng dẫn BLLĐ 1994 không có cạnh nào (14% chỗ là văn bản trước 2013). Đã chốt và làm phần mã 12 (mục `[x]` ngay trên, deviation #32); còn lại cho node này: mã 1 (bãi bỏ có thể một phần) và văn bản cũ không có cạnh nào (`docs/notes/retrieval-results.md`)
- [ ] Chạy thật graph agentic có `intake` (GĐ 4 bước 2): `make agent-dev ARGS="--limit 0"` trên 45 câu dev (43 retrieve + 2 refuse); đọc `route đúng: x/45`, hai câu refuse ra `refused`, `nhóm 2 có ≥ 2 câu con: a/b`, nhóm 3 giữ `as_of` đúng 6/6; so với `docs/results/baseline/dev-20261022-141447.jsonl` (nhóm 3 trúng nhiều hơn 3/6, không tụt nhóm khác)
- [ ] Đọc dòng `đoạn từ câu con trong ngữ cảnh: a/b` của lượt chạy trên: nếu đoạn từ câu con hiếm khi vào ngữ cảnh thì cân nhắc rerank theo max(câu độc lập, câu con) hoặc giữ chỗ cho câu con — hỏi trước khi đổi
  - Prompt `generate` đổi ngày 22/10 (nhãn đoạn có loại văn bản + ngày ban hành, quy tắc 7–8, khối `THỜI ĐIỂM ÁP DỤNG`, quy tắc 4 cho dùng văn bản hết hiệu lực khi có `THỜI ĐIỂM ÁP DỤNG` trong quá khứ), dùng chung cho cả hai graph; số baseline 22/10 (`dev-20261022-141447.jsonl`) chạy trước thay đổi này, nên cấu hình 3 phải đo lại ở GĐ 6
- [ ] `grade_context` 3 mức (đủ / mơ hồ / không dùng được); bỏ qua khi điểm rerank vượt ngưỡng
- [ ] `expand_or_rewrite`: thiếu do tham chiếu chéo → get_related_documents; thiếu do diễn đạt → viết lại truy vấn; không dùng được → bỏ ngữ cảnh, đổi tool / nới lọc / mở rộng phạm vi

### Multi-hop và ReAct
- [ ] `agent_retrieve`: vòng ReAct Thought – Action – Observation, tối đa 4 lượt tool
- [ ] Ngân sách gọi tool 3 mức (4 / 3 vòng / 12 tổng); cache tool call trùng; xử lý khi chạm giới hạn (chuyển ngữ cảnh sang filter_validity, đánh dấu vòng bị cắt)
- [ ] Multi-hop qua get_related_documents: test trên câu hỏi Luật → Nghị định → Thông tư

### Tool check_source và hàng đợi leo thang
- [x] `vbpl/lookup.py`: `find_by_number(ref)` gọi `POST /doc/all` tuần tự qua `GatewayClient`, lọc số hiệu khớp chính xác sau chuẩn hóa (keyword bị tách từ, survey mục 10), trả id + link; có lọc tên không dấu; test offline bằng fake
- [x] `tools/check_source.py`: chỉ gọi `vbpl/lookup.py`, không tự gửi request; hỗ trợ trạng thái đã có trong kho, có trên vbpl.vn nhưng chưa nạp, không tìm thấy và nguồn lỗi; trả link, không tải/nạp văn bản; test offline với kho SQLite và fake của `vbpl/`
- [ ] Nhánh kết thúc ghi `outcome` và `escalation_reason` vào state; lưu câu hỏi không trả lời được vào bảng escalations kèm ngữ cảnh và chuỗi tool
- [ ] Câu trả lời ở nhánh "thiếu văn bản" nêu rõ kho còn thiếu và kèm link vbpl.vn

### Tool calculate
- [x] `tools/calculate.py`: bộ đánh giá biểu thức số học an toàn (AST whitelist: + − × ÷, %, lũy thừa, min/max/round), nhận `expression` và `variables`, trả kết quả kèm các bước; **không dùng eval** → `calculate(ctx, CalculateInput)` (2026-10-14): tính bằng `Decimal`, `%` là phần trăm (không có chia lấy dư), thêm `floor` cho Điều 114, bắt buộc `passage_id` của đoạn chứa công thức; 27 test trong `tests/tools/test_calculate.py`
- [x] Kết quả trả về kèm doc_id điều luật chứa công thức để verify_citations kiểm tra
- [ ] Công thức bị thiếu ngay trong nguồn: gateway trả "…tính như sau:" rồi tới luôn "Trong đó:", không có ảnh hay bảng (43 chunk ở 28 văn bản, gồm NĐ 145/2020/NĐ-CP Điều 56, 57; kiểm 2026-10-05). Quyết định cách xử lý trước khi làm calculate: ghi tay công thức vào một bảng bổ sung có trích nguồn (văn bản gốc PDF trên vbpl.vn/congbao), hay để LLM dựng công thức từ phần "Trong đó" và khoản luật gốc (BLLĐ Điều 98)
- [ ] Prompt hướng dẫn LLM trích công thức và tham số từ điều luật rồi gọi calculate
- [x] Test với 3 tình huống: làm thêm giờ (Điều 98), trợ cấp thôi việc (Điều 46), phép năm theo thâm niên (Điều 114)

### Node đầu vào
- [x] contextualize + route + plan gộp thành 1 lượt gọi LLM, trả structured output (standalone_question, route_label, sub_questions ≤ 3) → `agent/nodes/intake.py` (`IntakeResult`, `as_of` regex trước, LLM điền khi regex không thấy; lỗi structured output thì truy xuất câu gốc kèm cảnh báo), `agent/prompts/intake.md`, `retrieve_queries` trong `agent/nodes/retrieve.py` (hybrid câu độc lập + từng câu con, gộp); thay `detect_as_of`; test `tests/agent/test_intake.py`, `test_retrieve_queries.py`
- [x] Nhánh từ chối lịch sự (ngoài phạm vi) và nhánh hỏi lại (mơ hồ) → `finalize` có outcome `refused` (mẫu cố định `agent/prompts/refuse.md`, không gọi LLM) và `clarify` (kết thúc lượt, `interrupt()` để dành cho grade_context); `route_after_intake` trong `agent/graph.py`; test `tests/agent/test_finalize.py`, `test_agent_graph.py`
- [ ] Nhánh fallback: hết vòng lặp → trả lời kèm cảnh báo "chưa đủ căn cứ" và liệt kê văn bản liên quan
- [ ] HITL hỏi lại: hết vòng lặp mà grade_context vẫn "mơ hồ" → `interrupt()` hỏi người dùng thêm chi tiết → resume và truy xuất tiếp; cần checkpointer
- [ ] Cờ `hitl_enabled` trong config; khi tắt thì nhánh hỏi lại chuyển thành kết thúc với outcome = clarify

### Self-critique (tùy chọn nếu thiếu thời gian)
- [ ] `self_critique`: chấm bám ngữ cảnh và đầy đủ; thiếu ngữ cảnh → truy xuất lại nếu còn vòng; chưa bám ngữ cảnh → chỉ sinh lại

### Hoàn thiện
- [ ] Checkpointer PostgresSaver dùng lại PostgreSQL sẵn có (deviations #20); đã thêm dependency `langgraph-checkpoint-postgres` và `postgres_checkpointer` trong `agent/graph.py` (dùng ở `run_baseline`), còn nối vào API (bản sqlite đã bỏ khỏi `pyproject.toml`)
- [ ] Đo phân vị 95 số lượt tool qua Langfuse trên dev, hiệu chỉnh ngân sách
- [ ] (GPU, 2–3 h) Chạy thử toàn bộ graph trên vLLM self-host Qwen3-14B-AWQ để phát hiện lỗi tool-call parser hermes khi chạy cả graph; sửa prompt nếu cần
- [ ] Bộ kiểm thử đủ 150–200 câu, gán nhãn chéo toàn bộ, tính Cohen's kappa, ghi vào `docs/notes/testset.md`

## GĐ 5. Ứng dụng và triển khai (tuần 10–12)

- [ ] `api/`: FastAPI với `/invoke` và `/stream` (SSE từng bước: đang truy xuất gì, đánh giá ra sao)
- [ ] `ui/`: Streamlit chatbot gọi backend, hiển thị streaming các bước
- [ ] Hiển thị trích dẫn: UI/API render từ `state.citations` (số hiệu, Điều/Khoản, `source_url`, `verified`) và `state.warnings`; `final_answer` giữ sạch, không ghép "Căn cứ:" hay disclaimer vào text để judge và bước chấm con số đọc thẳng (chốt 2026-10-22 khi so với nhánh `dev`). Đoạn nguyên văn, link tới vbpl.vn, trạng thái hiệu lực; cảnh báo không thay thế tư vấn pháp lý
- [ ] UI hỗ trợ tạm dừng khi Agent hỏi lại (interrupt) và gửi câu trả lời của người dùng để resume graph
- [ ] Trang quản trị Streamlit: xem hàng đợi leo thang (lọc theo lý do, xuất CSV)
- [ ] Khối trạng thái kho ở đầu trang quản trị (không phải dashboard): ngày snapshot, số văn bản, số Điều, số chunk, số văn bản có `validity_conflict`, số văn bản đổi từ lần `make delta` gần nhất
- [ ] Langfuse tracing đầy đủ: routing, truy xuất, rerank, đánh giá, sinh; độ trễ, token. Dùng Langfuse Cloud với SDK bản hiện hành (deviations #12); không lấy tracer ghim SDK `<3` cho server v2 bên `dev`
- [ ] Dockerfile cho api và ui; `docker-compose.yml` đầy đủ (app, Redis, service embedding/rerank; profile `monitoring`, `airflow`) chạy trên máy cá nhân
- [ ] Endpoint GPU cấu hình qua `.env`; app vẫn khởi động được khi GPU tắt (báo lỗi rõ ràng)
- [ ] API stateless (không giữ state trong tiến trình, chạy được nhiều bản sao); rate limit số câu hỏi đếm trên Redis theo `session_id` hoặc IP (chưa có đăng nhập), trả 429 kèm thời gian chờ (deviations #22)
- [ ] (GPU) RunPod: tạo network volume 50 GB, tải sẵn trọng số Qwen3-14B-AWQ, trỏ cache vLLM/torch vào volume
- [ ] (GPU) Pod template: image vLLM pin version, lệnh `vllm serve ... --enable-auto-tool-choice --tool-call-parser hermes --max-model-len 16384 --enable-prefix-caching`, env trỏ volume; ghi cache hit rate từ `/metrics` (deviations #21)
- [ ] (GPU) Thêm reranker vào pod: TEI bản CUDA chạy `BAAI/bge-reranker-v2-m3` cạnh vLLM trên cùng card (deviation #30), mở cổng cho API; API đặt `RERANKER_BACKEND=tei` và `RERANKER_URL` trỏ pod; chạy `make rerank-check` trên pod (điểm chênh ≤ 0,01, thứ tự trùng) trước khi dùng cho eval/demo; ghi thời gian rerank mỗi câu vào `docs/notes/retrieval-results.md`
  - 2026-10-14: TEI `86-1.8` (bản CUDA) chạy riêng trên Vast.ai RTX 3060, `make rerank-check` KHỚP (chênh ≤ 0,0038), 0,7–1,0 s/câu; TEI 1.5 không tải được mô hình từ HF (lỗi `relative URL without a base`), dùng ≥ 1.8. Còn lại phần chạy cạnh vLLM trên cùng pod
- [ ] Script `scripts/gpu-up.sh` / `gpu-down.sh` gọi RunPod API: tạo pod từ template + volume, thử lần lượt 4090 → 3090 → A5000 → L4, in endpoint; terminate khi xong
- [ ] Đo thời gian từ lúc bật đến lúc endpoint trả lời, ghi vào `docs/notes/vllm-on-gpu.md` (hướng dẫn host vLLM đã có đủ các bước; còn điền thời gian bật vLLM và số liệu `baseline-dev`)
- [x] GitHub Actions CI: ruff + pytest khi push (file đã có, xác nhận chạy xanh ở lần push đầu)
- [x] CI: marker `models` / `integration` / `llm` cho test cần mô hình, dịch vụ thật hoặc LLM (CI và `make test` bỏ qua, `make test-all` chạy hết), `--strict-markers`, `timeout-minutes`, hủy run cũ, báo coverage; Python tối thiểu nâng lên 3.12 cho khớp máy dev và CI
- [ ] Bật branch protection cho `main` trên GitHub: bắt buộc check `lint-and-test` xanh trước khi merge
- [ ] GitHub Actions CD: build/push image lên GHCR khi merge main (không có VPS, deviations #27)
- [ ] Demo trên máy cá nhân, mở ra ngoài bằng Cloudflare Quick Tunnel; trang quản trị có mật khẩu; chạy thử end-to-end từ trình duyệt máy khác (deviations #27)
- [ ] Prometheus + Grafana trong profile `monitoring` (metrics vLLM, FastAPI), chỉ bật trong buổi đo (deviations #24)
- [ ] Airflow DAG điều phối pipeline dữ liệu, mỗi task gọi một lệnh `make` sẵn có; dùng lại PostgreSQL làm metadata DB; chỉ bật khi chạy pipeline (deviations #26)

## GĐ 6. Đánh giá và báo cáo (tuần 12–15)

### Đánh giá
- [ ] (GPU 48GB) Thuê L40S/A6000, chạy vLLM Qwen3-32B-AWQ làm judge; template và volume riêng cho judge
- [ ] `eval/answer_eval.py`: RAGAS (Faithfulness, Answer Relevancy, Context Precision/Recall) với judge là Qwen3-32B self-host qua endpoint OpenAI-compatible
- [ ] Kiểm tra judge trên 20 câu có nhãn tay để chắc judge chấm hợp lý trước khi chạy full
- [ ] Answer Correctness bằng LLM-as-judge so với đáp án mẫu
- [ ] `eval/citation_eval.py`: precision/recall trích dẫn; phân bố 4 loại kết quả (answered/clarify/refused/no_basis) theo nhóm câu hỏi; tỷ lệ từ chối đúng (nhóm 4); độ chính xác kết quả số (nhóm 5)
- [ ] Chạy đánh giá với `hitl_enabled=false`
- [ ] Độ đo vận hành: độ trễ đầu-cuối (p50/p95), số vòng lặp, số lượt tool, token mỗi câu
- [ ] Đo tải bằng Locust: p50/p95 độ trễ và throughput theo số người hỏi đồng thời, có và không cache; lưu `docs/results/` (deviations #24)
- [ ] Chạy 6 cấu hình ablation trên test set (GPU, bản self-host, không dùng provider; cấu hình 3 đo lại vì prompt `generate` đã đổi ngày 22/10): (1) Qwen3-14B không RAG, (2) semantic, (3) hybrid+rerank 1 lần, (4) Agentic đầy đủ, (5) bỏ self-critique / bỏ multi-hop, (6) bỏ calculate
- [ ] Độ đo route: độ chính xác phân loại, ma trận nhầm lẫn, tỷ lệ câu nhóm (2) được `plan` tách ≥ 2 câu con (đề cương 3.5)
- [ ] Bảng kết quả theo từng nhóm câu hỏi; lưu `docs/results/`
- [ ] Bảng kết quả theo cấu hình thêm cột "answered có ít nhất một trích dẫn trỏ vào ngữ cảnh" (`citations_in_context` trong jsonl của `run_baseline`): cấu hình 3 không kiểm trích dẫn nên `answered` của nó gồm cả câu không trích dẫn hoặc trích dẫn sai (deviation #40); báo cáo ghi rõ điều này
- [ ] Phân tích lỗi: 20 câu sai tiêu biểu, phân loại nguyên nhân (truy xuất / hiệu lực / sinh / tool)

### Báo cáo
- [ ] Viết báo cáo: đặt vấn đề, khảo sát, thiết kế, cài đặt, đánh giá, kết luận, hướng phát triển
- [ ] Sơ đồ chi tiết đầy đủ các node và nhánh (đề cương hứa "trình bày trong báo cáo")
- [ ] Slide bảo vệ + kịch bản demo (chuẩn bị câu hỏi mỗi nhóm, có câu tính toán)
- [ ] Thuê GPU trước ngày demo 30 phút, chạy một câu warm-up; chuẩn bị pod dự phòng ở datacenter khác
- [ ] Dự phòng khẩn cấp (chỗ duy nhất dùng API host sẵn, deviation #38): đăng ký provider host Qwen3-14B (OpenRouter / DeepInfra / tương đương), nạp vài USD, chạy `make llm-check` qua 4/4; `.env.demo-fallback` trỏ sang endpoint đó (gồm cả biến chọn kiểu backend để tắt thinking đúng cách); lệnh `make demo-fallback` copy env rồi restart riêng API; ưu tiên pod dự phòng, provider là đường cuối; test đổi qua lại và bấm giờ trước ngày demo (deviations #23)
- [ ] Dọn repo: README, hướng dẫn chạy, license dữ liệu
