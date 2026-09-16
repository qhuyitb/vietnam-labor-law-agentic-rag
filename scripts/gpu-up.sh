#!/usr/bin/env bash
# Thuê pod GPU trên RunPod theo buổi: tạo pod mới từ template + network volume, thử lần lượt
# 4090 -> 3090 -> A5000 -> L4, chờ vLLM trả lời rồi in endpoint. Terminate bằng gpu-down.sh.
#
# Cần: RUNPOD_API_KEY, RUNPOD_TEMPLATE_ID (template vLLM, xem scripts/vllm-serve.sh),
#      RUNPOD_VOLUME_ID (network volume 50 GB chứa trọng số và cache), jq, curl.
# Tùy chọn: RUNPOD_GPUS (danh sách ưu tiên), RUNPOD_JUDGE=1 để thuê card 48 GB cho judge Qwen3-32B.
#
#   scripts/gpu-up.sh                # in LLM_BASE_URL để dán vào .env
#   RUNPOD_JUDGE=1 scripts/gpu-up.sh # card 48 GB, in JUDGE_BASE_URL
set -euo pipefail

: "${RUNPOD_API_KEY:?thiếu RUNPOD_API_KEY}"
: "${RUNPOD_TEMPLATE_ID:?thiếu RUNPOD_TEMPLATE_ID}"
: "${RUNPOD_VOLUME_ID:?thiếu RUNPOD_VOLUME_ID}"

API="https://api.runpod.io/graphql?api_key=${RUNPOD_API_KEY}"
STATE_DIR="${RUNPOD_STATE_DIR:-.runpod}"
mkdir -p "$STATE_DIR"

if [[ "${RUNPOD_JUDGE:-0}" == "1" ]]; then
  GPUS="${RUNPOD_GPUS:-NVIDIA L40S,NVIDIA RTX A6000,NVIDIA A40}"
  NAME="lawrag-judge"
  STATE_FILE="$STATE_DIR/judge.json"
  ENV_NAME="JUDGE_BASE_URL"
else
  GPUS="${RUNPOD_GPUS:-NVIDIA GeForce RTX 4090,NVIDIA GeForce RTX 3090,NVIDIA RTX A5000,NVIDIA L4}"
  NAME="lawrag-llm"
  STATE_FILE="$STATE_DIR/llm.json"
  ENV_NAME="LLM_BASE_URL"
fi

if [[ -f "$STATE_FILE" ]]; then
  echo "đã có pod đang chạy theo $STATE_FILE; chạy scripts/gpu-down.sh trước" >&2
  exit 1
fi

gql() {
  curl -fsS -H 'content-type: application/json' "$API" -d "$(jq -cn --arg q "$1" '{query: $q}')"
}

POD_ID=""
IFS=',' read -ra GPU_LIST <<< "$GPUS"
for gpu in "${GPU_LIST[@]}"; do
  gpu="$(echo "$gpu" | sed 's/^ *//;s/ *$//')"
  echo "thử $gpu…"
  QUERY=$(cat <<EOF
mutation {
  podFindAndDeployOnDemand(input: {
    cloudType: COMMUNITY,
    gpuCount: 1,
    gpuTypeId: "$gpu",
    name: "$NAME",
    templateId: "$RUNPOD_TEMPLATE_ID",
    networkVolumeId: "$RUNPOD_VOLUME_ID",
    volumeMountPath: "/workspace",
    containerDiskInGb: 20,
    ports: "8000/http"
  }) { id costPerHr machine { gpuDisplayName } }
}
EOF
)
  RESP="$(gql "$QUERY" || true)"
  POD_ID="$(echo "$RESP" | jq -r '.data.podFindAndDeployOnDemand.id // empty')"
  if [[ -n "$POD_ID" ]]; then
    echo "$RESP" | jq '.data.podFindAndDeployOnDemand'
    break
  fi
  echo "  không có $gpu: $(echo "$RESP" | jq -r '.errors[0].message // "không rõ"')"
done

if [[ -z "$POD_ID" ]]; then
  echo "không thuê được card nào trong danh sách: $GPUS" >&2
  exit 2
fi

START=$(date +%s)
echo "{\"pod_id\": \"$POD_ID\", \"name\": \"$NAME\", \"started_at\": $START}" > "$STATE_FILE"
ENDPOINT="https://${POD_ID}-8000.proxy.runpod.net/v1"
echo "pod $POD_ID, chờ vLLM nạp mô hình (thường 3–6 phút lần đầu trên volume mới)…"

for _ in $(seq 1 120); do
  if curl -fsS --max-time 5 "${ENDPOINT}/models" >/dev/null 2>&1; then
    ELAPSED=$(( $(date +%s) - START ))
    echo "sẵn sàng sau ${ELAPSED}s"
    echo
    echo "${ENV_NAME}=${ENDPOINT}"
    echo "(dán vào .env; đo thời gian này vào docs/notes/gpu-setup.md)"
    exit 0
  fi
  sleep 10
done

echo "hết 20 phút mà endpoint chưa trả lời; xem log pod trên RunPod, hoặc gpu-down.sh rồi thử card khác" >&2
exit 3
