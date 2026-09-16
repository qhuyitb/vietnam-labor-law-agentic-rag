# `agent` — điều phối bằng LangGraph

**Trạng thái: đủ 11 node và graph, test offline với LLM giả** (GĐ 4 trong `TODO.md`). Chưa
chạy với Qwen3-14B thật (chưa có API key / vLLM), chưa nối Langfuse, chưa đo ngân sách trên dev.

Một Agent duy nhất, lõi ReAct đặt bên trong một `StateGraph`. Cách kết hợp này giữ được sự linh
hoạt của ReAct khi chọn tool, đồng thời vẫn ràng buộc các bước kiểm soát bắt buộc theo hướng
Self-RAG và CRAG, thay vì phó mặc toàn bộ quyết định cho LLM.

## Các module

| Module | Việc |
|---|---|
| `llm.py` | `make_llm` / `make_judge` dựng client OpenAI-compatible từ config; `thinking_kwargs` tắt thinking mode cho vLLM (`chat_template_kwargs`) và OpenRouter (`reasoning`); `structured` / `invoke_structured` lấy structured output theo pydantic schema, thử lại một lần khi JSON hỏng. |
| `state.py` | `State` (TypedDict): đầu vào, kết quả intake, `retrieved` / `context`, `tool_trace` / `tool_cache` / `tool_call_count` (reducer cộng dồn), mức chấm, bản nháp, `Citation`, `Critique`, `outcome`. |
| `deps.py` | `AgentDeps`: LLM, `ToolContext`, reranker, cấu hình, hàm ghi leo thang, ngưỡng bỏ qua chấm; `from_settings` dựng với mô hình thật. |
| `graph.py` | `build_graph` lắp 11 node, `build_baseline_graph` (cấu hình so sánh số 3), `run_question`. Nhận `checkpointer` để dùng HITL. |
| `nodes/intake.py` | Node 1–3 gộp: contextualize + route + plan trong một lượt LLM, `IntakeResult`; bốn nhãn `legal` / `out_of_scope` / `ambiguous` / `chitchat`; trích thời điểm áp dụng `as_of` (`parse_as_of`). |
| `nodes/retrieve.py` | Node 4 `agent_retrieve`: ReAct với `bind_tools`, ngân sách mỗi lần chạy và tổng, cache lời gọi trùng, một tool mỗi lượt. |
| `nodes/validity.py` | Node 5 `filter_validity` (tất định): hiệu lực hai cấp, loại điều chết, tự lấy quy định thay thế, thứ bậc văn bản + cảnh báo xung đột; có `as_of` thì lọc theo khoảng ngày hiệu lực và không tìm quy định thay thế. |
| `nodes/rerank.py` | Node 6 `rerank` (tất định): khử trùng, cross-encoder, giữ `rerank_keep`. |
| `nodes/grade.py` | Node 7 `grade_context`: bỏ qua LLM khi điểm rerank ≥ ngưỡng, không thì `Grade(level, missing_kind, reason)`. |
| `nodes/expand.py` | Node 8 `expand_or_rewrite`: tham chiếu chéo → gợi ý văn bản liên quan; diễn đạt → LLM viết lại; không dùng được → bỏ ngữ cảnh. |
| `nodes/generate.py` | Node 9 `generate`: structured output `Answer(answer, citations[ref, quote], no_basis)`, đổi [n] thành `chunk_id`. |
| `nodes/verify.py` | Node 10 `verify_citations` (tất định): chunk_id phải trong ngữ cảnh, quote khớp nguyên văn (bỏ dấu; quote dài được lệch ≤ 8%), Điều lạ thành cảnh báo; sinh lại tối đa một lần. |
| `nodes/critique.py` | Node 11 `self_critique`: `Critique(grounded, complete)`; chưa bám → sinh lại, thiếu ý → truy xuất thêm nếu còn vòng. |
| `nodes/finalize.py` | `refuse`, `chitchat` (câu xã giao: trả lời cố định, không leo thang), `clarify` (HITL bằng `interrupt()`), `finalize` (ghép câu trả lời, `outcome`, ghi leo thang). |
| `prompts/` | `intake`, `react`, `grade`, `rewrite`, `generate`, `critique`; few-shot tình huống lao động. |

## Đường đi

