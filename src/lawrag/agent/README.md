# `agent` — điều phối bằng LangGraph

**Trạng thái: có client LLM, State và node `verify_citations`** (`llm.py`, `llm_check.py`, `state.py`, `nodes/verify_citations.py`). Các node và graph
thuộc GĐ 4 trong `TODO.md` (tuần 7–10), chưa cài đặt.

Một Agent duy nhất, lõi ReAct đặt bên trong một `StateGraph`. Cách kết hợp này giữ được sự linh
hoạt của ReAct khi chọn tool, đồng thời vẫn ràng buộc các bước kiểm soát bắt buộc theo hướng
Self-RAG và CRAG, thay vì phó mặc toàn bộ quyết định cho LLM.

## Module

| Module | Trạng thái | Việc |
|---|---|---|
| `llm.py` | có | `chat_model` (Qwen3-14B) và `judge_model` (Qwen3-32B) dựng `ChatOpenAI` với temperature, seed, max_tokens, timeout cố định từ `config.py`; `thinking_body` gói cách tắt thinking cho vLLM (`chat_template_kwargs.enable_thinking`) và OpenRouter (`reasoning.enabled`) theo `LLM_PROVIDER_KIND`; `invoke_structured` lấy đối tượng pydantic qua `json_schema`, JSON hỏng thì gửi lại câu hỏng kèm lỗi để mô hình sửa rồi mới ném `StructuredOutputError`. |
| `llm_check.py` | có | `make llm-check`: bốn phép thử (chat, thinking_off, structured, tool_call) lên endpoint trong `.env`: kiểm vLLM tự host mỗi lần bật pod, và kiểm provider dự phòng ngày demo. |
| `state.py` | có | `State` (TypedDict) của graph. Đoạn văn tách hai danh sách: `retrieved` cộng dồn mọi đoạn tool trả về, `context` là danh sách sau lọc hiệu lực và rerank. `tool_trace` (`ToolCallRecord`) và `tool_cache` cho ngân sách, phát hiện gọi trùng và hàng đợi leo thang; `truncated` đánh dấu vòng bị cắt; `missing_kind` cho expand_or_rewrite; `related_docs` cho nhánh không đủ căn cứ; `Citation` (có `verified`), `Critique`. Nhãn route dùng chung bộ giá trị với bộ kiểm thử (`retrieve`/`refuse`/`clarify`). `new_state()` dựng state ban đầu và ghi đè mọi trường riêng của câu hỏi (danh sách cộng dồn nhận `None` để reducer xóa), để câu sau trên cùng thread checkpointer không mang theo đoạn văn, trace hay kết quả của câu trước. |
| `nodes/verify_citations.py` | có | Node tất định, không dùng LLM. Giữ trích dẫn khi `passage_id` có trong `context`, `doc_id`, Điều, Khoản khớp đoạn (đoạn cấp Điều thì Khoản phải có trong nguyên văn), `quote` không rỗng và nằm trong nguyên văn (chuẩn hóa NFC, chữ thường, dấu nháy, khoảng trắng; `...` là chỗ lược, giữ thứ tự; quote dài cho lệch chữ nhưng mọi chỗ lệch không được chạm chữ số). Trích dẫn đúng lấy số hiệu, chuỗi trích dẫn, link từ ngữ cảnh; trích dẫn sai vào `rejected_citations` kèm `reject_reason`. "Điều N" nhắc trong câu trả lời mà không có trong ngữ cảnh chỉ cảnh báo. `route_after_verify` gửi về `generate` khi có trích dẫn bị loại hoặc câu trả lời không có trích dẫn nào và `regenerations` < 1; `generate` tăng `regenerations` mỗi lần sinh lại. |
| `nodes/retrieve.py` | có | Node `retrieve_once` (bản cơ sở): gọi `Retriever.candidates` một lần với câu độc lập hoặc câu gốc (`query_of`), ghi `retrieved`, một `ToolCallRecord` `search_legal` và cảnh báo khi không có đoạn hoặc có văn bản bị lọc hiệu lực. |
| `nodes/rerank.py` | có | Node `rerank` tất định: khử trùng `passage_id`, chấm bằng `deps.reranker` trên `rerank_text` với câu hỏi đã mở rộng viết tắt, giữ `rerank_keep` đoạn. Không có reranker thì giữ thứ tự RRF. |
| `nodes/finalize.py` | có | Node tất định, điểm hội tụ của mọi nhánh kết thúc (không nằm trong 11 node của đề cương). Ghi `outcome`: `answered` khi có ngữ cảnh, mô hình báo đủ căn cứ và còn trích dẫn đã kiểm; ngược lại `no_basis` với `NO_BASIS_NOTE`, câu nháp của mô hình, danh sách văn bản liên quan (`related_docs`) và `escalation_reason`. Không trả lời bằng kiến thức nội tại. |
| `run_baseline.py` | có | `make baseline-dev`: chạy graph bản cơ sở trên câu dev cần truy xuất (mặc định 10 câu; `ARGS="--verify --limit 0 --ids q1-01,q1-02 --no-checkpoint"`), in bảng outcome / trích dẫn giữ-loại / `gold_hit` / thời gian và ghi `docs/results/baseline/<split>-<giờ>.jsonl`. LLM tắt thì dừng ngay với mã 2. `gold_hit` chỉ để soát nhanh, độ đo chính thức thuộc `eval/`. |
| `nodes/` (còn lại) | chưa | 8 node còn lại, mỗi node một file. |
| `prompts/tool_selection.md` | có | Quy tắc chọn sáu tool truy xuất và sáu ví dụ few-shot từ tình huống lao động. Chưa được graph gọi; sẽ nối vào node ReAct khi triển khai graph. |
| `prompts/` (các prompt còn lại) | chưa | Prompt cho những node khác, đặt ngoài code, không viết inline trong node. |
| `graph.py` | một phần | `build_baseline_graph(deps, verify=, checkpointer=)` lắp graph bản cơ sở `retrieve_once → rerank → generate → [verify_citations ⇄ generate] → finalize`; nhánh "đạt" của `route_after_verify` ánh xạ sang `finalize`. `postgres_checkpointer` (PostgresSaver trên PostgreSQL của dự án), `langfuse_callbacks` / `flush_langfuse` (thiếu khóa thì chạy không trace), `run_question` chạy một câu hỏi trên một thread. Graph 11 node đầy đủ chưa có. |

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

