# GPU thuê theo buổi trên Vast.ai: runbook gộp

Bản gộp các bước thuê, dùng và hủy GPU. Chi tiết từng lệnh nguồn nằm ở `docs/huong-dan-chay.md`
mục 3.2 (embedding), 3.5 (reranker) và 3.7.1 (vLLM); file này gom lại thành một luồng và thêm phần
sự cố.

## 1. Mục đích và khi nào cần GPU

Máy cá nhân yếu nên GPU được thuê theo buổi trên Vast.ai (không dùng RunPod như đề cương, deviation
#19). Có bốn dịp cần GPU: (1) embedding lại cả kho khi chữ đem đi embedding đổi (CPU mất hơn 9 giờ,
deviation #13); (2) vLLM chạy Qwen3-14B-AWQ cho dev, test, đánh giá và demo (deviation #38: dev cũng
tự host, provider host sẵn chỉ là dự phòng ngày demo, #23); (3) reranker bge-reranker-v2-m3 bản TEI
GPU đặt cạnh vLLM cho đánh giá và demo, vì TEI bản CPU hết RAM (deviation #30); (4) judge Qwen3-32B
AWQ trên card 48 GB ở GĐ 6. Chỉ đổi metadata thì không cần GPU (`make index-payload`, chạy CPU).

## 2. Chuẩn bị một lần

- Cài `vastai` CLI (nằm ở `~/.local/bin`), rồi `vastai set api-key <khóa>` (khóa lấy ở trang tài
  khoản Vast, không ghi vào repo).
- SSH key đã đăng ký trên Vast: kiểm bằng `vastai show ssh-keys`.
- Mạng: mạng công ty chặn cổng SSH của Vast (cổng cao như 13156, 33080); kết nối treo ở
  `Connection timed out during banner exchange`. Dùng mạng nhà hoặc phát 4G/5G. Thử nhanh:
  `ssh -T -p 443 git@ssh.github.com` cũng treo là mạng đang chặn.
- Dung lượng truyền: embedding cả buổi khoảng 0,3 GB nếu bật nén `-C`; vLLM chỉ vài MB vì máy thuê
  tự tải trọng số.

## 3. Chọn máy

```bash
# vLLM (RTX 3090 24 GB)
vastai search offers 'num_gpus=1 gpu_name=RTX_3090 reliability>=0.995 cuda_vers>=12.8 inet_down>=300 disk_space>=60 cpu_arch=amd64 rentable=true verified=true' -o 'dph+'
```

Tiêu chí: 1 GPU 24 GB (embedding chạy được từ 16 GB với `--batch-size 16`); reliability từ 0,995
tới 0,999 (mục 3.2 dùng 99,9%); Max CUDA >= 12.8; `inet_down` >= 300 Mbps cho vLLM (embedding:
download >= 200, upload >= 100 Mbps); đĩa 60 GB cho vLLM (~10 GB trọng số), 40 GB cho embedding; CPU
x86 (bỏ Grace/GH200).

Đọc output: bảng giá nằm ở phần dưới của output; thêm `--raw` để lấy JSON. Chọn máy rẻ nhất đạt
tiêu chí. Tránh máy ở Trung Quốc đại lục (Hugging Face bị chặn, không tải được trọng số). Tránh V100:
AWQ cần sm75 trở lên. Máy gần Việt Nam thì mỗi lô upsert qua tunnel nhanh hơn.

## 4. Tạo máy và tra IP, cổng

```bash
# vLLM
vastai create instance <ID> --image vllm/vllm-openai:v0.11.0 --disk 60 --ssh --direct --raw
vastai show instance <INSTANCE> --raw | grep -E '"actual_status"|"intended_status"|"public_ipaddr"|"HostPort"'
```

(Embedding: template NVIDIA CUDA, chế độ SSH, disk 40 GB, image ở luồng A.) Dùng dòng **Direct SSH**
của máy: `ssh -p <cổng> root@<ip> ...`.

- `intended_status: stopped` ngay sau khi tạo nghĩa là máy vừa bị người khác thuê: `vastai destroy
  instance <INSTANCE> -y` rồi chọn ID khác.
- `actual_status: loading` vài phút đầu là đang tải image; chờ tới `running` và có `HostPort`.

## 5. Luồng A: embedding lại kho (mục 3.2)

Image: `nvidia/cuda:12.8.1-runtime-ubuntu22.04`. Điều kiện: Qdrant ở máy cá nhân đang chạy với
`ulimits.nofile` 65535 (có sẵn trong `docker/docker-compose.yml`); code trên `main` khớp với file
chunk (`schemas.py` dùng `extra="forbid"`).

```bash
# Máy cá nhân
make up
wc -l data/processed/chunks.jsonl          # 32731 (snapshot 01/10/2026, code từ 05/10/2026)
ssh -o ConnectTimeout=20 -p <cổng> root@<ip> exit      # thử trước; hỏi yes/no là thông
scp -C -P <cổng> data/processed/chunks.jsonl root@<ip>:/root/chunks.jsonl
ssh -C -p <cổng> -R 6333:localhost:6333 root@<ip>

# Trên máy thuê, trong phiên ssh vừa mở
nvidia-smi
curl -s localhost:6333/collections         # thấy "labor_law": tunnel đã thông
command -v uv || { curl -LsSf https://astral.sh/uv/install.sh | sh && source $HOME/.local/bin/env; }
git clone https://github.com/qhuyitb/vietnam-labor-law-agentic-rag.git && cd vietnam-labor-law-agentic-rag
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[models]"
.venv/bin/python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
time EMBEDDING_DEVICE=cuda QDRANT_URL=http://localhost:6333 \
  .venv/bin/python -m lawrag.processing.indexer --chunks /root/chunks.jsonl --recreate --batch-size 32

# Đứt giữa chừng: ssh lại (vẫn -R 6333:...) rồi chạy tiếp, KHÔNG --recreate
time EMBEDDING_DEVICE=cuda QDRANT_URL=http://localhost:6333 \
  .venv/bin/python -m lawrag.processing.indexer --chunks /root/chunks.jsonl --resume --batch-size 32
```

`QDRANT_TIMEOUT_S` (mặc định 60 s, thử lại 3 lần chờ 5/10/15 s): lần 2026-10-22 trên 5G, bản cũ
dừng ở chunk 7.328 với `ResponseHandlingException: timed out`; đặt `QDRANT_TIMEOUT_S=120` rồi
`--resume`. Chế độ `--resume` im lặng khi bỏ qua chunk đã có; theo dõi bằng
`curl -s localhost:6333/collections/labor_law` ở máy cá nhân.

Kiểm tra ở máy cá nhân: số point bằng 32.731, trạng thái `green`. Cảnh báo `Qdrant client version
... is incompatible with server version 1.12.4` không làm hỏng việc ghi. Sau đó đẩy chỉ mục cho
nhóm bằng `make index-push` (tag hiện hành là `INDEX_ID` trong Makefile).

## 6. Luồng B: vLLM cho Agent (mục 3.7.1)

```bash
# Máy cá nhân: giữ phiên này mở suốt buổi
ssh -o ServerAliveInterval=30 -p <PORT> -L 8000:localhost:8000 root@<IP>

# Trên máy thuê
nvidia-smi --query-gpu=name,memory.total --format=csv        # RTX 3090, 24576 MiB
python3 -c "import vllm; print(vllm.__version__)"             # 0.11.0
nohup python3 -m vllm.entrypoints.openai.api_server \
  --model Qwen/Qwen3-14B-AWQ --max-model-len 16384 \
  --enable-auto-tool-choice --tool-call-parser hermes \
  --enable-prefix-caching --gpu-memory-utilization 0.9 \
  --host 0.0.0.0 --port 8000 > /root/vllm.log 2>&1 &
tail -f /root/vllm.log            # chờ "Application startup complete" (3–5 phút tải trọng số), Ctrl+C
curl -s localhost:8000/v1/models | head -c 300                 # thấy Qwen/Qwen3-14B-AWQ
```

Ở máy cá nhân, terminal thứ hai:

```bash
make up
curl -s localhost:8000/v1/models | head -c 100
export LLM_BASE_URL=http://localhost:8000/v1 LLM_MODEL=Qwen/Qwen3-14B-AWQ LLM_API_KEY=EMPTY LLM_PROVIDER_KIND=vllm
make llm-check                                                 # 4/4 phép thử đạt
make baseline-dev
make baseline-dev ARGS="--verify"
```

Biến `export` đè lên `.env`, không phải sửa file.

## 7. Tùy chọn: TEI reranker cạnh vLLM

Eval và demo chạy reranker trên GPU box bằng TEI bản GPU với `RERANKER_BACKEND=tei` (và
`RERANKER_URL`), bắt buộc chạy `make rerank-check` trước, phải in `KHỚP`. Lệnh dựng container TEI
(image `ghcr.io/huggingface/text-embeddings-inference:86-1.8` theo ghi chú Vast runbook) chưa được
ghi trong `docs/huong-dan-chay.md`, cần bổ sung khi chạy thật. Xem mục 3.5, 3.6 của hướng dẫn và
deviation #30. Dev vẫn dùng reranker CPU trong tiến trình (~40 s mỗi câu).

## 8. Kết thúc buổi

```bash
vastai destroy instance <INSTANCE> -y
vastai show instances                                          # phải ra "No instances found"
```

Destroy, không Stop: Stop vẫn bị tính tiền ổ đĩa. Sau đó chuyển về wifi.

## 9. Sự cố hay gặp

| Triệu chứng | Nguyên nhân và cách xử lý |
|---|---|
| SSH treo ở `banner exchange` | Mạng chặn cổng SSH lạ; dùng 4G/5G hoặc mạng nhà |
| Qdrant `Too many open files` (~16 nghìn point) | Cần `ulimits.nofile` 65535 trong compose; `make up` tạo lại container, rồi `--resume` |
| `ResponseHandlingException: timed out` | Đặt `QDRANT_TIMEOUT_S=120`, ssh lại với `-R`, chạy `--resume` |
| `llm-check`: `thinking_off` trượt | Thiếu `LLM_PROVIDER_KIND=vllm` |
| `llm-check`: `tool_call` trượt | Thiếu `--enable-auto-tool-choice --tool-call-parser hermes` |
| `create instance` trả `success: false` hoặc `intended_status: stopped` | Máy bị thuê mất; destroy, chọn ID khác |
| Image không có `vllm` | Cài tay trên máy thuê: `curl -LsSf https://astral.sh/uv/install.sh \| sh && source $HOME/.local/bin/env`, rồi `uv venv --python 3.12 /root/venv && uv pip install --python /root/venv/bin/python vllm`; chạy lại lệnh `nohup` ở luồng B với `/root/venv/bin/python` thay cho `python3` |
| Không tải được trọng số | Máy ở Trung Quốc đại lục, Hugging Face bị chặn; chọn máy khác |
| Schema chunk báo lỗi ở chunk đầu | Code trên máy thuê cũ hơn file chunk; clone lại từ `main` |

## 10. Số liệu đã đo

| Ngày | Việc | Máy | Kết quả |
|---|---|---|---|
| 2026-10-01 | Index 32.715 chunk, `--batch-size 32` | RTX 3090, 0,25 USD/giờ | khoảng 13 phút (4 phút 30 giây + 8 phút 41 giây với `--resume`) |
| 2026-10-05 | Index lại 32.731 chunk, `EMBEDDING_MAX_LENGTH=8192` | RTX 3090 | 18 phút 51 giây |
| 2026-10-15 | `make llm-check` vLLM Qwen3-14B-AWQ | RTX 3090 | 4/4; chat 0,57 s, structured 1,13 s, tool_call 0,55 s |
| 2026-10-22 | Embedding lại (`--recreate`, timeout ở 7.328 chunk trên 5G, rồi `--resume`) | RTX 3090 | khoảng 34 phút kể cả một lần timeout; khoảng 0,30 USD cả buổi |
| 2026-10-22 | Buổi vLLM | RTX 3090 | thời gian bật: đang chạy, điền sau; chi phí: đang chạy, điền sau |

Mốc tham chiếu: CPU máy cá nhân khoảng 1 chunk/giây (hơn 9 giờ cho cả kho).
