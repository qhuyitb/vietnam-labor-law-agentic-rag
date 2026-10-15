# LLM cho môi trường dev: chọn provider và kết quả kiểm tra

Đề cương mục 4.3, 4.5: lúc dev gọi Qwen3-14B host sẵn qua API tương thích OpenAI, lúc đánh giá
và demo gọi vLLM tự host. Code không đổi, chỉ đổi `.env`. File này ghi provider đã chọn và bằng
chứng nó dùng được cho Agent. Endpoint host sẵn cũng là dự phòng khẩn cấp ngày demo (deviation #23).

**Trạng thái:** self-host vLLM trên Vast.ai đã được kiểm tra ngày 2026-10-15; `make llm-check` đạt 4/4. OpenRouter và DeepInfra chưa được kiểm tra trong lần này.

## Cách chọn

Một provider đạt khi `make llm-check` ra `4/4 phép thử đạt`:

| Phép thử | Kiểm gì | Vì sao cần |
|---|---|---|
| `chat` | gọi được, có trả lời | tối thiểu |
| `thinking_off` | cờ tắt thinking có tác dụng, không còn khối `<think>` | node phân loại và structured output hỏng nếu còn suy luận |
| `structured` | trả đúng JSON theo schema qua `response_format` kiểu `json_schema` | node 1–3, 7, 9, 11 đều dùng structured output |
| `tool_call` | gọi đúng tool với đúng tham số | vòng ReAct của `agent_retrieve` |

Chạy:

```bash
# .env: LLM_BASE_URL, LLM_MODEL, LLM_API_KEY, LLM_PROVIDER_KIND
make llm-check ARGS="--out docs/notes/llm-check-<provider>.json"
```

## Ứng viên

| Provider | `LLM_BASE_URL` | `LLM_MODEL` | `LLM_PROVIDER_KIND` | Cờ tắt thinking |
|---|---|---|---|---|
| OpenRouter | `https://openrouter.ai/api/v1` | `qwen/qwen3-14b` | `openrouter` | `reasoning.enabled=false` |
| DeepInfra | `https://api.deepinfra.com/v1/openai` | `Qwen/Qwen3-14B` | `vllm` (nếu nhận `chat_template_kwargs`, `make llm-check` sẽ cho biết) | `chat_template_kwargs.enable_thinking=false` |
| vLLM tự host (eval, demo) | `http://<ip-pod>:8000/v1` | `Qwen/Qwen3-14B-AWQ` | `vllm` | `chat_template_kwargs.enable_thinking=false` |

Model id và URL lấy theo tài liệu của từng provider, cần xác nhận lại khi đăng ký.

## Kết quả (điền sau khi chạy)

| Provider | Ngày | chat | thinking_off | structured | tool_call | Độ trễ `chat` | Giá vào / ra (USD / 1M token) | Giới hạn rate |
|---|---|---|---|---|---|---|---|---|
| OpenRouter | | | | | | | | |
| DeepInfra | | | | | | | | |
| vLLM tự host (Vast.ai) | 2026-10-15 | PASS | PASS | PASS | PASS | 0.57 s | GPU thuê; chưa ghi nhận | Chưa ghi nhận |

## Provider đã chọn

- Provider: vLLM tự host trên Vast.ai
- Model id: `Qwen/Qwen3-14B-AWQ`
- Endpoint kiểm tra: `http://localhost:8080/v1` qua SSH tunnel tới GPU port 8000
- Cấu hình kiểm tra: RTX 3090 24 GB; `--max-model-len 16384`, Hermes tool parser, prefix caching
- Kết quả: `make llm-check` đạt 4/4; chat 0.57 s, thinking_off PASS, structured 1.13 s, tool_call 0.55 s
- Ghi chú: lần chạy không dùng `--out`, nên không tạo file JSON kết quả riêng. Chi phí thuê GPU chưa được ghi nhận.
