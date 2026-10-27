# LLM: vLLM tự host và provider dự phòng ngày demo

Mọi khâu (dev, test, đánh giá, demo) gọi Qwen3-14B-AWQ tự host bằng vLLM trên GPU thuê
(deviation #38; đề cương mục 4.3, 4.5 còn ghi dev dùng host sẵn). Provider host sẵn chỉ là dự
phòng khẩn cấp ngày demo khi pod GPU lỗi (deviation #23). Code không đổi, chỉ đổi `.env`. File
này ghi bằng chứng mỗi endpoint dùng được cho Agent.

**Trạng thái:** chưa đăng ký provider dự phòng (việc của GĐ 6). Các ô "điền" chờ kết quả thật.

## Cách kiểm

Một endpoint đạt khi `make llm-check` ra `4/4 phép thử đạt`:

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

## Ứng viên (vLLM là đường chính, hai dòng provider chỉ cho dự phòng ngày demo)

| Provider | `LLM_BASE_URL` | `LLM_MODEL` | `LLM_PROVIDER_KIND` | Cờ tắt thinking |
|---|---|---|---|---|
| OpenRouter | `https://openrouter.ai/api/v1` | `qwen/qwen3-14b` | `openrouter` | `reasoning.enabled=false` |
| DeepInfra | `https://api.deepinfra.com/v1/openai` | `Qwen/Qwen3-14B` | `vllm` (nếu nhận `chat_template_kwargs`, `make llm-check` sẽ cho biết) | `chat_template_kwargs.enable_thinking=false` |
| vLLM tự host (dev, test, eval, demo) | `http://<ip-pod>:8000/v1` | `Qwen/Qwen3-14B-AWQ` | `vllm` | `chat_template_kwargs.enable_thinking=false` |

Model id và URL lấy theo tài liệu của từng provider, cần xác nhận lại khi đăng ký.

## Kết quả kiểm tra provider

| Provider | Ngày | chat | thinking_off | structured | tool_call | Độ trễ `chat` | Giá vào / ra (USD / 1M token) | Giới hạn rate |
|---|---|---|---|---|---|---|---|---|
| OpenRouter | | | | | | | | |
| DeepInfra | | | | | | | | |
| vLLM tự host (Vast.ai) | 2026-10-15 | PASS | PASS | PASS | PASS | 0.57 s | GPU thuê; chưa ghi nhận | Chưa ghi nhận |
| vLLM tự host (Vast.ai) | 2026-10-22 | PASS | PASS | PASS | PASS | 2.23 s | GPU thuê; chưa ghi nhận | Chưa ghi nhận |
| vLLM tự host (Vast.ai) | 2026-10-23 | PASS (3.77 s) | PASS (0.00 s) | PASS (2.89 s) | PASS (0.72 s) | 3.77 s | GPU thuê; chưa ghi nhận | Chưa ghi nhận |
| vLLM tự host (Vast.ai) | 2026-10-26 | PASS (1.61 s) | PASS (0.00 s) | PASS (1.90 s) | PASS (0.65 s) | 1.61 s | GPU thuê, 0,2410 USD/giờ; chưa ghi nhận | Chưa ghi nhận |

## Provider dự phòng ngày demo đã chọn

- Provider: chưa chọn

## Kết quả self-host trên Vast.ai

- Ngày 2026-10-15: `Qwen/Qwen3-14B-AWQ` chạy trên RTX 3090 24 GB; `make llm-check` đạt 4/4. Chat 0.57 s, structured 1.13 s, tool_call 0.55 s; cấu hình `--max-model-len 16384`, Hermes tool parser và prefix caching.
- Đây là endpoint chính cho mọi khâu (deviation #38); provider dự phòng ngày demo kiểm riêng ở GĐ 6. Lần chạy 15/10 không dùng `--out`, nên file JSON kết quả không được lưu; chi phí thuê GPU chưa ghi nhận.
- Ngày 2026-10-23 (buổi chạy thật GĐ 4, issue #78): máy thuê là image Vast chung, **không có sẵn vLLM**
  (khác với image `vllm/vllm-openai:v0.11.0` ở mục "Tìm máy" của `vllm-on-gpu.md`). Cài tay bằng `uv`
  vào `/root/venv`; lần đầu `vllm==0.11.0` kéo theo `transformers` mới nhất (bản 5.x) và vLLM sập lúc
  nạp tokenizer: `AttributeError: Qwen2Tokenizer has no attribute all_special_tokens_extended`. Ghim
  lại `transformers>=4.56,<5` thì chạy được. `make llm-check` qua tunnel đạt 4/4 (xem bảng trên). Chi
  tiết, số liệu chạy `make agent-dev` và chi phí buổi: `docs/notes/vllm-on-gpu.md` và
  `docs/notes/retrieval-results.md` mục "Graph agentic chạy thật lần đầu".
- Ngày 2026-10-25 (buổi đo A/B/C, issue #78): RTX 3090 24 GB trên Vast.ai, image chung, cài tay `vllm==0.11.0` và ghim
  `transformers>=4.56,<5` (4.57.6). LLM với `--gpu-memory-utilization 0.80`, cùng card có thêm reranker `vllm`
  (`0.08`). `make llm-check` qua tunnel đạt 4/4: chat 3,53 s (lần gọi đầu), thinking_off 0,00 s, structured 1,92 s,
  tool_call 0,59 s. vLLM tự áp tham số lấy mẫu của mô hình (`temperature 0,6, top_k 20, top_p 0,95`). Giá thuê theo
  giờ và chi phí thật: chờ Huy (Billing). Chi tiết và số liệu `agent-dev`: `docs/notes/vllm-on-gpu.md` và
  `docs/notes/retrieval-results.md`.
- `make langfuse-check` (2026-10-23, chạy sau buổi GPU): `OK: khóa Langfuse hợp lệ`, host
  `https://cloud.langfuse.com`, mã thoát 0. Tuy vậy lúc chạy `make agent-dev` 45 câu stderr vẫn in
  `Failed to export spans batch due to timeout, max retries or shutdown`: khóa đúng nên lỗi nằm ở
  đường gửi trace (mạng hoặc máy bận CPU vì rerank), chưa xác định. Việc cần làm ở buổi GPU tới:
  sau khi chạy mở Langfuse Cloud xem trace có lên theo session `agent-<giờ>` không; nếu không lên
  thì thử gửi trace khi máy rảnh hoặc tăng timeout của exporter.
- Ngày 2026-10-26 (buổi đo lại sau #99, #100, #104, issue #78): RTX 3090 24 GB trên Vast.ai (0,2410 USD/giờ), image
  `vastai/base-image:cuda-13.0.3-auto`, cài tay `vllm==0.11.0` và `transformers` 4.57.6. LLM với
  `--gpu-memory-utilization 0.80`, cùng card có thêm reranker `vllm` (`0.08`). `make llm-check` qua tunnel đạt 4/4:
  chat 1,61 s (lần gọi đầu), thinking_off 0,00 s, structured 1,90 s, tool_call 0,65 s. **Đính chính:** client gửi
  `temperature 0,1` và `seed 42` (đọc từ `chat_model(settings)._default_params`), nên dòng "temperature 0,6" ở mục
  25/10 phía trên chỉ là mặc định vLLM dùng khi client không gửi, không phải nhiệt độ thực tế (xem
  `retrieval-results.md`). Chi phí và số liệu từng bước: `docs/notes/vllm-on-gpu.md`.
- Ngày 2026-10-26 `make agent-dev` vẫn in `Failed to export spans batch due to timeout, max retries or shutdown`; lần
  này kèm `HTTPSConnectionPool(host='cloud.langfuse.com', port=443): Read timed out` (timeout đọc 2,8–4,2 s), nên
  nghiêng về mạng máy cá nhân chậm khi gửi trace. Không ảnh hưởng số đo (jsonl đủ câu). Chưa mở Langfuse Cloud xem
  trace có lên theo session không.
