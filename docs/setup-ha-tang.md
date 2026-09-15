# Dựng hạ tầng: Docker, PostgreSQL, Qdrant, Langfuse

Ba dịch vụ nền chạy bằng Docker Compose trên máy cá nhân hoặc VPS. GPU **không** nằm trong nhóm
này: mô hình ngôn ngữ là một endpoint cấu hình qua `.env`, xem `docs/huong-dan-chay.md` mục 5.

| Dịch vụ | Ảnh | Cổng | Dùng làm gì |
|---|---|---|---|
| Qdrant | `qdrant/qdrant:v1.12.4` | 6333 (HTTP), 6334 (gRPC) | vector dense + sparse, hybrid search |
| PostgreSQL | `postgres:16-alpine` | 5432 | metadata, quan hệ văn bản, phiên, log, hàng đợi leo thang |
| Langfuse | `langfuse/langfuse:2` | 3000 | trace từng bước Agent, token, độ trễ |

Tài nguyên tối thiểu: 4 GB RAM và 10 GB đĩa cho ba dịch vụ với kho cỡ vài trăm văn bản. Embedding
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

## 2. Khởi động ba dịch vụ

```bash
make up                                     # tương đương docker compose -f docker/docker-compose.yml up -d
docker compose -f docker/docker-compose.yml ps
```

Ba container phải ở trạng thái `running`, riêng `postgres` phải `healthy`. Nếu chưa thì xem log:

```bash
docker compose -f docker/docker-compose.yml logs --tail=50 postgres
docker compose -f docker/docker-compose.yml logs --tail=50 langfuse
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

### 3.1. Tạo database cho Langfuse, chỉ lần đầu

Compose dựng sẵn database `lawrag`. Langfuse cần database riêng:

```bash
docker compose -f docker/docker-compose.yml exec postgres \
  psql -U lawrag -c "CREATE DATABASE langfuse;"
```

### 3.2. Tạo bảng bằng Alembic

```bash
make migrate                      # alembic upgrade head
```

Kiểm tra 10 bảng đã có:

```bash
docker compose -f docker/docker-compose.yml exec postgres \
  psql -U lawrag -d lawrag -c "\dt"
```

Phải thấy: `snapshots`, `documents`, `articles`, `clauses`, `doc_relations`, `article_status`,
`definitions`, `sessions`, `query_logs`, `escalations`, cộng bảng `alembic_version`.

**Đây là lần đầu migration chạy trên PostgreSQL thật.** Từ trước tới giờ migration chỉ được sinh
và kiểm trên SQLite, mà SQLite bỏ qua một số ràng buộc. Nếu có lỗi kiểu kiểu dữ liệu hoặc ràng
buộc, sửa `storage/models.py` rồi sinh migration mới bằng `make migration M="..."`.

### 3.3. Vài lệnh hay dùng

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

### 3.4. Quay lui migration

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
`payload_to_chunk`). `processing/indexer.py` (chưa có) chỉ việc gọi vào đó, không tự định nghĩa
lại. Bản in-memory không hỗ trợ payload index, `ensure_collection` tự bỏ qua bước đó.

### 4.3. Thử nhanh không cần Docker

`qdrant-client` có chế độ chạy trong bộ nhớ, dùng để viết và test phần truy xuất khi chưa có
Docker:

```python
from qdrant_client import QdrantClient
client = QdrantClient(":memory:")
```

### 4.4. Sao lưu

```bash
curl -X POST http://localhost:6333/collections/labor_law/snapshots
curl -s http://localhost:6333/collections/labor_law/snapshots | jq
```

Bản chụp nằm trong volume `qdrant_data`. Với đồ án thì không cần sao lưu Qdrant: kho dựng lại
được từ `data/raw` bằng `make process` và `make reindex`.

---

## 5. Langfuse

### 5.1. Tạo tài khoản và lấy khóa

1. Mở `http://localhost:3000`, đăng ký một tài khoản cục bộ. Đây là bản self-host, dữ liệu nằm
   trong PostgreSQL của bạn, không gửi đi đâu.
