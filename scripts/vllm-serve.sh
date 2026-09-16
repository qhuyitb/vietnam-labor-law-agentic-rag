#!/usr/bin/env bash
# Lệnh khởi động trong pod template RunPod (image vllm/vllm-openai, pin version khi tạo template).
# Trọng số và cache biên dịch nằm trên network volume /workspace để mỗi pod mới không tải lại.
#
# Mặc định phục vụ Qwen3-14B-AWQ (card 24 GB). VLLM_JUDGE=1 phục vụ Qwen3-32B-AWQ (card 48 GB).
# Bật tool calling (parser hermes), structured output theo JSON schema (mặc định của vLLM),
# context 16k. Thinking mode tắt ở phía client bằng chat_template_kwargs (agent/llm.py).
set -euo pipefail

export HF_HOME=/workspace/hf
export VLLM_CACHE_ROOT=/workspace/vllm-cache
export TORCHINDUCTOR_CACHE_DIR=/workspace/torch-inductor

if [[ "${VLLM_JUDGE:-0}" == "1" ]]; then
  MODEL="${VLLM_MODEL:-Qwen/Qwen3-32B-AWQ}"
  MAX_LEN="${VLLM_MAX_LEN:-16384}"
  UTIL="${VLLM_GPU_UTIL:-0.92}"
else
  MODEL="${VLLM_MODEL:-Qwen/Qwen3-14B-AWQ}"
  MAX_LEN="${VLLM_MAX_LEN:-16384}"
  UTIL="${VLLM_GPU_UTIL:-0.90}"
fi

exec python3 -m vllm.entrypoints.openai.api_server \
  --model "$MODEL" \
  --quantization awq_marlin \
  --dtype half \
  --max-model-len "$MAX_LEN" \
  --gpu-memory-utilization "$UTIL" \
  --enable-auto-tool-choice \
  --tool-call-parser hermes \
  --served-model-name "$MODEL" \
  --host 0.0.0.0 --port 8000 \
  --api-key "${VLLM_API_KEY:-EMPTY}"
