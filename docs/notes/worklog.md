# Nhật ký công việc

Ghi theo `TODO.md`: ngày nào làm xong việc gì, sản phẩm nằm ở đâu, việc nào đang dở.
Không ghi trao đổi hay lý do; quyết định thiết kế đã có trong đề cương và `CLAUDE.md`.
Mới nhất ở trên.

---

## 2026-09-24

### GĐ 2 — Soát kho dữ liệu thật

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Soát raw (khớp id, `content_hash`, văn bản rỗng) và kết quả `make process` / `make knowledge` trên dữ liệu thật | Xong | `docs/notes/parser-issues.md` |
| Sửa 7 lỗi parser P1–P7; văn bản không có Điều chunk theo mục La Mã / mục đánh số / cả văn bản (`unit`); cắt an toàn chunk > 9000 ký tự | Xong, 16 test; trên dữ liệu thật văn bản 0 chunk 376 → 20, cảnh báo 433 → 107, chunk dài nhất 126k → 16k ký tự | `src/lawrag/processing/parser.py`, `chunker.py`, `src/lawrag/schemas.py`, `tests/processing/test_parser_source_defects.py`, `docs/notes/parser-issues.md` (deviation #17) |
| Soát logic discover (chọn nhầm, bỏ sót) trên diagram đã cache | Xong | `docs/notes/discover-audit.md` |
| Sửa discover: quan hệ hướng dẫn/căn cứ từ văn bản lõi, nâng lá lên khi gặp lại, báo `unknown` khi diagram lỗi hoặc cầu dao bật; scope luật `relation` / `basis_review`; crawler đếm văn bản rỗng theo chữ thật | Xong, 7 test | `src/lawrag/vbpl/discover.py`, `src/lawrag/domain.py`, `src/lawrag/processing/scope.py`, `src/lawrag/vbpl/crawler.py`, branch `fix/discover-recall` |
| Chạy lại `make discover && make crawl && make process && make knowledge` với logic mới | Xong | 1.784 văn bản gom được, `not discovered: 0`; 4 văn bản gateway trả HTTP 500 ổn định (22507, 2165, 21817, 23570); kho 1.487 văn bản, 23.791 chunk, 113 chờ duyệt `basis_review`; `docs/thu-thap-du-lieu-review.md` mục 7 |
| Đối chiếu độ phủ độc lập: lật toàn bộ danh mục nguồn, so với discover | Xong, chạy thật: 172.456 văn bản, 1.914 ứng viên, 544 không nối tới kho | `src/lawrag/vbpl/coverage.py`, `tests/vbpl/test_coverage.py`, target `make coverage`, `docs/huong-dan-chay.md` 2.4, `docs/notes/vbpl-survey.md` mục 10 |
| Chuẩn hóa NFC trong `domain.py` (15 văn bản bị sót vì tên diagram viết dấu tổ hợp); discover lấy danh mục làm điểm xuất phát, chỉ `VBQPPL` (deviation #18) | Xong, 3 test | `src/lawrag/domain.py`, `src/lawrag/vbpl/discover.py`, `coverage.py` |
| Chạy lại discover, crawl, coverage, process với danh mục | Xong | 2.380 văn bản gom, `not discovered: 0`, độ phủ 0/1.914; 8 văn bản HTTP 500 cố định; `docs/thu-thap-du-lieu-review.md` mục 7 |
| Luật `not_normative` trong `scope.py` (đề cương 2.3 chỉ lấy VBQPPL, loại 19 công văn, sắc lệnh chưa phân loại, văn bản hợp nhất); đọc lại có giữ bảng khi toàn văn nằm trong bảng (26-LĐTT, 33-LĐ/TT) | Xong, 3 test | `src/lawrag/processing/scope.py`, `parser.py`; kho 2.190 văn bản, 34.044 chunk |
| Discover mở rộng theo vai trò (tài liệu review nhóm): chỉ seed, seed-old và `title` mở rộng; `guidance` (mã 9 và dòng CSV) chỉ thêm | Xong, 1 test mới; mô phỏng offline 2.380 → 2.323 văn bản gom, mất 31 văn bản ngoài lĩnh vực trong kho | `src/lawrag/vbpl/discover.py`, `README.md`, `docs/thu-thap-du-lieu-review.md` |
| Sửa lỗi nhãn theo thứ tự gặp: văn bản vừa mã 3 vừa mã 9 bị gắn `basis` (38 văn bản `relation` rơi sang `basis_review`, gồm TT 26/2016/TT-BYT, NĐ 205/2004, TT 34/2013/TT-BYT); nay lấy nhãn mạnh nhất | Xong, 1 test; mô phỏng: gom 2.318, kho 2.156, chỉ mất 34 lá ngoài lĩnh vực | `src/lawrag/vbpl/discover.py` |
| Hình 2 thêm HITL theo đề cương 3.3: rẽ nhánh "ngữ cảnh vẫn mơ hồ và HITL bật?" → `interrupt()` hỏi người dùng rồi truy xuất tiếp; Fallback tách (b) kho thiếu văn bản + link vbpl.vn, (c) cảnh báo + văn bản liên quan; hàng đợi leo thang PostgreSQL | Xong | `docs/Hinh2_kien_truc_v2.drawio`, ảnh trong `docs/De_cuong_so_bo_v2.docx` (PDF 12 trang) |
| Xuất lại Hình 2: nới ô Legal Tools (phần Computation Tool tràn khỏi ô), dời phần dưới 50px; thay ảnh trong docx giữ chiều cao cũ | Xong | `docs/Hinh2_kien_truc_v2.drawio`, `docs/De_cuong_so_bo_v2.docx` (PDF 12 trang, bố cục như trước) |
| Sửa Hình 1 (`Hinh1_pipeline_v2.drawio`): ô thu thập, làm sạch, phân tích cấu trúc, chunking theo đoạn 3.1 mới; ô embedding chỉ còn BGE-M3; ô bộ kiểm thử thêm nhóm (5) tính toán; xuất PNG bằng draw.io CLI và thay ảnh trong docx | Xong | `docs/Hinh1_pipeline_v2.drawio`, `docs/De_cuong_so_bo_v2.docx` (PDF 12 trang, Hình 1 ở trang 3) |
| Sửa docx đề cương: 3.1 (nguồn qua API, hai đường gom, quy mô ~2.150 văn bản, làm sạch, phân tích cấu trúc, chunk văn bản không có Điều), 4.3 dòng thu thập, 4.4 rủi ro hiệu lực | Xong | `docs/De_cuong_so_bo_v2.docx` (6 đoạn + 1 ô bảng, định dạng run giữ nguyên, PDF 12 trang); deviation #1, #2, #3, #5, #6, #15–#18 → `sửa docx` |
| Chạy lại `make discover`, `make process && make knowledge` theo quy tắc mở rộng mới | Xong | gom 2.318, độ phủ 0/1.914; kho 2.156 văn bản, 32.694 chunk, `basis_review` 99; `docs/thu-thap-du-lieu-review.md` mục 7 |
| Duyệt 113 văn bản `basis_review`: giữ 15 (TT 46/2016/TT-BYT, NĐ 43/2021, TT 09/2023/TT-BYT, TT 09/2025/TT-BYT, NĐ 111/2022, NĐ 235/2026, 8 QCVN vệ sinh lao động của Bộ Y tế, TT 122/2020/TT-BCA), loại phần còn lại | Xong | `data/testset/document_list.csv` (23 dòng) |
| Bỏ cụm khớp tình cờ trước khi dò từ khóa (vị trí việc làm, lao động công ích, huân chương; tên Bộ không gạch nối): 67 văn bản không còn khớp | Xong, 1 test | `src/lawrag/domain.py`, `tests/test_domain.py` |
| Crawl theo discover lần 1 (1.532 văn bản): tải 1.411, lỗi mạng 4; `make process` giữ 1.392/2.009 văn bản, 18.537 chunk, 356 văn bản không ra chunk (P7), ~330 văn bản khu vực công/quân đội/người có công lọt vào nhờ từ khóa | Xong, chờ quyết định | `data/processed/`, `docs/notes/parser-issues.md` |
| Chạy lại `make process`, `make knowledge` (`data/processed` hiện tại là bản cũ: 86 văn bản, 4.632 chunk) | Chưa | người dùng chạy |

---

## 2026-09-23

### GĐ 1–2 — Chạy thật hạ tầng và kho dữ liệu, sửa lỗi phát hiện khi chạy

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Dựng hạ tầng: Docker, `make up`, `make migrate` (10 bảng trên PostgreSQL thật), Langfuse Cloud, tải BGE-M3 và reranker | Xong | `docs/setup-ha-tang.md` (mục 6 sửa lệnh tải BGE-M3 bằng `BGEM3FlagModel`) |
| Chạy thật `make discover`, `make crawl`, `make process` | Xong | 598 văn bản (depth 0/1/2/3 = 6/47/158/387), 38.646 chunk trước khi lọc; `docs/notes/deviations.md` dòng 6 |
| Chạy thật `make index` trên CPU | Dừng | ~30 chunk/phút, ước ~20 giờ; chuyển sang GPU thuê (deviation #13) |
| Luật lọc phạm vi kho lúc đọc; soát lại thấy loại nhầm 48 văn bản lao động, thêm luật giữ theo `document_list.csv` và tiêu đề | Xong, 12 test | `src/lawrag/processing/scope.py`, `tests/processing/test_scope.py`; 127/598 văn bản (deviation #14) |
| Parser tách phụ lục, khối chữ ký, văn bản kèm theo; chunk phụ lục có cờ; sửa `chunk_id` trùng | Xong, 7 test | `src/lawrag/processing/parser.py`, `chunker.py`, `schemas.py`; 6.417 chunk, 158 phụ lục, 0 id trùng (deviation #15) |
| Indexer sắp theo độ dài, `--resume` | Xong, 3 test | `src/lawrag/processing/indexer.py`, `tests/processing/test_indexer.py` |
| Hướng dẫn chạy `make index` trên GPU thuê | Xong | `docs/huong-dan-chay.md` mục 3.2 |
| Đo độ phủ của discover bằng diagram: 577 văn bản lao động được kho nhắc tới mà chưa tải; đổi discover sang mở rộng theo mức liên quan tới điểm bất động | Xong (code + test), chưa chạy lại | `src/lawrag/vbpl/discover.py`, `src/lawrag/domain.py`, `tests/vbpl/test_discover.py`, `tests/test_domain.py` (deviation #16) |
| Gộp `main` (loader PostgreSQL): loader dùng chung `unique_key` với chunker và cùng bộ lọc phạm vi | Xong, 2 test | `src/lawrag/processing/loader.py`, `tests/processing/test_loader.py`; trên dữ liệu thật 127 văn bản, 4.080 Điều, 12.933 Khoản, khóa khớp `chunk_id` |
| Chạy lại `make process`, `make knowledge`, `make index` trên kho đã lọc | Chưa | người dùng chạy |

### GĐ 2 — Nạp kho tri thức vào PostgreSQL

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Nạp metadata, quan hệ, định nghĩa, trạng thái vào PostgreSQL | Xong (chưa chạy trên PostgreSQL thật) | `src/lawrag/processing/loader.py`, target `make load-db`, cờ `--doc-ids` nạp một phần |
| Engine dùng driver psycopg 3 cho loader và Alembic | Xong | `src/lawrag/storage/db.py`, `alembic/env.py` |
| Script `make reindex` chạy lại toàn bộ từ `data/raw` | Xong | `Makefile` (process → knowledge → index --recreate → load-db) |
| Test trên SQLite có bật khóa ngoại | Xong, 11 + 5 test | `tests/processing/test_loader.py`, `tests/storage/test_db.py` |
| Cách chạy và cách kiểm tra kết quả | Xong | `docs/huong-dan-chay.md` 3.3, 3.4; `src/lawrag/processing/README.md` |

---

## 2026-09-18

### GĐ 2 — Đánh chỉ mục vào Qdrant

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Embedding BGE-M3 dense + sparse theo lô, upsert vào Qdrant, `--limit` / `--recreate` | Xong (chưa chạy model thật) | `src/lawrag/processing/indexer.py`, target `make index` |
| Test trên Qdrant in-memory với embedder giả | Xong, 7 test | `tests/processing/test_indexer.py` |
| Cách chạy và cách kiểm tra kết quả | Xong | `docs/huong-dan-chay.md` 3.2, `src/lawrag/processing/README.md` |

---

## 2026-09-15

### GĐ 3 — Tầng truy xuất (code + test với mô hình giả, chưa chạy model thật)

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Hình dạng collection Qdrant: hai named vector, payload là Chunk làm phẳng, id UUID5 | Xong | `src/lawrag/storage/qdrant.py` |
| Kiểu kết quả `Hit`, protocol `Embedder` và `Reranker`, bọc BGE-M3 và cross-encoder (import lười) | Xong | `retrieval/hit.py`, `embedder.py`, `rerank.py` |
| Lọc metadata hai dạng (vị từ Python và Filter Qdrant), quy tắc hiệu lực hai cấp | Xong | `retrieval/filters.py` |
| Dense, sparse có đọc số hiệu và số Điều, RRF, facade `Retriever` | Xong | `retrieval/semantic.py`, `keyword.py`, `hybrid.py`, `retriever.py` |
| Ba tham số tinh chỉnh trong config | Xong | `config.py`: `retrieval_top_k`, `rrf_k`, `rerank_keep` |
| Test trên Qdrant in-memory với embedder và reranker giả | Xong, 34 test | `tests/retrieval/`, `tests/storage/test_qdrant.py` |
| Chạy với BGE-M3 và reranker thật, đo Recall@k | Chưa (cần kho dữ liệu và nhóm `models`) | |
| `eval/retrieval_eval.py` | Chưa (chờ schema bộ kiểm thử) | |

### GĐ 5 — CI

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Marker `models` / `integration` / `llm`, `--strict-markers`; CI và `make test` bỏ qua, `make test-all` chạy hết | Xong | `pyproject.toml`, `Makefile`, `tests/README.md` |
| `timeout-minutes`, `concurrency` hủy run cũ, báo coverage | Xong | `.github/workflows/ci.yml` |
| Python tối thiểu 3.12, ruff target py312 | Xong | `pyproject.toml`, `CLAUDE.md`, `docs/huong-dan-chay.md` |
| Branch protection cho `main` | Chưa (cài đặt trên GitHub, người dùng làm) | |

### GĐ 1 — Xác nhận gateway bằng máy thật

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Chạy `make gateway-check`, cả bốn endpoint trả 200; `POST /doc/all` total 49276; `/doc/139264` 347 775 ký tự, 220 `prov-article`, `provisionTree` rỗng | Xong | `docs/notes/gateway-check.json` |
| Header `Referer` + UA hóa ra không bắt buộc (gọi trần vẫn 200), khác dự đoán của khảo sát | Xong | mục 2 và mục 9 `docs/notes/vbpl-survey.md`, quy tắc 1 `src/lawrag/vbpl/README.md` |
| Xem lỗi hiệu lực Luật BHXH 41/2024 trên giao diện | Chưa (việc làm tay trên trình duyệt) | |
| Chạy thật `make discover` | Dở: dừng giữa chừng, đã cache 74 file diagram | `data/raw/diagrams/` |

### GĐ 2 — Hiệu lực cấp Điều vào metadata chunk

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| `chunk_document` nhận `ValidityReport`, gắn `article_eff_effect`, `repealed_by_doc_id`, `validity_conflict` cho từng chunk | Xong | `src/lawrag/processing/chunker.py` |
| Ba quy tắc gán: sự kiện cấp Điều phủ mọi Khoản, sự kiện cấp Khoản không phủ ngược, lấy mức nặng nhất, bỏ qua sự kiện suy từ cạnh sửa đổi | Xong | `chunker.validity_index`, `chunker.article_validity` |
| `make process` đọc thêm `history/{id}.json` và `edges.jsonl`, in thêm số văn bản mâu thuẫn và số chunk có hiệu lực riêng | Xong | `src/lawrag/processing/pipeline.py` |
| Test | Xong, 106 test pass | `tests/processing/test_chunk_validity.py` |
| Tài liệu | Xong | `src/lawrag/processing/README.md` |

### GĐ 2 — Vân tay và lệnh delta

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Ba vân tay `content_hash` / `meta_hash` / `history_hash`, bỏ qua trường biến động (`viewCount`, `updatedDate`, `aiResults`) và khoảng trắng giữa hai thẻ | Xong | `src/lawrag/vbpl/fingerprint.py` |
| Ghi ba vân tay và `history_rows` vào `manifest.jsonl` ở bước crawl | Xong | `src/lawrag/vbpl/crawler.py` |
| `make delta`: hai chế độ probe qua gateway và `--old` so hai manifest offline; không tải gì, chỉ in lệnh cần chạy | Xong | `src/lawrag/vbpl/delta.py`, Makefile |
| Bẫy tự hết hiệu lực: probe luôn gọi `/history` cho mọi văn bản, kể cả văn bản đã hết hiệu lực | Xong | `delta.probe` |
| Test | Xong, 98 test pass | `tests/vbpl/test_fingerprint.py`, `test_delta.py`, bổ sung `test_crawler.py`, `fakes.py` |
| Tài liệu: bảng module, hai chế độ delta, mục 2.4 hướng dẫn chạy | Xong | `src/lawrag/vbpl/README.md`, `docs/huong-dan-chay.md` |
| Sửa hướng dẫn chạy theo kết quả đo thật: bảng mong đợi của `gateway-check` thay bằng số đã đo, cảnh báo `discover` không resume được, thứ tự lệnh GĐ 2, `delta` vào danh sách lệnh cần mạng | Xong | `docs/huong-dan-chay.md` mục 2, 2.1, 2.2, 6 |

## 2026-09-14

### GĐ 0 — Đề cương

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Cập nhật đề cương: tool calculate, tool check_source, HITL nhẹ, hàng đợi leo thang, LLM Qwen3-14B (dev qua provider, eval/demo self-host AWQ), judge Qwen3-32B self-host, bỏ API thương mại, hạ tầng và chi phí GPU | Xong | `docs/De_cuong_so_bo_v2.docx` |
| Cập nhật Hình 2: thêm calculate, check_source vào hộp tool | Xong (drawio), ảnh trong docx chưa thay | `docs/Hinh2_kien_truc_v2.drawio` |
| Xóa file drawio không dùng | Xong | `Hinh2a_tongquan.drawio` đã xóa |
| Sửa mục 3.1 và bảng 4.3 theo kết quả khảo sát (kênh lấy là API gateway) | Chưa | |
| Điền tên phân công, kiểm tra giá GPU | Chưa | |

### GĐ 1 — Khởi tạo repo

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Cấu trúc thư mục, pyproject, ruff, pytest, .gitignore | Xong | `pyproject.toml`, `src/lawrag/`, `tests/` (3 test pass) |
| `config.py` pydantic-settings, `.env.example` hai chế độ dev/demo | Xong | `src/lawrag/config.py`, `.env.example` |
| docker-compose Qdrant + PostgreSQL + Langfuse | Viết xong, chưa chạy thử | `docker/docker-compose.yml`, `docker/init-langfuse-db.sql` |
| CI GitHub Actions ruff + pytest | Viết xong, chưa có lần push nào | `.github/workflows/ci.yml` |
| CLAUDE.md, TODO.md, Makefile, README | Xong | gốc repo |

### GĐ 1 — Khảo sát và danh sách văn bản

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Khảo sát vbpl.vn: cách lấy dữ liệu, cấu trúc HTML, lược đồ, phân trang, rate limit | Xong | `docs/notes/vbpl-survey.md` |
| Xác nhận ID gateway của 5 luật gốc | Xong | `data/testset/document_list.csv` |
| Chốt danh sách đầy đủ văn bản lao động | Dở: mới có 5 luật seed + 2 nghị định; phần còn lại sinh từ diagram rồi duyệt tay | |
| Xác nhận bằng Python `POST /doc/all`, header bắt buộc, payload đầy đủ `/doc/139264` | Chưa (cần máy có mạng ra ngoài) | |
| Thiết kế schema PostgreSQL, schema JSONL chunk | Chưa | |

### GĐ 2 — Thu thập (code, chưa chạy thật)

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Bảng mã referenceType / effStatus, fail-loud khi mã lạ | Xong | `src/lawrag/vbpl/vocab.py` |
| Client gateway: GET doc/history/diagram, POST doc/all, header bắt buộc, pacing, 4xx không retry; lệnh `check` cho việc xác nhận GĐ 1 | Xong (test offline) | `src/lawrag/vbpl/client.py`, `make gateway-check` |
| Discover: mở rộng từ seed qua diagram theo bảng mã, cache diagram, breaker | Xong (test offline) | `src/lawrag/vbpl/discover.py`, `make discover` |
| Crawler: tải doc + history, resume, manifest, failed_ids | Xong (test offline) | `src/lawrag/vbpl/crawler.py`, `make crawl` |
| Bố cục data/raw | Xong | `src/lawrag/storage/raw.py` |
| Chạy thật discover và crawl, đo số văn bản | Chưa (cần máy có mạng) | |

### GĐ 1 — Schema dữ liệu

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Schema PostgreSQL 10 bảng (snapshots, documents, articles, clauses, doc_relations, article_status, definitions, sessions, query_logs, escalations) | Xong | `src/lawrag/storage/models.py` |
| Migration Alembic đầu tiên, sinh offline bằng SQLite | Xong | `alembic/`, `make migration` / `make migrate` |
| Schema JSONL cho chunk, tách nguyên văn khỏi chuỗi ngữ cảnh | Xong | `src/lawrag/schemas.py` |
| Test schema trên SQLite trong bộ nhớ (10 bảng, ràng buộc unique, cascade) | Xong | `tests/storage/test_models.py`, `tests/test_schemas.py` |
| Chạy migration lên PostgreSQL thật | Chưa (cần docker) | |

### Toàn bộ docstring và comment chuyển sang tiếng Việt

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Dịch docstring, comment trong `src/` và `tests/`; commit vẫn tiếng Anh | Xong | quy ước ghi trong `CLAUDE.md` |

### GĐ 2 — Làm sạch, phân tích cấu trúc, chunking (code, chưa chạy trên dữ liệu thật)

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Làm sạch HTML: NFC, khoảng trắng, bỏ bảng và đoạn trùng, giữ id/class prov-* | Xong | `src/lawrag/processing/cleaner.py` |
| Parser hai đường: theo class prov-* và dự phòng regex cho HTML cũ | Xong | `src/lawrag/processing/parser.py` |
| Kiểm tra số Điều liên tục, báo cáo văn bản lỗi | Xong | `parser_report.jsonl`, `parser_issues.txt` |
| Chunking 1 Điều một chunk, tách xuống Khoản khi dài, có parent_id và chuỗi ngữ cảnh | Xong | `src/lawrag/processing/chunker.py` |
| Lệnh chạy offline raw → chunks.jsonl | Xong | `src/lawrag/processing/pipeline.py`, `make process` |
| Test với fixture HTML kiểu mới và kiểu cũ | Xong, 52 test pass | `tests/processing/fixtures/`, `test_cleaner/parser/chunker/process.py` |
| Chạy trên dữ liệu thật, kiểm tay 5 văn bản mẫu | Chưa (chờ crawl) | |

### Sắp xếp lại package theo chức năng

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Tách `data/` (11 module) thành `vbpl/` (nguồn), `processing/` (biến đổi), `storage/` (lưu trữ), `schemas.py` (hợp đồng dùng chung) | Xong | `src/lawrag/`, `tests/` gương theo |
| Cập nhật Makefile, README, CLAUDE.md, TODO theo đường dẫn mới | Xong | |

Ba ranh giới đã chốt: chỉ `vbpl/` gọi mạng; `processing/` không ghi vào `data/raw`; `schemas.py`
ở tầng gốc để `retrieval/` không phải import ngược vào `processing/`.

### Tài liệu hướng dẫn

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Hướng dẫn chạy tổng: cài đặt, thu thập, xử lý, cơ sở dữ liệu, cấu hình, làm việc offline, sự cố hay gặp | Xong | `docs/huong-dan-chay.md` |
| README tổng quan + cách chạy cho từng package (9 package) | Xong | `src/lawrag/*/README.md` |
| Bản đồ mã nguồn và ba ranh giới giữa các package | Xong | `src/lawrag/README.md` |
| README cho tests | Xong | `tests/README.md` |
| README gốc trỏ sang toàn bộ tài liệu | Xong | `README.md` |

### Sửa CI đỏ

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| CI đỏ ở lần chạy #7: `ruff format --check` đòi format khối code Python trong `docs/setup-ha-tang.md` | Xong | `pyproject.toml` loại `*.md` khỏi ruff, ghim `ruff>=0.16,<0.17` |
| Nguyên nhân: commit tài liệu chỉ chạy pytest và bộ kiểm liên kết, không chạy `make lint` | Xong | Thêm vào `CLAUDE.md`: bắt buộc `make lint test` trước mỗi commit |

### Quyết định: không làm dashboard theo dõi cập nhật luật

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Khảo sát xem các repo cùng loại có làm dashboard không | Xong | Không repo nào làm; một luận văn GraphRAG có delta crawl dạng script, một repo có Grafana nhưng là giám sát hạ tầng |
| Chốt: giữ phạm vi snapshot theo đề cương mục 2.3, thay dashboard bằng lệnh `make delta` và một khối trạng thái kho trên trang quản trị đã có kế hoạch | Xong | 4 việc mới trong `TODO.md`, không phải sửa docx |

### GĐ 1 — Tóm tắt 5 bài nền tảng

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Tóm tắt RAG, ReAct, Self-RAG, CRAG, Adaptive-RAG, mỗi bài một trang có số liệu và phần áp dụng vào đồ án | Xong | `docs/notes/papers/` |
| Mạch phát triển 5 bài và bốn chỗ đề tài đi xa hơn, để viết phần khảo sát báo cáo | Xong | `docs/notes/papers/README.md` |
| Thêm một việc mới vào TODO: độ đo riêng cho node route | Xong | `TODO.md` |

### Tài liệu hạ tầng và fine-tune

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Hướng dẫn dựng Docker, PostgreSQL, Qdrant, Langfuse: cài đặt, migration, khóa Langfuse, hình dạng collection, sao lưu, sự cố | Xong | `docs/setup-ha-tang.md` |
| Hướng dẫn fine-tune embedding: khi nào nên làm, sinh dữ liệu theo khía cạnh, hard negative, cấu hình huấn luyện, ngưỡng quyết định giữ hay bỏ | Xong | `docs/fine-tune-embedding.md` |
| Trỏ hai tài liệu từ README gốc, hướng dẫn chạy, README của storage và retrieval | Xong | |

### GĐ 2 — Metadata, quan hệ, hiệu lực cấp Điều (code, chưa chạy trên dữ liệu thật)

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Hai trường tiêu đề và tóm tắt do máy sinh trong schema chunk và bảng articles, kèm migration | Xong | `schemas.py`, `storage/models.py`, `alembic/versions/` |
| Chuẩn hóa cạnh quan hệ, tra hai chiều | Xong | `processing/relations.py` |
| Hiệu lực cấp Điều từ expiryProvisions và cạnh sửa đổi; 7 phép kiểm tra mâu thuẫn | Xong | `processing/validity.py` |
| Bảng thuật ngữ từ điều "Giải thích từ ngữ" | Xong | `processing/definitions.py` |
| Bảng khai triển 33 từ viết tắt lao động | Xong | `processing/abbreviations.py` |
| Lệnh `make knowledge` sinh 3 bảng tra cứu và danh sách mâu thuẫn | Xong | `processing/knowledge.py` |
| Test | Xong, 81 test pass | `tests/processing/` |
| Chạy trên dữ liệu thật, duyệt danh sách mâu thuẫn | Chưa (chờ crawl) | |

Hai phép kiểm tra mâu thuẫn sinh ra từ lỗi thật đã bắt gặp khi khảo sát: một Luật hết hiệu lực
toàn bộ sau chưa đầy 400 ngày (Luật Bảo hiểm xã hội 41/2024), và history từng ghi hết hiệu lực
toàn bộ rồi sửa lại (Bộ luật Lao động 2019). Cả hai đều có test riêng.

### Chốt hai đề xuất từ khảo sát, sửa đề cương

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| Thêm bullet "Bổ sung tiêu đề bằng mô hình ngôn ngữ" vào mục 3.1 | Xong | `docs/De_cuong_so_bo_v2.docx` |
| Viết lại bullet bộ kiểm thử ở mục 3.5: nhóm 1 và 2 có bản nháp do LLM sinh theo khía cạnh, nhóm 3/4/5 viết tay, nhãn cuối do người gán | Xong | nt |
| Thêm rủi ro "Dùng LLM ở khâu dữ liệu có thể sinh nội dung sai" vào mục 4.4 | Xong | nt |
| Dòng 10 bảng khác biệt chuyển sang trạng thái "sửa docx" | Xong | `docs/notes/deviations.md` |

### Khảo sát công trình liên quan, phần dữ liệu

| Việc | Trạng thái | Sản phẩm |
|---|---|---|
| So phần dữ liệu với các dự án và bài báo cùng làm RAG pháp luật Việt Nam | Xong | `docs/notes/related-work-data.md` |
| Bổ sung 5 việc mới vào TODO (3 trong phạm vi đề cương, 2 là đề xuất chờ chốt) | Xong | `TODO.md` |
| Thêm dòng 9 và 10 vào bảng khác biệt | Xong | `docs/notes/deviations.md` |

### Kết quả khảo sát ảnh hưởng tới TODO

- Kênh thu thập đổi từ cào HTML sang gateway JSON `vbpl-bientap-gateway.moj.gov.vn/api/qtdc/public/doc/{id}` (+ `/history`, `/diagram`). Khối "Thu thập" GĐ 2 đã viết lại.
- Toàn văn HTML có sẵn class `prov-*` và id UUID; task parser GĐ 2 đổi thành đọc class, regex chỉ dự phòng.
- Có bảng mã `referenceType` (13 mã) và `effStatus`; thêm task `vocab.py` đóng băng bảng mã.
- Nguồn có lỗi dữ liệu hiệu lực (Luật BHXH 41/2024); thêm task kiểm tra mâu thuẫn hiệu lực ở GĐ 2.

### Git

- Branch `feature/project-scaffold`: 2 commit (docs đề cương + scaffold).
- Branch `feature/vbpl-survey` (tạo từ scaffold): khảo sát, worklog, deviations, quy ước.
- Branch `feature/gateway-crawler`: code thu thập GĐ 2. Đã merge vào main.
- Branch `feature/vietnamese-docstrings`: dịch docstring. Đã merge vào main.
- Branch `feature/db-schema`: schema PostgreSQL, Alembic, schema chunk. Đã merge vào main.
- Branch `feature/parser-chunker`: cleaner, parser, chunker, lệnh process. 52 test pass.
- Chưa push lên GitHub.
