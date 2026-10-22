# Host vLLM (Qwen3-14B-AWQ) trên GPU thuê theo buổi

Hướng dẫn một mạch từ lúc tìm máy tới lúc hủy máy, chỉ cho việc bật LLM. Embedding lại kho và
reranker xem `gpu-setup.md`. Mọi khâu cần LLM (dev, test, eval, demo) đều chạy theo cách này
(deviation #38); provider host sẵn chỉ là dự phòng ngày demo (#23).

Máy thuê **chỉ chạy vLLM**. Qdrant, PostgreSQL, embedding câu hỏi, reranker vẫn ở máy cá nhân.
Máy cá nhân nối tới vLLM qua SSH tunnel, nên `LLM_BASE_URL` luôn là `http://localhost:8000/v1`.

Thời gian và chi phí một buổi: khoảng 5–8 phút từ lúc tạo máy tới lúc vLLM trả lời (tải image rồi
tải trọng số ~10 GB), sau đó tùy việc. RTX 3090 giá 0,2–0,3 USD/giờ. Dung lượng mạng phía máy cá nhân
chỉ vài MB (chỉ câu hỏi và câu trả lời đi qua tunnel; trọng số do máy thuê tự tải).

## 0. Trước khi bắt đầu (một lần)

- `vastai` CLI ở `~/.local/bin`, đã `vastai set api-key`. SSH key của máy đã đăng ký trên Vast
  (`vastai show ssh-keys` phải khớp `~/.ssh/id_ed25519.pub`).
- **Chuyển sang 4G/5G** trước khi SSH. Mạng công ty chặn cổng SSH của Vast: lệnh treo ở
  `Connection timed out during banner exchange`.
- `make up` ở máy cá nhân (Qdrant, PostgreSQL) nếu định chạy Agent.

## 1. Tìm máy

```bash
vastai search offers 'num_gpus=1 gpu_name=RTX_3090 reliability>=0.995 cuda_vers>=12.8 inet_down>=300 disk_space>=60 cpu_arch=amd64 rentable=true verified=true' -o 'dph+'
```

- Output có hai bảng, **bảng giá (`$/hr`) ở phần dưới**; `head -4` sẽ cắt mất bảng giá. Muốn gọn thì
  thêm `--raw` rồi đọc `dph_total`, `geolocation`, `reliability`.
- Chọn máy rẻ nhất đạt tiêu chí. Danh sách đổi theo phút; máy rẻ bị thuê mất rất nhanh.
- **Không lấy máy ở Trung Quốc đại lục** (`geolocation` có `CN`): Hugging Face bị chặn, không tải
  được trọng số.
- Không lấy V100 dù rẻ: kernel AWQ của vLLM cần sm75 trở lên, V100 là sm70.
- Không ra máy nào thì hạ `reliability>=0.99`.

## 2. Tạo máy, tra IP và cổng

```bash
vastai create instance <ID> --image vllm/vllm-openai:v0.11.0 --disk 60 --ssh --direct --raw
```

Output có `"new_contract": <INSTANCE>`. Dòng `instance_api_key` là khóa riêng của máy đó, **không dán
lên GitHub hay chat**. `"success": false` mà vẫn có `new_contract` thì kiểm bước sau.

```bash
vastai show instance <INSTANCE> --raw | grep -E '"actual_status"|"intended_status"|"public_ipaddr"|"HostPort"'
```

- `intended_status: "stopped"` ngay sau khi tạo: máy vừa bị người khác thuê mất. Hủy ngay
  (`vastai destroy instance <INSTANCE> -y`, máy `stopped` vẫn tính tiền ổ đĩa) rồi quay lại bước 1.
- `actual_status: "loading"`: đang tải image vLLM (~10 GB), chờ 1–3 phút.
- `actual_status: "running"` và có `"HostPort": "<PORT>"` cùng `"public_ipaddr": "<IP>"`: sang bước 3.

## 3. SSH kèm tunnel

```bash
ssh -o ServerAliveInterval=30 -p <PORT> -L 8000:localhost:8000 root@<IP>
```

`-L 8000:localhost:8000` đưa cổng 8000 của máy thuê ra `localhost:8000` của máy cá nhân. Lần đầu hỏi
`yes/no` thì gõ `yes`. **Giữ phiên này mở suốt buổi**; đóng là mất tunnel.

## 4. Bật vLLM (trên máy thuê)

```bash
nvidia-smi --query-gpu=name,memory.total --format=csv        # NVIDIA GeForce RTX 3090, 24576 MiB
python3 -c "import vllm; print(vllm.__version__)"             # 0.11.0

nohup python3 -m vllm.entrypoints.openai.api_server \
  --model Qwen/Qwen3-14B-AWQ --max-model-len 16384 \
  --enable-auto-tool-choice --tool-call-parser hermes \
  --enable-prefix-caching --gpu-memory-utilization 0.9 \
  --host 0.0.0.0 --port 8000 > /root/vllm.log 2>&1 &

tail -f /root/vllm.log
```

Lần đầu tải trọng số ~10 GB (3–5 phút tùy mạng máy thuê) rồi biên dịch. Chờ dòng
`Application startup complete`, bấm `Ctrl+C` (chỉ dừng `tail`, vLLM vẫn chạy nhờ `nohup`). Kiểm:

```bash
curl -s localhost:8000/v1/models | head -c 300                 # có "Qwen/Qwen3-14B-AWQ"
```

Cờ bắt buộc, thiếu là `make llm-check` trượt: `--enable-auto-tool-choice --tool-call-parser hermes`
(tool calling), `--max-model-len 16384` (context 16k theo đề cương), `--enable-prefix-caching` (#21).

`import vllm` báo không có module thì image sai; cài tay:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh && source $HOME/.local/bin/env
uv venv --python 3.12 /root/venv && uv pip install --python /root/venv/bin/python vllm
# chạy lại lệnh nohup ở trên, thay python3 bằng /root/venv/bin/python
```

## 5. Nối từ máy cá nhân (terminal thứ hai, trong thư mục repo)

```bash
curl -s localhost:8000/v1/models | head -c 100                 # tunnel thông thì thấy tên mô hình
export LLM_BASE_URL=http://localhost:8000/v1 LLM_MODEL=Qwen/Qwen3-14B-AWQ LLM_API_KEY=EMPTY LLM_PROVIDER_KIND=vllm
make llm-check                                                 # 4 dòng [PASS], "4/4 phép thử đạt"
```

`export` đè lên `.env` trong terminal đó, không phải sửa file. Sau đó chạy việc cần LLM, ví dụ:

```bash
make baseline-dev                       # 10 câu dev, bản cơ sở
make baseline-dev ARGS="--verify"       # bật verify_citations + sinh lại
make agent-dev                          # graph agentic (intake + filter_validity), 10 câu truy xuất + mọi câu từ chối của split; --limit 0 là 45 câu
```

Rerank chạy CPU ở máy cá nhân, khoảng 40–50 s mỗi câu; màn hình im lặng cho tới khi in bảng.

## 6. Hủy máy (ngay khi xong)

```bash
vastai destroy instance <INSTANCE> -y
vastai show instances                   # phải ra "No instances found"
```

Đóng phiên SSH, chuyển về wifi. Không dùng Stop: vẫn tính tiền ổ đĩa.

## Sự cố hay gặp

| Dấu hiệu | Nguyên nhân, cách xử lý |
|---|---|
| SSH treo ở `banner exchange` | Mạng chặn cổng Vast. Chuyển 4G/5G |
| `create` ra `success: false`, `show` ra `stopped` | Máy bị thuê mất. Destroy, chọn máy khác |
| `tail` không thấy `startup complete` sau 10 phút | `grep -i error /root/vllm.log`; hết VRAM thì giảm `--gpu-memory-utilization 0.85`; tải trọng số lỗi thì máy ở vùng bị chặn Hugging Face |
| `curl localhost:8000` ở máy cá nhân lỗi kết nối | Phiên SSH đã đóng hoặc thiếu `-L`. SSH lại |
| `llm-check` trượt `thinking_off` | Thiếu `LLM_PROVIDER_KIND=vllm` |
| `llm-check` trượt `tool_call` | Thiếu `--enable-auto-tool-choice --tool-call-parser hermes` |
| `run_baseline` dừng, mã 2, "không gọi được LLM" | Tunnel rớt giữa chừng. SSH lại, chạy lại; các câu đã xong vẫn nằm trong jsonl |
| Một câu `LỖI` với `APITimeoutError` | vLLM chậm một lượt; lượt chạy vẫn tiếp. Xem trường `error` trong jsonl |

## Số liệu đã đo

| Ngày | Card | Việc | Kết quả |
|---|---|---|---|
| 2026-10-15 | RTX 3090 (Vast) | `make llm-check` | 4/4; chat 0,57 s, structured 1,13 s, tool_call 0,55 s |
| 2026-10-22 | RTX 3090 (Vast, 0,27 USD/giờ) | `make llm-check` qua tunnel | 4/4; chat 2,23 s, structured 2,05 s, tool_call 0,70 s |
| 2026-10-22 | RTX 3090 (Vast, 0,27 USD/giờ) | bật vLLM | tạo máy 13:49, vLLM khởi động 23:53:15 → sẵn sàng 23:57:20 giờ máy thuê (**4 phút 05 giây**, tải trọng số ~10 GB) |
| 2026-10-22 | RTX 3090 (Vast) | `make baseline-dev` ×2 (10 câu) | 10/10 answered, 9/10 gold; 17–43 s/câu (rerank CPU chiếm phần lớn) |
| 2026-10-22 | RTX 3090 (Vast) | `make baseline-dev ARGS="--limit 0"` (43 câu dev) | 42 answered, 34/43 gold, 0 lỗi, 22 phút, 30,8 s/câu |
| 2026-10-22 | cả buổi (~50 phút) | | credit 2,732 → 2,506 USD, tức **0,23 USD** |
