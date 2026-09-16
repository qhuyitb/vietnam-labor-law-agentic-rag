# `agent` — điều phối bằng LangGraph

**Trạng thái: đang cài đặt** (GĐ 4 trong `TODO.md`). Có `llm.py`; state, node, graph chưa có.

Một Agent duy nhất, lõi ReAct đặt bên trong một `StateGraph`. Cách kết hợp này giữ được sự linh
hoạt của ReAct khi chọn tool, đồng thời vẫn ràng buộc các bước kiểm soát bắt buộc theo hướng
Self-RAG và CRAG, thay vì phó mặc toàn bộ quyết định cho LLM.

## Các module

| Module | Việc | Trạng thái |
|---|---|---|
| `llm.py` | `make_llm` / `make_judge` dựng client OpenAI-compatible từ config; `thinking_kwargs` tắt thinking mode cho vLLM (`chat_template_kwargs`) và OpenRouter (`reasoning`); `structured` / `invoke_structured` lấy structured output theo pydantic schema, thử lại một lần khi JSON hỏng. | có, chưa gọi provider thật |
| `state.py` | `State` của graph. | chưa |
| `nodes/` | 11 node, mỗi node một file. | chưa |
| `prompts/` | Prompt để ngoài code, không viết inline trong node. | chưa |
| `graph.py` | Lắp các node thành `StateGraph`, compile kèm checkpointer. | chưa |

## Một mô hình, hai nơi chạy

`make_llm(settings)` đọc `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_PROVIDER_KIND`; đổi
giữa provider (dev) và vLLM tự host (eval/demo) chỉ là đổi `.env`. Thinking mode mặc định **tắt**
vì phần `<think>` của Qwen3 làm hỏng JSON của structured output; node nào cần suy luận dài thì
gọi `make_llm(settings, thinking=True)` riêng. Temperature, seed, max_tokens, timeout lấy từ
config, node không tự đặt.

Test dùng `tests/agent/fakes.py::FakeLLM`: trả lần lượt câu trả lời viết sẵn (chuỗi JSON, đối
tượng pydantic, hoặc `AIMessage` có `tool_calls`), ghi lại messages đã nhận.

## Test

```bash
.venv/bin/pytest tests/agent -q
```

## 11 node

| # | Node | Loại | Việc |
|---|---|---|---|
| 1 | `contextualize` | LLM | Viết lại câu hỏi nối tiếp thành câu độc lập. |
| 2 | `route` | LLM | Phân loại: ngoài phạm vi / mơ hồ / câu hỏi pháp lý. |
| 3 | `plan` | LLM | Tách tối đa 3 câu hỏi con. |
| 4 | `agent_retrieve` | ReAct | Suy luận, chọn tool, gọi tool. Tối đa 4 lượt mỗi lần chạy. |
| 5 | `filter_validity` | tất định | Lọc và gắn nhãn hiệu lực hai cấp, tự lấy văn bản thay thế. |
| 6 | `rerank` | tất định | RRF, khử trùng lặp, chấm lại bằng cross-encoder. |
| 7 | `grade_context` | LLM | Chấm ngữ cảnh ba mức. Bỏ qua khi điểm rerank đủ cao. |
| 8 | `expand_or_rewrite` | LLM | Thiếu do tham chiếu chéo thì đi multi-hop; thiếu do diễn đạt thì viết lại truy vấn. |
| 9 | `generate` | LLM | Sinh câu trả lời kèm trích dẫn, structured output. |
| 10 | `verify_citations` | tất định | Đối chiếu từng trích dẫn với ngữ cảnh. Không dùng LLM. |
| 11 | `self_critique` | LLM | Chấm mức bám ngữ cảnh và đầy đủ. |

Node 1, 2, 3 được gộp thành **một lượt gọi LLM** trả structured output, giữ nguyên ba bước về mặt
logic nhưng cắt hai lượt gọi khỏi đường đi của mọi câu hỏi.

Hệ thống **cố ý không có nhánh** cho LLM trả lời câu hỏi pháp lý bằng kiến thức nội tại.

## Ngân sách gọi tool

Ba mức lồng nhau, đọc từ `config.py`: 4 lượt tool mỗi lần chạy node 4, 3 vòng truy xuất ở vòng
ngoài, 12 lượt tool cho toàn bộ một câu hỏi. Hai lượt gọi trùng nhau được trả từ cache và là dấu
hiệu Agent đang lặp.

## Bốn loại kết quả đầu ra

`answered`, `clarify` (hỏi lại người dùng), `refused` (ngoài phạm vi), `no_basis` (không đủ căn
cứ). Ghi vào `state.outcome` và bảng `query_logs`, để bảng kết quả đánh giá tách được bốn loại.

Khi chạy đánh giá tự động phải tắt HITL bằng `HITL_ENABLED=false`, vì pipeline không trả lời được
`interrupt()`.
