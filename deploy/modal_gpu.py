"""Modal app: Qwen3-14B-AWQ (vLLM) và reranker bge-reranker-v2-m3 (vLLM `--task score`) trên một
card A10 24 GB, thêm lựa chọn bên cạnh máy Vast thuê tay khi dùng credit Modal (deviation #99).

Bố cục giống cách đã đo trên Vast RTX 3090 (deviation #53, `docs/results/freeze-20261122.md`): hai
tiến trình vLLM chung một card, LLM 0,80 VRAM bật trước, reranker 0,08 bật sau. Lệnh vLLM ở
`modal_guard.py`. Một container chạy cả hai, mở hai URL:

    Gpu.serve_llm     https://<workspace>--lawrag-llm.modal.run      -> LLM_BASE_URL=<url>/v1
    Gpu.serve_rerank  https://<workspace>--lawrag-rerank.modal.run   -> RERANKER_URL=<url>/<LLM_API_KEY>

Khóa là `LLM_API_KEY` trong Modal Secret `lawrag-gpu`; `modal_guard.TokenGuard` trả 401 cho request
không mang khóa (header Bearer cho LLM, tiền tố đường dẫn cho reranker vì client reranker không gửi
header).

Chi phí: container còn sống là tính tiền GPU, kể cả lúc không có request. Không có request trong
`scaledown_window` (10 phút) thì Modal tắt container; request sau đó khởi động lại từ đầu (vài phút,
trọng số đã nằm trong Volume). Xong buổi thì `make modal-down` (`modal app stop`).

Cách chạy (cần modal CLI và `modal token new` một lần, xem docs/huong-dan-chay.md mục 3.7.2):
    make modal-up       # = modal deploy deploy/modal_gpu.py, rồi đánh thức container và in URL
    make modal-down     # = modal app stop lawrag-gpu -y

File này chỉ chạy bằng modal CLI (`modal deploy`), không import từ `lawrag`.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import modal

# modal_guard.py nằm cạnh file này: ở máy cá nhân là deploy/, trong container là /root
sys.path.insert(0, str(Path(__file__).resolve().parent))
from modal_guard import (  # noqa: E402
    LLM_PORT,
    RERANK_PORT,
    VLLM_IMAGE,
    llm_command,
    read_key,
    rerank_command,
    wait_ready,
)

APP_NAME = "lawrag-gpu"
SECRET_NAME = "lawrag-gpu"
MINUTES = 60
# Lần đầu tải khoảng 12 GB trọng số vào Volume; các lần sau chỉ nạp từ Volume
STARTUP_TIMEOUT = 30 * MINUTES

image = (
    modal.Image.from_registry(VLLM_IMAGE)
    .entrypoint([])
    .run_commands("ln -sf $(which python3) /usr/bin/python")
    .add_local_file(Path(__file__).resolve().parent / "modal_guard.py", "/root/modal_guard.py")
)

app = modal.App(APP_NAME)
hf_cache = modal.Volume.from_name("lawrag-hf-cache", create_if_missing=True)
vllm_cache = modal.Volume.from_name("lawrag-vllm-cache", create_if_missing=True)


@app.cls(
    image=image,
    gpu="A10",
    cpu=4.0,
    memory=24 * 1024,
    secrets=[modal.Secret.from_name(SECRET_NAME)],
    volumes={"/root/.cache/huggingface": hf_cache, "/root/.cache/vllm": vllm_cache},
    # Container rảnh 10 phút thì tắt; giữ lâu hơn là trả tiền GPU cho lúc không chạy gì
    scaledown_window=10 * MINUTES,
    timeout=STARTUP_TIMEOUT,
    # Tối đa 4 card A10 chạy song song khi nhiều lượt đo chạy cùng lúc (người dùng chốt 14/12);
    # card nào rảnh quá `scaledown_window` thì tự tắt. Cùng một URL, request stateless nên chia
    # sang card nào cũng được.
    max_containers=4,
)
# Mỗi card nhắm khoảng 8 request cùng lúc (2 lượt `--workers 4`), quá thì autoscaler bật card mới
@modal.concurrent(max_inputs=32, target_inputs=8)
class Gpu:
    @modal.enter()
    def start(self) -> None:
        key = read_key()
        env = {**os.environ, "PYTHONPATH": "/root"}
        # LLM trước: vLLM đo VRAM còn trống lúc khởi động, bật reranker trước thì LLM thiếu chỗ
        self.llm = subprocess.Popen(llm_command(), env={**env, "VLLM_API_KEY": key})
        wait_ready(self.llm, LLM_PORT, key, STARTUP_TIMEOUT)
        self.rerank = subprocess.Popen(rerank_command(), env=env)
        wait_ready(self.rerank, RERANK_PORT, key, STARTUP_TIMEOUT)

    @modal.web_server(LLM_PORT, startup_timeout=STARTUP_TIMEOUT, label="lawrag-llm")
    def serve_llm(self) -> None:
        """Server đã bật trong `start`; Modal chỉ chuyển request tới cổng này."""

    @modal.web_server(RERANK_PORT, startup_timeout=STARTUP_TIMEOUT, label="lawrag-rerank")
    def serve_rerank(self) -> None:
        """Như `serve_llm`, cho reranker."""

    @modal.exit()
    def stop(self) -> None:
        # `start` hỏng giữa chừng thì có thể chưa có tiến trình reranker
        procs = [p for p in (getattr(self, "rerank", None), getattr(self, "llm", None)) if p]
        for proc in procs:
            proc.terminate()
        for proc in procs:
            proc.wait(timeout=30)
