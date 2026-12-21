# Host vLLM (Qwen3-14B-AWQ) trên GPU thuê theo buổi

Hướng dẫn một mạch từ lúc tìm máy tới lúc hủy máy, chỉ cho việc bật LLM. Embedding lại kho và
reranker xem `gpu-setup.md`. Mọi khâu cần LLM (dev, test, eval, demo) đều chạy theo cách này
(deviation #38); provider host sẵn chỉ là dự phòng ngày demo (#23).

Máy thuê chính **chỉ chạy vLLM**. Qdrant, PostgreSQL, embedding câu hỏi vẫn ở máy cá nhân. Máy cá
nhân nối tới vLLM qua SSH tunnel, nên `LLM_BASE_URL` luôn là `http://localhost:8000/v1`.

Reranker: dev chạy CPU ở máy cá nhân (40–50 s mỗi câu). Lượt chạy dài (`make agent-dev ARGS="--limit 0"`,
eval, demo) thì chạy reranker trên GPU, mỗi lượt chấm còn khoảng 1 s. Cách **đã chạy được** là
TEI trên một máy thuê thứ hai loại rẻ (mục 5b). Chạy chung card với vLLM thì đủ VRAM (vLLM để
`--gpu-memory-utilization 0.80`, reranker fp16 khoảng 1,1 GB) nhưng **chưa thử**: mỗi máy Vast là một
container, image vLLM không có sẵn TEI (deviation #53).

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
- **Đo tốc độ mạng ngay khi vào máy mới**, trước khi cài hay tải gì. `inet_down` do chủ máy tự khai và có thể
  sai: ngày 2026-10-25 một máy khai đủ tiêu chí nhưng tải khoảng 2,6 MB/s (giảm còn dưới 1 MB/s), cài vLLM không
  xong nổi, phải hủy. Máy thay thế tải 28,8 MB/s, tải gói và cài vLLM xong sau vài phút. Máy thuê thường không
  có `curl`; đo bằng Python (`urllib`) tải thử 50 MB từ Hugging Face (`Range: bytes=0-50000000`); cần từ
  20 MB/s, dưới 5 MB/s thì đổi máy ngay.
- **Tạo máy bằng lệnh `vastai create instance ... --image vllm/vllm-openai:v0.11.0` ở mục 2**, đừng dùng mẫu
  mặc định của giao diện web: mẫu mặc định cho image chung, đĩa chỉ 32 GB và chưa có vLLM (hai buổi 23/10 và
  25/10 đều gặp), phải cài tay.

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

**Thử nghiệm độ trễ, chưa dùng chính thức: speculative decoding kiểu ngram.** vLLM đoán trước vài
token bằng cách tìm chuỗi lặp trong prompt rồi kiểm một lượt. Câu trả lời ở đây hay chép nguyên văn
điều luật từ ngữ cảnh nên dễ đoán trúng. Theo tài liệu vLLM, cách này lossless về thuật toán (greedy
ra đúng chuỗi token như khi tắt, sampling giữ phân phối), chỉ lệch do sai số số thực như mọi lượt
chạy lại. Thêm vào lệnh trên:

```bash
  --speculative-config '{"method": "ngram", "num_speculative_tokens": 4, "prompt_lookup_min": 2, "prompt_lookup_max": 5}' \
```

Chưa kiểm trên vLLM 0.11.0 có chạy cùng structured output và tool calling không: bật xong phải
`make llm-check` đủ 4/4. Đo trong cùng một buổi GPU, `--workers 1`, cùng bộ dev: một lượt tắt, một
lượt bật; so bảng "thời gian theo node" và p50 của `make agent-dev`, so kết quả bằng
`make eval-compare`. Chỉ giữ khi nhanh hơn rõ mà không khác biệt có ý nghĩa; khi đó ghi deviation.

`import vllm` báo không có module thì image sai (image chung của Vast, không phải
`vllm/vllm-openai`); cài tay, ghim đúng bản đã test và `transformers<5` (xem lỗi dưới):

```bash
command -v uv >/dev/null || (curl -LsSf https://astral.sh/uv/install.sh | sh && source $HOME/.local/bin/env)
uv venv --python 3.12 /root/venv && uv pip install --no-cache --python /root/venv/bin/python vllm==0.11.0
# chạy lại lệnh nohup ở trên, thay python3 bằng /root/venv/bin/python
```

`uv pip install` kéo luôn `torch` và các gói đi kèm (~9 GB tải về); `--no-cache` tiết kiệm đĩa trên
máy chỉ có 32 GB (image chung không cho chọn 60 GB như mục "Tìm máy"). 2026-10-23: cài xong `vllm`
mà vLLM sập lúc nạp tokenizer với `AttributeError: Qwen2Tokenizer has no attribute
all_special_tokens_extended` — `uv` kéo `transformers` mới nhất (bản 5.x), vLLM 0.11.0 viết cho bản
4.x. Sửa: `uv pip install --no-cache --python /root/venv/bin/python "transformers>=4.56,<5"` rồi bật
lại vLLM.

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

Mặc định rerank chạy CPU ở máy cá nhân, khoảng 40–50 s mỗi câu; màn hình im lặng cho tới khi in
bảng. Chạy đủ 45 câu hay chạy eval thì bật reranker GPU trước: chung card với vLLM ở mục 5c (thử trước), không khớp thì TEI trên máy thứ hai ở mục 5b.

## 5b. Reranker TEI trên máy thuê thứ hai (lượt chạy dài, eval, demo)

Đã chạy được ngày 2026-10-14 (`make eval-tune`): RTX 3060 12 GB, 0,07–0,08 USD/giờ, `make rerank-check`
ra `KHỚP` (chênh điểm lớn nhất 0,0038, thứ tự 8 đầu trùng), 0,7–1,0 s mỗi câu so với 41–156 s trên
CPU (`docs/notes/retrieval-results.md`).

**Tìm máy.** Image `86-1.8` dựng cho kiến trúc sm86 (RTX 3060, 3080, 3090, A4000, A5000, A6000); card
khác thì phải dùng tag khác, nên lọc đúng sm86. Bản `1.5` lỗi lúc tải mô hình từ Hugging Face
("relative URL without a base"), không dùng.

```bash
vastai search offers 'num_gpus=1 gpu_name in [RTX_3060,RTX_3080,RTX_3090,RTX_A4000,RTX_A5000] reliability>=0.99 inet_down>=200 disk_space>=20 cpu_arch=amd64 rentable=true verified=true' -o 'dph+'
```

**Tạo máy.** Không cần SSH: TEI tự chạy theo `--args`, máy cá nhân gọi thẳng vào cổng mà Vast mở ra.
`--raw` phải đứng **trước** `--args`, nếu không nó bị truyền vào container.

```bash
vastai create instance <ID> --image ghcr.io/huggingface/text-embeddings-inference:86-1.8 --disk 20 \
  --env '-p 8081:8081' --raw --args --model-id BAAI/bge-reranker-v2-m3 --port 8081
vastai show instance <TEI_INSTANCE> --raw | grep -E '"actual_status"|"public_ipaddr"|"HostPort"'
```

Lấy `public_ipaddr` và `HostPort` ứng với cổng `8081/tcp` (cổng ngoài, thường khác 8081). Máy tải
image và mô hình mất vài phút.

**Kiểm rồi mới dùng** (ở máy cá nhân, terminal đã `export` biến LLM ở mục 5):

```bash
curl -s http://<IP>:<HOSTPORT>/health && echo OK                     # TEI đã sẵn sàng
export RERANKER_BACKEND=tei RERANKER_URL=http://<IP>:<HOSTPORT>
make rerank-check                                                    # phải in KHỚP; KHÔNG KHỚP thì không dùng
make agent-dev ARGS="--limit 0"                                      # rerank giờ chạy trên TEI
```

- `rerank-check` không ra `KHỚP` thì bỏ `RERANKER_BACKEND` và chạy CPU như mặc định; số chỉ so được
  với các lượt trước khi điểm khớp (deviation #25).
- Lượt so sánh A/B (ví dụ có và không có một quy tắc prompt) phải dùng **cùng một backend reranker**.
- Gọi thẳng cổng ngoài nên mạng công ty cũng chặn y như SSH: dùng 4G/5G suốt buổi.
- `config` của lượt chạy trong jsonl ghi `reranker_backend`; kiểm là `tei` trước khi đọc số.

## 5c. Reranker chạy chung card với vLLM (đã chạy thật 2026-10-25)

Chưa chạy thật lần nào; thử ngay đầu buổi đo A/B (Huy chốt 25/10). Mục đích: khỏi thuê máy thứ hai
như 5b. Card 24 GB đủ VRAM: vLLM của LLM để `--gpu-memory-utilization 0.80`, reranker
fp16 khoảng 1,1 GB nên một tiến trình vLLM thứ hai với `0.08` (khoảng 1,9 GB) là vừa. Trên Vast mỗi
máy là một container và image vLLM không có TEI, nên reranker cũng chạy bằng vLLM.

Bật **LLM trước** (mục 4, nhưng đổi `--gpu-memory-utilization 0.9` thành `0.80`), chờ
`Application startup complete`, rồi mới bật reranker: vLLM kiểm lượng VRAM còn trống lúc khởi động,
bật ngược thứ tự thì LLM không đủ chỗ.

```bash
nohup python3 -m vllm.entrypoints.openai.api_server   --model BAAI/bge-reranker-v2-m3 --task score   --gpu-memory-utilization 0.08 --host 0.0.0.0 --port 8081 > /root/vllm-rerank.log 2>&1 &
tail -f /root/vllm-rerank.log
curl -s localhost:8081/v1/models | head -c 200                       # có "BAAI/bge-reranker-v2-m3"
curl -s localhost:8081/rerank -H 'Content-Type: application/json'   -d '{"model":"BAAI/bge-reranker-v2-m3","query":"nghỉ phép","documents":["nghỉ hằng năm","tiền lương"]}'
```

Cổng reranker là `8081` (cùng cổng như TEI ở 5b, khớp `RERANKER_URL` mặc định); thêm
`-L 8081:localhost:8081` vào lệnh SSH ở mục 3 (cạnh `-L 8000`). Ở máy cá nhân:

```bash
export RERANKER_BACKEND=vllm RERANKER_URL=http://localhost:8081
make rerank-check            # phải in KHỚP; KHÔNG KHỚP thì không dùng
make agent-dev ARGS="--limit 0"
```

`make rerank-check` với `vllm` kiểm thêm **thang điểm**: mọi điểm phải trong [0, 1] (vLLM áp sigmoid
cho cross-encoder một nhãn giống TEI `raw_scores=false`). Điểm ngoài khoảng đó nghĩa là vLLM trả logit
thô, ngưỡng `grade_skip_high`/`grade_skip_low` sẽ sai theo, nên không dùng.

Điều đã kiểm ngày 2026-10-25 (RTX 3090, vLLM 0.11.0) và điều còn mở:
- **Đã kiểm:** cờ `--task score` được chấp nhận ở vLLM 0.11.0 (`Supported_tasks: ['encode', 'classify',
  'score']`); `make rerank-check` KHỚP, vLLM chấm 0,5–0,7 s so với 13–19 s trên CPU (số liệu ở
  `docs/notes/retrieval-results.md`).
- **Đã kiểm:** 0,08 đủ, reranker khởi động cùng lúc với LLM ở 0,80 mà không OOM. Nếu máy khác báo OOM thì
  tăng lên `0.10` và giảm LLM xuống `0.78`. Chunk dài nhất kho khoảng 3.000 token nên `--max-model-len`
  mặc định của reranker (8192) là đủ. Thứ tự bật: LLM trước, chờ `Application startup complete` (khoảng
  3 phút kể từ lúc nạp mô hình, gồm tải trọng số), rồi bật reranker (khoảng 1,5 phút).
- Hai lượt A/B phải dùng **cùng một backend reranker**; kiểm `reranker_backend` trong jsonl là `vllm`.
- Quyết định sau buổi thử: `rerank-check` KHỚP thì chuyển hẳn sang một máy và cập nhật deviation #53;
  không khớp thì giữ cách máy thứ hai ở mục 5b.

## 6. Hủy máy (ngay khi xong)

```bash
vastai destroy instance <INSTANCE> -y
vastai destroy instance <TEI_INSTANCE> -y   # nếu đã bật mục 5b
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
| SSH chạy được một lúc rồi `Connection timed out` dù trước đó thông | Mạng cá nhân đổi từ 4G/5G sang Wi-Fi giữa buổi (`Test-NetConnection` cho thấy `InterfaceAlias: Wi-Fi`). Wi-Fi nhà/công ty có thể chặn cổng SSH của Vast dù internet vẫn bình thường (`Test-NetConnection 1.1.1.1 -Port 443` vẫn `True`). Chuyển lại 4G/5G và ngắt hẳn Wi-Fi trước khi SSH lại; nếu đổi mạng không nối lại được, kiểm trạng thái máy trên trang Instances rồi quyết định nối lại hay Destroy |
| `vLLM` sập lúc nạp tokenizer, `AttributeError: Qwen2Tokenizer has no attribute all_special_tokens_extended` | Image không có sẵn vLLM, cài tay bằng `uv` kéo `transformers` bản 5.x không tương thích vLLM 0.11.0. Ghim `transformers>=4.56,<5` (mục 4) |
| `curl http://<IP>:<HOSTPORT>/health` treo hoặc bị reset | TEI chưa tải xong mô hình (chờ thêm), hoặc mạng chặn cổng Vast (chuyển 4G/5G). Dùng `HostPort`, không dùng 8081 |
| TEI báo lỗi tải mô hình "relative URL without a base" | Image sai bản; dùng `text-embeddings-inference:86-1.8` |

## Số liệu đã đo

| Ngày | Card | Việc | Kết quả |
|---|---|---|---|
| 2026-10-15 | RTX 3090 (Vast) | `make llm-check` | 4/4; chat 0,57 s, structured 1,13 s, tool_call 0,55 s |
| 2026-10-22 | RTX 3090 (Vast, 0,27 USD/giờ) | `make llm-check` qua tunnel | 4/4; chat 2,23 s, structured 2,05 s, tool_call 0,70 s |
| 2026-10-22 | RTX 3090 (Vast, 0,27 USD/giờ) | bật vLLM | tạo máy 13:49, vLLM khởi động 23:53:15 → sẵn sàng 23:57:20 giờ máy thuê (**4 phút 05 giây**, tải trọng số ~10 GB) |
| 2026-10-22 | RTX 3090 (Vast) | `make baseline-dev` ×2 (10 câu) | 10/10 answered, 9/10 gold; 17–43 s/câu (rerank CPU chiếm phần lớn) |
| 2026-10-22 | RTX 3090 (Vast) | `make baseline-dev ARGS="--limit 0"` (43 câu dev) | 42 answered, 34/43 gold, 0 lỗi, 22 phút, 30,8 s/câu |
| 2026-10-22 | cả buổi (~50 phút) | | credit 2,732 → 2,506 USD, tức **0,23 USD** |
| 2026-10-23 | RTX 3090 (Vast, image chung, cài tay vLLM 0.11.0 + ghim `transformers<5`) | `make llm-check` qua tunnel | 4/4; chat 3,77 s, thinking_off 0,00 s, structured 2,89 s, tool_call 0,72 s |
| 2026-10-23 | RTX 3090 (Vast) | `make agent-dev ARGS="--limit 0"` (45 câu dev, graph agentic đầy đủ, HITL tắt) | 33 answered, 8 clarify, 2 no_basis, 2 refused, 0 lỗi; 43 phút, p50 47,4 s/câu, p95 119,9 s/câu. Chi tiết: `docs/notes/retrieval-results.md` mục "Graph agentic chạy thật lần đầu" |
| 2026-10-25 | RTX 3090 (Vast, image chung, cài tay vLLM, mạng 28,8 MB/s) | `make llm-check`; vLLM LLM (0,80) rồi reranker `vllm` (0,08) chung card; `make rerank-check` | 4/4 (chat 3,53 s, structured 1,92 s, tool_call 0,59 s); LLM sẵn sàng sau khoảng 3 phút kể từ lúc nạp mô hình, reranker sau khoảng 1,5 phút; `rerank-check` KHỚP (chênh điểm 0,0004, thứ tự trùng, thang 0–1), vLLM 0,5–0,7 s so với 13–19 s CPU |
| 2026-10-25 | RTX 3090 (Vast) | `make agent-dev` ×3 (A: `main` sửa filter, B: thêm "dừng sớm", C: thêm #94), mỗi lượt 45 câu dev | 32/38, 34/38, 33/38 trúng nhãn; 16–18 phút mỗi lượt, p50 16–18 s/câu, p95 39–47 s (chi tiết `retrieval-results.md`) |
| 2026-10-25 | cả buổi | | giờ thuê và chi phí thật: chờ Huy (Billing); máy đầu bị hủy vì mạng quá chậm |
| 2026-10-23 | cả buổi (~2 giờ, gồm cài tay vLLM, 2 lượt `agent-dev`, tunnel rớt giữa chừng) | | chi phí ước tính theo giá buổi trước (~0,27 USD/giờ), **không có số dư credit chính xác** của buổi này (không vào được trang Billing); Destroy ngay khi tunnel không nối lại được |
| 2026-10-26 tối | RTX 3090 (Vast, Tây Ban Nha, 0,2167 USD/giờ, image `vllm/vllm-openai:v0.11.0`, đĩa 60 GB, mạng đo 46,9 MB/s) | `llm-check` 4/4, `rerank-check` KHỚP (chênh 0,0006, vLLM 1,3–1,6 s so với 22–26 s CPU); `agent-dev` ×3 (L1, vòng 1, vòng 2) và `baseline-dev --verify` ×1 trên 49 câu dev | image có sẵn vLLM nên từ lúc tạo máy tới LLM sẵn sàng khoảng 10 phút; agent 23–27 phút/lượt, cơ sở khoảng 7 phút; máy chạy 21:04–22:33 (khoảng 89 phút), khoảng **0,32 USD** (ước tính, chưa có số Billing); hủy bằng `vastai destroy instance 57824262 -y` |
| 2026-10-26 | RTX 3090 (Vast, 0,2410 USD/giờ, image `vastai/base-image:cuda-13.0.3-auto`, cài tay vLLM 0.11.0 và `transformers` 4.57.6, mạng 42,3 MB/s) | `make llm-check`; LLM (0,80) rồi reranker `vllm` (0,08) chung card; `make rerank-check` | 4/4 (chat 1,61 s, thinking_off 0,00 s, structured 1,90 s, tool_call 0,65 s); `rerank-check` KHỚP (chênh điểm 0,0004, vLLM 1,2–1,9 s so với 14–28 s CPU); init engine của LLM 69 giây lần đầu, 29 giây lần khởi động lại (đã có cache) |
| 2026-10-26 | máy cá nhân | `make rerank-check` lần đầu | **36 phút 30 giây**, gần hết là tải BGE-M3 và reranker local (4,57 GB) ở 2–4 MB/s vì máy chưa có cache; các lượt sau không tải lại khi `HF_HOME` trỏ đúng thư mục cache |
| 2026-10-26 | RTX 3090 (Vast) | sinh lại tiêu đề 15 Điều (kèm `11591:21`), index lại toàn kho thành v9, đẩy lên HF | `process` ra 0 cache cũ; 32.729 point `green`, snapshot 272 MB; lần chạy đầu đứt SSH ở 17.920 point (nghi do máy cá nhân ngủ, chưa xác nhận), chạy tiếp bằng `--resume` nạp thêm 14.809 point; đẩy `index-2026-10-01-v9` và metadata (upload 1,75 MB/s). Đĩa máy thuê 32 GB: sau khi cài môi trường embedding còn 3,0 GB, phải xóa `/root/lawrag/.venv` mới đủ chỗ cho reranker |
| 2026-10-26 | RTX 3090 (Vast) | `make agent-dev ARGS="--limit 0"` ×2 (49 câu dev) và `make baseline-dev ARGS="--verify --limit 0"` ×2 | agent 36/42 và 34/42 trúng nhãn, 17 phút 36 giây và 17 phút 26 giây; cơ sở 38/42 và 38/42, 6 phút 44 giây và 6 phút 16 giây (chi tiết `retrieval-results.md`); hai lượt cơ sở đầu lỗi kết nối reranker, sửa ở #105 |
| 2026-10-26 | cả buổi | | máy chạy khoảng 3,4 giờ (3,37 giờ lúc `vastai show instances` trước khi hủy) với 0,2410 USD/giờ, tức khoảng **0,81 USD** (ước tính, chưa có số Billing); hủy bằng `vastai destroy instance 57784596` (bản CLI cũ trên máy thuê không nhận `-y`); chưa có xác nhận từ người thuê máy |