## Cách chạy

```bash
make llm-check                                   # bốn phép thử lên endpoint trong .env
make llm-check ARGS="--out docs/notes/llm-check.json"   # ghi thêm kết quả JSON
.venv/bin/python -m lawrag.agent.llm_check --help
```

Đổi nơi chạy chỉ bằng `.env` (`LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_PROVIDER_KIND`),
xem `docs/huong-dan-chay.md` mục 5. Lệnh trả mã thoát 1 nếu có phép thử không đạt. Kết quả kiểm
vLLM tự host và provider dự phòng ghi vào `docs/notes/llm-setup.md`.

## Test

```bash
.venv/bin/pytest tests/agent -q
```

Test chạy offline bằng chat model giả (`ScriptedChat` trong `tests/agent/test_llm.py`), không
gọi mạng, nằm trong tập `make test` của CI. `tests/agent/test_state.py` dựng một `StateGraph` hai node
giả để kiểm reducer cộng dồn, ghép bản cập nhật từng phần và lưu checkpoint (`InMemorySaver`, cùng bộ
tuần tự hóa với PostgresSaver) giữ nguyên `Passage`, `ToolCallRecord`, `Citation`, `Critique`.
`tests/agent/test_verify_citations.py` kiểm từng loại trích dẫn sai (ngoài ngữ cảnh, sai văn bản, sai
Điều, sai Khoản, thiếu quote, quote không có), quote lệch chữ được chấp nhận nhưng lệch số thì không,
và luồng sinh lại đúng một lần.