2. Tạo một Organization và một Project, đặt tên gì cũng được, ví dụ `lawrag`.
3. Vào Settings của project, mục API Keys, tạo cặp khóa mới.
4. Chép vào `.env`:

```ini
LANGFUSE_HOST=http://localhost:3000
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
```

### 5.2. Đổi hai bí mật trước khi đưa lên VPS

`docker/docker-compose.yml` đang để `NEXTAUTH_SECRET` và `SALT` là giá trị mẫu. Chạy cục bộ thì
không sao, nhưng trước khi deploy phải đổi:

```bash
openssl rand -base64 32      # chạy hai lần, lấy hai giá trị khác nhau
```

### 5.3. Dùng để làm gì

Langfuse là nơi lấy số liệu vận hành của mục 4.6 trong đề cương: độ trễ đầu cuối, số vòng lặp,
số lượt gọi tool, token mỗi câu hỏi. Đặc biệt, **phân vị 95 của số lượt gọi tool** là căn cứ để
hiệu chỉnh ba mức ngân sách trong `.env` (`MAX_TOOL_CALLS_PER_RUN`, `MAX_ITERATIONS`,
`MAX_TOOL_CALLS_TOTAL`), thay vì giữ mãi các con số khởi đầu 4, 3 và 12.

---

## 6. Tải mô hình embedding và reranker

Hai mô hình tải một lần rồi nằm trong cache của Hugging Face, không liên quan Docker.

```bash
.venv/bin/pip install -e ".[models]"     # kéo theo torch, khoảng 2-3 GB

.venv/bin/python - <<'PY'
from sentence_transformers import SentenceTransformer, CrossEncoder
SentenceTransformer("BAAI/bge-m3")                 # ~2,2 GB
CrossEncoder("BAAI/bge-reranker-v2-m3")            # ~2,3 GB
print("đã tải xong")
PY
```

Mặc định cache ở `~/.cache/huggingface`. Muốn đổi chỗ thì đặt `HF_HOME`.

Trên CPU, embedding kho vài trăm văn bản mất khoảng vài chục phút; rerank 50 chunk cho một câu hỏi
mất vài giây. Chấp nhận được cho đồ án. Có GPU thì đặt `EMBEDDING_DEVICE=cuda` trong `.env`.

---

## 7. Thứ tự dựng từ đầu

```bash
make setup                                  # môi trường Python
make up                                     # ba dịch vụ
docker compose -f docker/docker-compose.yml exec postgres psql -U lawrag -c "CREATE DATABASE langfuse;"
make migrate                                # 10 bảng
# mở localhost:3000, tạo project, chép khóa vào .env
.venv/bin/pip install -e ".[models]"        # mô hình embedding và reranker
make gateway-check && make discover && make crawl
make process && make knowledge
make reindex                                # khi indexer.py đã có
```

---

## 8. Sự cố hay gặp

| Triệu chứng | Nguyên nhân | Cách xử lý |
|---|---|---|
| `permission denied ... docker.sock` | Chưa vào nhóm docker | `sudo usermod -aG docker $USER` rồi đăng nhập lại |
| `port is already allocated` | Cổng 5432 hoặc 3000 đã có dịch vụ khác | Dừng dịch vụ kia, hoặc đổi cổng trái trong compose |
| Langfuse khởi động rồi thoát | Chưa tạo database `langfuse` | Chạy lệnh `CREATE DATABASE` ở mục 3.1 rồi `make up` lại |
| `make migrate` báo không kết nối được | PostgreSQL chưa `healthy`, hoặc `POSTGRES_DSN` sai host | Chờ vài giây; trong `.env` phải là `localhost` khi chạy từ máy, `postgres` khi chạy trong container |
| Qdrant trả 404 cho collection | Chưa đánh chỉ mục | Chạy `make reindex` |
| Tải mô hình bị treo | Mạng tới Hugging Face chậm | Đặt `HF_ENDPOINT=https://hf-mirror.com` rồi thử lại |
| Máy hết RAM khi embedding | Nạp cả hai mô hình cùng lúc | Chạy embedding trước, rerank sau; hoặc giảm batch |
