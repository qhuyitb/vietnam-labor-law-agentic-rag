# LLM cho môi trường dev: chọn provider và kết quả kiểm tra

Đề cương mục 4.3, 4.5: lúc dev gọi Qwen3-14B host sẵn qua API tương thích OpenAI, lúc đánh giá
và demo gọi vLLM tự host. Code không đổi, chỉ đổi `.env`. File này ghi trạng thái chọn provider host sẵn cho dev/dự phòng ngày demo và kết quả kiểm tra self-host riêng (deviation #23).

**Trạng thái:** provider host sẵn cho dev và dự phòng ngày demo chưa được chọn. OpenRouter và DeepInfra chưa được kiểm tra.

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

## Kết quả kiểm tra provider

| Provider | Ngày | chat | thinking_off | structured | tool_call | Độ trễ `chat` | Giá vào / ra (USD / 1M token) | Giới hạn rate |
|---|---|---|---|---|---|---|---|---|
| OpenRouter | | | | | | | | |
| DeepInfra | | | | | | | | |
| vLLM tự host (Vast.ai) | 2026-10-15 | PASS | PASS | PASS | PASS | 0.57 s | GPU thuê; chưa ghi nhận | Chưa ghi nhận |

## Provider đã chọn

- Provider: chưa chọn

## Kết quả self-host trên Vast.ai

- Ngày 2026-10-15: `Qwen/Qwen3-14B-AWQ` chạy trên RTX 3090 24 GB; `make llm-check` đạt 4/4. Chat 0.57 s, structured 1.13 s, tool_call 0.55 s; cấu hình `--max-model-len 16384`, Hermes tool parser và prefix caching.
- Kết quả self-host không chọn provider host sẵn cho dev/dự phòng. Lần chạy 15/10 không dùng `--out`, nên file JSON kết quả không được lưu; chi phí thuê GPU chưa ghi nhận.
