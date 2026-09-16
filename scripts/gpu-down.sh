#!/usr/bin/env bash
# Terminate pod đã tạo bằng gpu-up.sh (không stop/start: mỗi buổi một pod mới, xong là xóa).
# Cần RUNPOD_API_KEY. Mặc định terminate pod LLM; RUNPOD_JUDGE=1 để terminate pod judge.
# In thời gian đã thuê để đối chiếu hóa đơn.
set -euo pipefail

: "${RUNPOD_API_KEY:?thiếu RUNPOD_API_KEY}"
API="https://api.runpod.io/graphql?api_key=${RUNPOD_API_KEY}"
STATE_DIR="${RUNPOD_STATE_DIR:-.runpod}"
if [[ "${RUNPOD_JUDGE:-0}" == "1" ]]; then
  STATE_FILE="$STATE_DIR/judge.json"
else
  STATE_FILE="$STATE_DIR/llm.json"
fi

if [[ ! -f "$STATE_FILE" ]]; then
  echo "không có pod nào ghi ở $STATE_FILE" >&2
  exit 1
fi
POD_ID="$(jq -r .pod_id "$STATE_FILE")"
STARTED="$(jq -r .started_at "$STATE_FILE")"

QUERY="mutation { podTerminate(input: { podId: \"$POD_ID\" }) }"
curl -fsS -H 'content-type: application/json' "$API" \
  -d "$(jq -cn --arg q "$QUERY" '{query: $q}')" | jq .

rm -f "$STATE_FILE"
ELAPSED=$(( $(date +%s) - STARTED ))
printf 'đã terminate %s sau %d phút\n' "$POD_ID" $(( ELAPSED / 60 ))
