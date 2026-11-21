# Dựng hạ tầng: Docker, PostgreSQL, Qdrant, Langfuse Cloud

Ba dịch vụ nền chạy bằng Docker Compose trên máy cá nhân (không có VPS, deviation #27). GPU **không** nằm trong nhóm
này: mô hình ngôn ngữ là một endpoint cấu hình qua `.env`, xem `docs/huong-dan-chay.md` mục 5.
Langfuse cũng không nằm ở đây: trace gửi lên Langfuse Cloud, xem mục 5.

| Dịch vụ | Ảnh | Cổng | Dùng làm gì |
|---|---|---|---|
| Qdrant | `qdrant/qdrant:v1.19.2` | 6333 (HTTP), 6334 (gRPC) | vector dense + sparse, hybrid search |
| PostgreSQL | `postgres:16.15-alpine` | 5432 | metadata, quan hệ văn bản, phiên, log, hàng đợi leo thang |
| Redis | `redis:7.4.2-alpine` | 6379 (chỉ `127.0.0.1`) | bộ đếm rate limit dùng chung giữa các bản sao API (deviation #22); không lưu đĩa |

Tài nguyên tối thiểu: 4 GB RAM và 10 GB đĩa cho hai dịch vụ với kho cỡ vài trăm văn bản. Embedding
và reranker chạy CPU cần thêm khoảng 6 GB RAM khi nạp mô hình.

---

## 1. Cài Docker

Ubuntu và các bản dẫn xuất:

```bash
sudo apt update
sudo apt install -y ca-certificates curl gnupg
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" \
| sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

Cho phép chạy không cần `sudo`, phải đăng xuất rồi đăng nhập lại mới có tác dụng:

```bash
sudo usermod -aG docker $USER
newgrp docker
docker run --rm hello-world      # phải in ra "Hello from Docker!"
docker compose version           # phải là v2 trở lên
```

---

## 2. Khởi động hai dịch vụ

```bash
make up                                     # tương đương docker compose -f docker/docker-compose.yml up -d
docker compose -f docker/docker-compose.yml ps
```

Hai container phải ở trạng thái `running`, riêng `postgres` phải `healthy`. Nếu chưa thì xem log:

```bash
docker compose -f docker/docker-compose.yml logs --tail=50 postgres
docker compose -f docker/docker-compose.yml logs --tail=50 qdrant
```

Dừng và giữ nguyên dữ liệu:

```bash
make down
```

Xóa sạch cả dữ liệu (chỉ làm khi thật sự muốn dựng lại từ đầu, **không hoàn tác được**):

```bash
docker compose -f docker/docker-compose.yml down -v
```

---

## 3. PostgreSQL

### 3.1. Tạo bảng bằng Alembic

Compose dựng sẵn database `lawrag`, chỉ cần tạo bảng:

```bash
make migrate                      # alembic upgrade head
```

Kiểm tra 18 bảng đã có (11 bảng kho tri thức và vận hành, thêm `users`, `auth_tokens`, `messages`,
`disabled_documents`, `answer_feedback`, `site_feedback`, `admin_actions`):

```bash
docker compose -f docker/docker-compose.yml exec postgres \
  psql -U lawrag -d lawrag -c "\dt"
```

Phải thấy: `snapshots`, `documents`, `articles`, `clauses`, `doc_relations`, `article_status`,
`definitions`, `sessions`, `query_logs`, `escalations`, cộng bảng `alembic_version`.

**Đây là lần đầu migration chạy trên PostgreSQL thật.** Từ trước tới giờ migration chỉ được sinh
và kiểm trên SQLite, mà SQLite bỏ qua một số ràng buộc. Nếu có lỗi kiểu kiểu dữ liệu hoặc ràng
buộc, sửa `storage/models.py` rồi sinh migration mới bằng `make migration M="..."`.

### 3.2. Vài lệnh hay dùng

```bash
# vào psql
docker compose -f docker/docker-compose.yml exec postgres psql -U lawrag -d lawrag

# đếm dòng từng bảng
docker compose -f docker/docker-compose.yml exec postgres psql -U lawrag -d lawrag -c "
SELECT relname, n_live_tup FROM pg_stat_user_tables ORDER BY n_live_tup DESC;"

# sao lưu và phục hồi
docker compose -f docker/docker-compose.yml exec postgres pg_dump -U lawrag lawrag > backup.sql
docker compose -f docker/docker-compose.yml exec -T postgres psql -U lawrag lawrag < backup.sql
```

### 3.3. Quay lui migration

```bash
.venv/bin/alembic downgrade -1      # lui một bước
.venv/bin/alembic history           # xem lịch sử
.venv/bin/alembic current           # đang ở đâu
```

---

## 4. Qdrant

### 4.1. Kiểm tra

```bash
curl -s http://localhost:6333/healthz                 # "healthz check passed"
curl -s http://localhost:6333/collections | jq
```

Giao diện web ở `http://localhost:6333/dashboard`.

### 4.2. Hình dạng collection sẽ dùng

Một collection tên `labor_law` giữ **đồng thời vector dense và sparse**, đó là điều kiện để làm
hybrid search trong cùng một truy vấn thay vì phải thêm Elasticsearch.

| Thành phần | Giá trị | Vì sao |
|---|---|---|
| Vector dense `dense` | 1024 chiều, khoảng cách Cosine | Đúng số chiều đầu ra của BGE-M3 |
| Vector sparse `sparse` | IDF modifier | Trọng số từ vựng của chính BGE-M3, thay cho BM25 riêng |
| Payload | toàn bộ `ChunkMetadata` | Lọc hiệu lực, loại văn bản, `domain` trước khi rerank |
| Payload index | `doc_id`, `eff_effect`, `article_eff_effect`, `doc_type`, `domain`, `doc_num`, `article_number`, `level` | Lọc nhanh, bắt buộc khi kho lớn dần; ba trường sau cho tool `get_document` và khớp số hiệu, số Điều |

Hình dạng này đã cài trong `src/lawrag/storage/qdrant.py` (`ensure_collection`, `make_point`,
`payload_to_chunk`). `processing/indexer.py` chỉ việc gọi vào đó, không tự định nghĩa
lại. Bản in-memory không hỗ trợ payload index, `ensure_collection` tự bỏ qua bước đó.

### 4.3. Sao lưu

```bash
curl -X POST http://localhost:6333/collections/labor_law/snapshots
curl -s http://localhost:6333/collections/labor_law/snapshots | jq
```

Bản chụp nằm trong volume `qdrant_data`. Với đồ án thì không cần sao lưu Qdrant: kho dựng lại
được từ `data/raw` bằng `make reindex`.

---

## 5. Langfuse Cloud

Dùng Langfuse Cloud gói Hobby ở mọi khâu (dev, eval, demo), không self-host. Lý do và trạng thái
quyết định: `docs/notes/deviations.md` dòng 12.

### 5.1. Tạo project, mời thành viên, lấy khóa

1. Một người đăng ký ở `https://cloud.langfuse.com` (chọn vùng EU), tạo Organization và Project,
   ví dụ `lawrag`.
2. Settings của Organization, mục Members: mời người còn lại với role **Admin** để họ tự tạo
   được API key. Gói Hobby cho tối đa 2 thành viên.
3. Settings của Project, mục API Keys: tạo cặp khóa. Secret key chỉ hiện một lần lúc tạo.
   Mỗi người có thể dùng một cặp riêng để thu hồi độc lập; key gắn với project, không gắn với
   người, nên muốn biết trace của ai thì gắn `user_id` hoặc `tags` lúc gửi.
4. Chép vào `.env` của từng người:

```ini
LANGFUSE_HOST=https://cloud.langfuse.com
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
```

### 5.2. Giới hạn của gói Hobby

| Giới hạn | Giá trị | Hệ quả |
|---|---|---|
| Units (trace, observation, score) | ~50.000 mỗi tháng | Một câu hỏi tốn ~20–30 units, một lượt eval 200 câu ~5.000. Tháng chạy nhiều cấu hình ablation thì chia lượt sang hai tháng hoặc chỉ bật trace cho cấu hình chính |
| Xem dữ liệu | 30 ngày gần nhất | Không dùng Langfuse làm nơi lưu số liệu báo cáo |
| Thành viên | 2 | Đủ cho nhóm |

Số liệu dùng trong báo cáo lấy từ bảng `query_logs` (PostgreSQL) và file kết quả trong
`docs/results/`, không lấy từ trace trên Cloud. Con số giới hạn có thể đổi, xem lại ở
`https://langfuse.com/pricing`.

### 5.3. Dùng để làm gì

Langfuse là nơi lấy số liệu vận hành của mục 4.6 trong đề cương: độ trễ đầu cuối, số vòng lặp,
số lượt gọi tool, token mỗi câu hỏi. Đặc biệt, **phân vị 95 của số lượt gọi tool** là căn cứ để
hiệu chỉnh ba mức ngân sách trong `.env` (`MAX_TOOL_CALLS_PER_RUN`, `MAX_ITERATIONS`,
`MAX_TOOL_CALLS_TOTAL`), thay vì giữ mãi các con số khởi đầu 4, 3 và 12.

---

## 6. Tải mô hình embedding và reranker

Hai mô hình chạy cục bộ trên CPU, không gọi API ngoài. Trọng số tải một lần rồi nằm trong cache
của Hugging Face, không liên quan Docker. Tải bằng đúng lớp mà code dùng:

| Mô hình | Lớp trong code | Module |
|---|---|---|
| `BAAI/bge-m3` | `FlagEmbedding.BGEM3FlagModel` | `retrieval/embedder.py` |
| `BAAI/bge-reranker-v2-m3` | `sentence_transformers.CrossEncoder` | `retrieval/rerank.py` |

```bash
.venv/bin/pip install -e ".[models]"     # kéo theo torch, khoảng 2-3 GB

.venv/bin/python - <<'PY'
from FlagEmbedding import BGEM3FlagModel
from sentence_transformers import CrossEncoder
BGEM3FlagModel("BAAI/bge-m3", use_fp16=False, device="cpu")          # ~2,2 GB
CrossEncoder("BAAI/bge-reranker-v2-m3", device="cpu")               # ~2,3 GB
print("đã tải xong")
PY
```

Không tải BGE-M3 bằng `SentenceTransformer("BAAI/bge-m3")`: cách đó chỉ lấy phần dense, thiếu
`sparse_linear.pt` và `colbert_linear.pt` mà vector sparse cần. Lỡ tải kiểu đó thì cũng không hỏng,
lần đầu `make index` sẽ tự tải nốt file còn thiếu vào cùng cache.

Mặc định cache ở `~/.cache/huggingface`. Muốn đổi chỗ thì đặt `HF_HOME`. Tải bị treo thì đặt
`HF_ENDPOINT=https://hf-mirror.com` rồi chạy lại, file đã có sẽ được bỏ qua.

Trên CPU, embedding kho vài trăm văn bản mất khoảng vài chục phút; rerank 50 chunk cho một câu hỏi
mất vài giây. Chấp nhận được cho đồ án. Có GPU thì đặt `EMBEDDING_DEVICE=cuda` trong `.env`.

---

## 7. Thứ tự dựng từ đầu

```bash
make setup                                  # môi trường Python
make up                                     # Qdrant, PostgreSQL
make migrate                                # 18 bảng
# tạo project trên cloud.langfuse.com, chép khóa vào .env (mục 5)
.venv/bin/pip install -e ".[models]"        # mô hình embedding và reranker
make gateway-check && make discover && make crawl
make reindex                                # process, knowledge, index --recreate, load-db
```

---

## 8. Sự cố hay gặp

| Triệu chứng | Nguyên nhân | Cách xử lý |
|---|---|---|
| `permission denied ... docker.sock` | Chưa vào nhóm docker | `sudo usermod -aG docker $USER` rồi đăng nhập lại |
| `port is already allocated` | Cổng 5432 hoặc 6333 đã có dịch vụ khác | Dừng dịch vụ kia, hoặc đổi cổng trái trong compose |
| Không thấy trace trên Langfuse Cloud | Sai `LANGFUSE_HOST` (vùng EU/US), sai key, hoặc đã hết units trong tháng | Kiểm tra vùng của project khớp host, xem mục Usage trên Cloud |
| `make migrate` báo không kết nối được | PostgreSQL chưa `healthy`, hoặc `POSTGRES_DSN` sai host | Chờ vài giây; trong `.env` phải là `localhost` khi chạy từ máy, `postgres` khi chạy trong container |
| `make migrate` báo `No module named 'psycopg2'` | `POSTGRES_DSN` viết `postgresql://`, SQLAlchemy mặc định tìm psycopg2 | Đổi thành `postgresql+psycopg://...` để dùng psycopg 3 đã cài |
| Qdrant trả 404 cho collection | Chưa đánh chỉ mục | Chạy `make index` |
| Tải mô hình bị treo | Mạng tới Hugging Face chậm | Đặt `HF_ENDPOINT=https://hf-mirror.com` rồi thử lại |
| Máy hết RAM khi embedding | Nạp cả hai mô hình cùng lúc | Chạy embedding trước, rerank sau; hoặc giảm batch |