```
intake ─┬─ refuse | chitchat ───────────────────────────────────► END
        ├─ clarify (interrupt) ─► intake | retrieve | END
        └─ agent_retrieve ─► filter_validity ─► rerank ─► grade_context
                ▲                                           │ sufficient ─► generate
                │ expand_or_rewrite ◄── ambiguous/unusable, còn vòng      │
                │                        hết vòng: ambiguous → clarify    ▼
                │                                  unusable → finalize   verify_citations ─► self_critique ─► finalize ─► END
                │                                                          │ sai, còn lượt        │ thiếu ý, còn vòng
                └──────────────────────────────────────────────────────────┴──────────────────────┘
```

Node 1, 2, 3 là **một lượt gọi LLM**. Bốn bước bảo đảm độ tin cậy (filter_validity, rerank,
verify_citations là tất định; grade_context, self_critique là LLM) đều là node bắt buộc, không
phải tool. Hệ thống **cố ý không có nhánh** cho LLM trả lời bằng kiến thức nội tại: hết vòng
hoặc không có căn cứ thì `finalize` trả lời kèm cảnh báo và liệt kê văn bản liên quan.

## Ngân sách gọi tool

Ba mức lồng nhau, đọc từ `config.py`: `MAX_TOOL_CALLS_PER_RUN` (4) và `MAX_TOOL_CALLS_TOTAL` (12)
thi hành trong `agent_retrieve`; `MAX_ITERATIONS` (3) thi hành ở cạnh sau `grade_context`. Lời
gọi trùng (cùng tool, cùng tham số) trả từ cache và kết thúc vòng trong ngay. Chạm giới hạn thì
ngữ cảnh hiện có vẫn đi tiếp và câu trả lời có cảnh báo "vòng truy xuất bị cắt".

## Bốn loại kết quả đầu ra

`answered`, `clarify`, `refused`, `no_basis` trong `state.outcome`. `no_basis` gọi
`AgentDeps.escalate(...)` với lý do `missing_document` (nếu `check_source` báo văn bản tồn tại
nhưng chưa nạp) hoặc `retrieval_miss`; `api/` nối hàm này vào bảng `escalations`.

## HITL

`clarify` gọi `interrupt({"type": "clarify", "question": ...})`; graph phải compile với
checkpointer (`SqliteSaver` cho dev/demo). Resume bằng
`graph.invoke(Command(resume="<câu trả lời>"), config)`. Hỏi ở đầu (intake mơ hồ) thì chạy lại
intake; hỏi ở cuối (hết vòng vẫn mơ hồ) thì đưa chi tiết vào vòng truy xuất tiếp. Chỉ hỏi **một
lần**. Khi chạy đánh giá phải đặt `HITL_ENABLED=false`: nhánh hỏi lại kết thúc với
`outcome=clarify`.

## Cách chạy

```python
from langgraph.checkpoint.sqlite import SqliteSaver
from lawrag.agent.deps import AgentDeps
from lawrag.agent.graph import build_graph, run_question
from lawrag.config import get_settings

deps = AgentDeps.from_settings(get_settings())        # cần models, Qdrant đã index, PostgreSQL đã load-db
with SqliteSaver.from_conn_string("data/checkpoints.sqlite") as saver:
    graph = build_graph(deps, checkpointer=saver)
    state = run_question(graph, "Làm thêm giờ ngày lễ được trả bao nhiêu?", thread_id="demo")
print(state["outcome"], state["final_answer"])
```

Cấu hình ablation: `build_baseline_graph` (số 3), `SELF_CRITIQUE_ENABLED=false` (số 5),
`MAX_ITERATIONS=1` (bỏ multi-hop). Đường chạy bằng CLI / API sẽ có ở GĐ 5.

## Test

```bash
.venv/bin/pytest tests/agent -q
```

`tests/agent/fakes.py::FakeLLM` trả lần lượt câu trả lời viết sẵn (chuỗi JSON, đối tượng
pydantic, hoặc `AIMessage` có `tool_calls`) và ghi lại messages đã nhận. Tool chạy thật trên
retriever giả + SQLite của `tests/tools/conftest.py`. `test_graph.py` chạy cả graph end-to-end:
đường chính, từ chối, hỏi lại có và không HITL (interrupt + resume với `InMemorySaver`), vòng
ngoài mở rộng, hết vòng không có căn cứ, sinh lại khi trích dẫn sai, tắt self-critique, baseline.
