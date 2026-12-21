"""Modal app: judge Qwen3-32B-AWQ (vLLM) trên một card L40S 48 GB, chấm câu trả lời (deviation #79).

App riêng `lawrag-judge`, tách khỏi `lawrag-gpu` (LLM hệ thống + reranker trên A10): chấm điểm làm
sau khi đã có run, không cần hai thứ chạy cùng lúc, và mỗi app tắt độc lập. Lệnh vLLM ở
`modal_guard.judge_command`. Một URL:

    Judge.serve  https://<workspace>--lawrag-judge.modal.run  -> JUDGE_BASE_URL=<url>/v1

Khóa là `LLM_API_KEY` trong Modal Secret `lawrag-gpu` (cùng secret với `modal_gpu.py`), client gửi
nó qua `JUDGE_API_KEY`; `modal_guard.TokenGuard` trả 401 cho request không có header Bearer đúng.

Chọn L40S: rẻ nhất trong các card Modal chứa thoải mái 32B AWQ (~19 GB) cùng KV cache cho context
32k; A100-40GB đắt hơn mà ít VRAM hơn, A10/L4 24 GB không đủ chỗ cho KV cache.

Chi phí: container còn sống là tính tiền GPU. Không có request trong `scaledown_window` (5 phút) thì
Modal tắt container; request sau đó khởi động lại (vài phút, trọng số đã nằm trong Volume). Xong buổi
chấm thì `make judge-down` (`modal app stop lawrag-judge -y`).

Cách chạy (modal CLI, `modal token new` và secret `lawrag-gpu` làm một lần, xem
docs/huong-dan-chay.md mục 3.7.2):
    make judge-up       # = modal deploy deploy/modal_judge.py, rồi đánh thức container và in URL
    make judge-down     # = modal app stop lawrag-judge -y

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
from modal_guard import JUDGE_PORT, VLLM_IMAGE, judge_command, read_key, wait_ready  # noqa: E402

APP_NAME = "lawrag-judge"
SECRET_NAME = "lawrag-gpu"
MINUTES = 60
# Lần đầu tải khoảng 19 GB trọng số vào Volume; các lần sau chỉ nạp từ Volume
STARTUP_TIMEOUT = 30 * MINUTES

image = (
    modal.Image.from_registry(VLLM_IMAGE)
    .entrypoint([])
    .run_commands("ln -sf $(which python3) /usr/bin/python")
    .add_local_file(Path(__file__).resolve().parent / "modal_guard.py", "/root/modal_guard.py")
)

app = modal.App(APP_NAME)
# Dùng chung Volume với `modal_gpu.py`: mỗi mô hình một thư mục con trong cache Hugging Face
hf_cache = modal.Volume.from_name("lawrag-hf-cache", create_if_missing=True)
vllm_cache = modal.Volume.from_name("lawrag-vllm-cache", create_if_missing=True)


@app.cls(
    image=image,
    gpu="L40S",
    cpu=4.0,
    memory=32 * 1024,
    secrets=[modal.Secret.from_name(SECRET_NAME)],
    volumes={"/root/.cache/huggingface": hf_cache, "/root/.cache/vllm": vllm_cache},
    # Container rảnh 5 phút thì tắt; buổi chấm gửi request liên tục nên không cần giữ lâu hơn
    scaledown_window=5 * MINUTES,
    timeout=STARTUP_TIMEOUT,
    # Một card là đủ; chặn Modal tự bật thêm card L40S khi nhiều request dồn tới
    max_containers=1,
)
@modal.concurrent(max_inputs=16)
class Judge:
    @modal.enter()
    def start(self) -> None:
        key = read_key()
        env = {**os.environ, "PYTHONPATH": "/root", "VLLM_API_KEY": key}
        self.proc = subprocess.Popen(judge_command(), env=env)
        wait_ready(self.proc, JUDGE_PORT, key, STARTUP_TIMEOUT)

    @modal.web_server(JUDGE_PORT, startup_timeout=STARTUP_TIMEOUT, label="lawrag-judge")
    def serve(self) -> None:
        """Server đã bật trong `start`; Modal chỉ chuyển request tới cổng này."""

    @modal.exit()
    def stop(self) -> None:
        proc = getattr(self, "proc", None)
        if proc:
            proc.terminate()
            proc.wait(timeout=30)
