# `agent` — điều phối bằng LangGraph

**Trạng thái: có bản cơ sở chạy được (chưa chạy thật trên vLLM)**: client LLM, State, `AgentDeps`, graph
bản cơ sở (`retrieve_once → rerank → generate → [verify_citations ⇄ generate] → finalize`) và CLI
`run_baseline`. Trong 11 node của đề cương mới có 4 node: `filter_validity`, `rerank`, `generate`, `verify_citations`;
`retrieve_once`, `retrieve_queries` và `finalize` không thuộc 11 node (`intake` là bước gộp của contextualize, route, plan). Graph 11 node thuộc GĐ 4
trong `TODO.md` (tuần 7–10), chưa cài đặt.

Một Agent duy nhất, lõi ReAct đặt bên trong một `StateGraph`. Cách kết hợp này giữ được sự linh
hoạt của ReAct khi chọn tool, đồng thời vẫn ràng buộc các bước kiểm soát bắt buộc theo hướng
Self-RAG và CRAG, thay vì phó mặc toàn bộ quyết định cho LLM.

## Module

| Module | Trạng thái | Việc |
|---|---|---|
| `llm.py` | có | `chat_model` (Qwen3-14B) và `judge_model` (Qwen3-32B) dựng `ChatOpenAI` với temperature, seed, max_tokens, timeout cố định từ `config.py`; `thinking_body` gói cách tắt thinking cho vLLM (`chat_template_kwargs.enable_thinking`) và OpenRouter (`reasoning.enabled`) theo `LLM_PROVIDER_KIND`; `invoke_structured` lấy đối tượng pydantic qua `json_schema`, JSON hỏng thì gửi lại câu hỏng kèm lỗi để mô hình sửa rồi mới ném `StructuredOutputError`. |
| `llm_check.py` | có | `make llm-check`: bốn phép thử (chat, thinking_off, structured, tool_call) lên endpoint trong `.env`: kiểm vLLM tự host mỗi lần bật pod, và kiểm provider dự phòng ngày demo. |
| `langfuse_check.py` | có | `make langfuse-check`: gọi `auth_check()` với khóa trong `.env`, in host và OK/lỗi (không in khóa); mã thoát 0/1/2 = đúng / thiếu khóa / khóa sai hoặc không gọi được. Chạy trước buổi GPU để chắc trace lên Cloud. |
| `state.py` | có | `State` (TypedDict) của graph. Đoạn văn tách hai danh sách: `retrieved` cộng dồn mọi đoạn tool trả về, `context` là danh sách sau lọc hiệu lực và rerank. `tool_trace` (`ToolCallRecord`) và `tool_cache` cho ngân sách, phát hiện gọi trùng và hàng đợi leo thang; `truncated` đánh dấu vòng bị cắt; `missing_kind` cho expand_or_rewrite; `related_docs` cho nhánh không đủ căn cứ; `Citation` (có `verified`), `Critique`. Nhãn route dùng chung bộ giá trị với bộ kiểm thử (`retrieve`/`refuse`/`clarify`). `new_state()` dựng state ban đầu và ghi đè mọi trường riêng của câu hỏi (danh sách cộng dồn nhận `None` để reducer xóa), để câu sau trên cùng thread checkpointer không mang theo đoạn văn, trace hay kết quả của câu trước. `chat_history` là của cả phiên: `new_state(question)` không đặt khóa này (checkpoint của thread giữ lịch sử), chỉ ghi đè khi được truyền list; `finalize` nối lượt, giữ `MAX_HISTORY_TURNS` = 12 lượt cuối. `passage_query` (passage_id → chỉ số truy vấn đầu tiên tìm ra, 0 = câu độc lập) do `retrieve_queries` ghi. |
| `as_of.py` | có | `extract_as_of_detail(question)`: tách thời điểm áp dụng (`as_of`) từ câu hỏi bằng quy tắc tất định kèm độ chính xác (`day`/`month`/`year`), ưu tiên ngày đầy đủ > tháng/năm > năm; `extract_as_of` chỉ trả ngày. "năm yyyy" chỉ tính khi đứng đầu câu hoặc sau "vào/trong/tới/đến/từ" để không nhầm tên văn bản ("Bộ luật Lao động năm 2019"); ngày không hợp lệ bị bỏ qua; ngày không phải thời điểm áp dụng bị bỏ qua và xét ngày sau: ngay sau số hiệu văn bản, "ban hành", "ký" (ngày ban hành), "sinh" (ngày sinh), "vào làm", và "từ ..." mà phía sau có "đến nay"/"tới nay" (khoảng thời gian). Khi có node `intake` (LLM) thì dùng để kiểm chéo ngày LLM đọc ra; `has_excluded_cue` / `year_has_excluded_cue` cho `intake` dùng lại đúng dấu hiệu loại trừ (ký, sinh, ban hành, vào làm) khi xét một năm. |
| `nodes/verify_citations.py` | có | Node tất định, không dùng LLM. Giữ trích dẫn khi `passage_id` có trong `context`, `doc_id`, Điều, Khoản khớp đoạn (đoạn cấp Điều thì Khoản phải có trong nguyên văn), `quote` không rỗng và nằm trong nguyên văn (chuẩn hóa NFC, chữ thường, dấu nháy, khoảng trắng; `...` là chỗ lược, giữ thứ tự; quote dài cho lệch chữ nhưng mọi chỗ lệch không được chạm chữ số). Trích dẫn đúng lấy số hiệu, chuỗi trích dẫn, link từ ngữ cảnh; trích dẫn sai vào `rejected_citations` kèm `reject_reason`. "Điều N" nhắc trong câu trả lời mà không có trong ngữ cảnh chỉ cảnh báo. `route_after_verify` gửi về `generate` khi có trích dẫn bị loại hoặc câu trả lời không có trích dẫn nào và `regenerations` < 1; `generate` tăng `regenerations` mỗi lần sinh lại. |
| `nodes/retrieve.py` | có | Node `retrieve_queries` (graph agentic): truy xuất câu độc lập cùng từng câu hỏi con, gộp, khử trùng, tôn trọng `max_tool_calls_total` (hết ngân sách vẫn chạy câu độc lập), ghi `passage_query` để đo câu con có đóng góp vào ngữ cảnh không. Node `retrieve_once` (bản cơ sở): gọi `Retriever.candidates` một lần với câu độc lập hoặc câu gốc (`query_of`), ghi `retrieved`, một `ToolCallRecord` `search_legal` và cảnh báo khi không có đoạn hoặc có văn bản bị lọc hiệu lực. |
| `nodes/validity.py` | có | Node `filter_validity` tất định, ghi `validated`, `validity_notes`, `warnings`. Có `as_of`: giữ văn bản hiệu lực vào ngày đó (`valid_on`); văn bản bị thay thế (`superseded_by_doc_id`, nguồn không có ngày) thì bỏ nếu văn bản thay nó có trong ứng viên và đã có hiệu lực vào ngày hỏi, không thì giữ kèm ghi chú "đã bị thay thế nhưng không rõ ngày"; lọc xong rỗng thì giữ danh sách gốc kèm cảnh báo. Không `as_of`: dùng `filters.effective_status`, bỏ Điều đã chết, chưa có hiệu lực và văn bản bị thay thế, tìm văn bản thay thế (`superseded_by_doc_id` theo id, `repealed_by_doc_id` là số hiệu thì theo `doc_nums`; truy vấn là tên Điều, không có thì câu hỏi; tối đa 3 văn bản, 2 đoạn mỗi văn bản) và chèn ngay sau đoạn bị thay. Ghi chú cấp đoạn (`validity_notes`, khóa `doc_id` hoặc `doc_id:article_number`, nhiều ghi chú cùng khóa nối bằng "; "): mâu thuẫn nguồn (`validity_conflict`), nay đã hết hiệu lực, không rõ ngày hết hiệu lực, Điều về sau bị sửa đổi/bãi bỏ, đang bị đình chỉ. Cảnh báo cấp câu hỏi (`warnings`): rỗng sau lọc, văn bản thay thế, độ chính xác của `as_of`. Có `PROMPT_WARNING_PREFIXES`. Cảnh báo độ chính xác của `as_of` do node `intake` ghi. |
| `nodes/intake.py` | có | Node `intake`: một lượt LLM structured output (`IntakeResult`) làm contextualize + route + plan. Ghi `standalone_question`, `route_label` (`retrieve` / `refuse` / `clarify`), `refuse_kind` (`out_of_scope` / `chitchat`, thiếu thì `out_of_scope`), `route_reason`, `sub_questions` (làm sạch, bỏ trùng, tối đa 3), `clarify_question` (thiếu thì lời mặc định), `as_of`. `as_of` lấy từ regex trên câu hỏi trước; ngày chỉ có trong câu độc lập, hay ngày LLM điền (chỉ giữ năm), chỉ nhận khi năm đó có trong chữ người dùng gõ (câu hỏi + lượt user trong 6 lượt cuối) mà không phải năm của tên/số hiệu văn bản hay năm ký, năm sinh, năm vào làm; lệch nhau thì dùng regex và ghi cảnh báo. Prompt cắt mỗi lượt assistant còn 500 ký tự. Chỉ `StructuredOutputError` / `ValidationError` mới đi đường dự phòng (truy xuất câu gốc kèm cảnh báo); lỗi API của LLM và lỗi khác nổi lên. `route_after_intake`, `refusal_message`, `parse_refusals` (tiêu đề lạ trong `refuse.md` thì `ValueError`). |
| `prompts/intake.md`, `prompts/refuse.md` | có | Prompt của `intake` (system + user, few-shot lao động) và các lời trả cố định của nhánh refuse / clarify (không gọi LLM). |
| `nodes/rerank.py` | có | Node `rerank` tất định: khử trùng `passage_id` (đọc `retrieved` ở bản cơ sở, `validated` ở graph agentic qua tham số `source`), chấm bằng `deps.reranker` trên `rerank_text` với câu hỏi đã mở rộng viết tắt, giữ `rerank_keep` đoạn. Không có reranker thì giữ thứ tự RRF. |
| `nodes/generate.py` | có | Node LLM sinh câu trả lời bằng structured output (`GeneratedAnswer`: `answer`, `citations` gồm `passage_id` + `quote`, `has_basis`). `fit_context` cắt ngữ cảnh theo `GENERATE_CONTEXT_BUDGET_TOKENS` (mặc định 10.000, đếm bằng `deps.count_tokens`), `format_passage` ghi nhãn mỗi đoạn gồm loại văn bản, ngày ban hành (`Passage.issue_date`) và hiệu lực (`validity_label`); `as_of_block` thêm khối `THỜI ĐIỂM ÁP DỤNG: dd/mm/yyyy` vào prompt khi câu hỏi nêu thời điểm. Cảnh báo cấp câu hỏi của `filter_validity` / `intake` (`PROMPT_WARNING_PREFIXES`) và ghi chú `validity_notes` của những đoạn còn trong ngữ cảnh sau khi cắt token (khớp `doc_id` hoặc `doc_id:article_number`, không trùng, theo thứ tự đoạn) cũng được đưa vào prompt; ghi chú của đoạn đã bị rerank hoặc cắt bỏ thì không. Khi sinh lại (sau `verify_citations`) đưa lý do các trích dẫn bị loại vào prompt và tăng `regenerations`. Trích dẫn chưa kiểm thành `Citation` với `verified=False`. |
| `prompts/generate.md` | có | Prompt của `generate`: quy tắc trích dẫn, `has_basis`, cách đọc nhãn hiệu lực hai cấp (văn bản / Điều, kèm Khoản đã hết hiệu lực; quy tắc 4 chỉ cho dùng văn bản đã hết hiệu lực khi câu hỏi về quá khứ hoặc có `THỜI ĐIỂM ÁP DỤNG` trong quá khứ), nêu lại cảnh báo của bước truy xuất (văn bản được hỏi bị bộ lọc hiệu lực ẩn), quy tắc 7 (có `THỜI ĐIỂM ÁP DỤNG` thì trả lời theo văn bản có hiệu lực vào ngày đó, nêu rõ ngày), quy tắc 8 (hai đoạn xung đột: văn bản cấp cao hơn thắng, cùng cấp thì ban hành sau, nêu cả hai căn cứ), cấu trúc câu trả lời (kết luận, căn cứ, lưu ý); kèm ví dụ few-shot lao động. |
| `deps.py` | có | `AgentDeps` (settings, chat model, `Retriever`, reranker, bộ đếm token) dựng bằng `AgentDeps.from_settings`; `approx_tokens` (ước lượng theo ký tự) và `tokenizer_counter` (tokenizer thật, dùng khi có nhóm `models`). |
| `nodes/finalize.py` | có | Node tất định, điểm hội tụ của mọi nhánh kết thúc (không nằm trong 11 node của đề cương). Ghi `outcome`: `answered` khi có ngữ cảnh, mô hình báo đủ căn cứ và còn trích dẫn đã kiểm; ngược lại `no_basis` với `NO_BASIS_NOTE`, câu nháp của mô hình, danh sách văn bản liên quan (`related_docs`) và `escalation_reason`. Nhánh `route_label` `refuse` → `refused` (lời từ chối cố định từ `refusal_message`), `clarify` → `clarify` (câu hỏi lại). Mọi nhánh nối câu hỏi và `final_answer` vào `chat_history` (12 lượt cuối) để câu nối tiếp, kể cả câu trả lời cho câu hỏi lại, có ngữ cảnh. Không trả lời bằng kiến thức nội tại. |
| `run_baseline.py` | có | `make baseline-dev`: chạy graph bản cơ sở trên câu dev cần truy xuất (mặc định 10 câu; `ARGS="--verify --limit 0 --ids q1-01,q1-02 --no-checkpoint"`), in bảng outcome / trích dẫn giữ-loại / `gold_hit` / thời gian và ghi `docs/results/baseline/<split>-<giờ>.jsonl`. Timeout là lỗi của riêng câu đó (ghi vào `error`, chạy tiếp); chỉ lỗi kết nối LLM mới dừng ngay với mã 2. `gold_hit` chỉ để soát nhanh, độ đo chính thức thuộc `eval/`. Cờ `--graph agent` (hoặc `make agent-dev`) chạy graph agentic v0 với verify luôn bật, ghi `agent-<split>-<giờ>.jsonl`; mỗi dòng có thêm `as_of` và `validity_notes`. Graph agent chạy `--limit` câu truy xuất rồi thêm mọi câu kỳ vọng `refuse` của split (khớp `--ids` nếu có); dòng jsonl thêm `expected_route`, `route_label`, `refuse_kind`, `standalone_question`, `sub_questions`, mỗi đoạn `context` có `query_index` (0 = câu độc lập, ≥ 1 = câu con), và bảng in thêm `refused x/y`, `route đúng`, ma trận route kỳ vọng→thực tế, `nhóm 2 có ≥ 2 câu con`, `đoạn từ câu con trong ngữ cảnh: a/b`. `answered` / `gold_hit` chỉ đếm câu truy xuất. |
| `nodes/` (còn lại) | chưa | 4 node còn lại của đề cương (`agent_retrieve`, `grade_context`, `expand_or_rewrite`, `self_critique`), mỗi node một file. |
| `prompts/tool_selection.md` | có | Quy tắc chọn sáu tool truy xuất và sáu ví dụ few-shot từ tình huống lao động. Chưa được graph gọi; sẽ nối vào node ReAct khi triển khai graph. |
| `prompts/` (các prompt còn lại) | chưa | Prompt cho những node khác, đặt ngoài code, không viết inline trong node. |
| `graph.py` | một phần | `build_baseline_graph(deps, verify=, checkpointer=)` lắp graph bản cơ sở `retrieve_once → rerank → generate → [verify_citations ⇄ generate] → finalize`; nhánh "đạt" của `route_after_verify` ánh xạ sang `finalize`. `postgres_checkpointer` (PostgresSaver trên PostgreSQL của dự án), `langfuse_callbacks` / `flush_langfuse` (thiếu khóa thì chạy không trace), `run_question` chạy một câu hỏi trên một thread. `build_agent_graph(deps, checkpointer=)` lắp graph agentic `intake ─┬ refuse / clarify → finalize; retrieve → retrieve_queries → filter_validity → rerank → generate → verify_citations ⇄ generate → finalize` (verify luôn bật). Graph 11 node đầy đủ chưa có. |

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

Chạy bản cơ sở (cần vLLM đang bật và `make llm-check` đạt 4/4, PostgreSQL và Qdrant đã `make up`):

```bash
make baseline-dev                                  # 10 câu dev, không verify
make baseline-dev ARGS="--verify"                  # bật verify_citations + sinh lại tối đa 1 lần
make baseline-dev ARGS="--no-checkpoint"           # không dùng PostgreSQL checkpointer
make baseline-dev ARGS="--limit 0 --ids q1-01,q1-02"   # chọn câu theo id
make agent-dev                                     # graph agentic (intake + filter_validity), 10 câu truy xuất + mọi câu từ chối của split; ghi docs/results/baseline/agent-<split>-<giờ>.jsonl
.venv/bin/python -m lawrag.agent.run_baseline --help
```

Mặc định `PostgresSaver.setup()` tự tạo bảng checkpoint ở lần chạy đầu. Cấu hình so sánh số 3 chạy
với verify tắt; `--verify` chỉ để chạy thử (deviation #40). Không gọi được LLM thì dừng với mã 2.
`make agent-dev` khác bản cơ sở ở chỗ có `intake`, `retrieve_queries` và `filter_validity` (lọc hiệu lực theo ngày hỏi, lấy văn bản thay thế, cảnh báo xung đột) và verify luôn bật; so với `dev-20261022-141447.jsonl` để thấy tác dụng. Chi tiết đầu ra ở `docs/huong-dan-chay.md` mục 3.7.

## Test

```bash
.venv/bin/pytest tests/agent -q
```

Test chạy offline bằng chat model giả (`ScriptedChat` trong `tests/agent/fakes.py`), không
gọi mạng, nằm trong tập `make test` của CI. `tests/agent/test_state.py` dựng một `StateGraph` hai node
giả để kiểm reducer cộng dồn, ghép bản cập nhật từng phần và lưu checkpoint (`InMemorySaver`, cùng bộ
tuần tự hóa với PostgresSaver) giữ nguyên `Passage`, `ToolCallRecord`, `Citation`, `Critique`.
`tests/agent/test_verify_citations.py` kiểm từng loại trích dẫn sai (ngoài ngữ cảnh, sai văn bản, sai
Điều, sai Khoản, thiếu quote, quote không có), quote lệch chữ được chấp nhận nhưng lệch số thì không,
và luồng sinh lại đúng một lần.
`tests/agent/test_deps.py`, `test_generate.py`, `test_nodes_retrieve_rerank.py`, `test_finalize.py`,
`test_baseline_graph.py` và `test_run_baseline.py` kiểm bộ đếm token, node `generate` (cắt ngữ cảnh,
trích dẫn, sinh lại), node `retrieve_once` và `rerank`, hai kết quả `answered` / `no_basis`, graph bản
cơ sở có và không `verify`, và CLI `run_baseline` (chọn câu, jsonl, lỗi timeout từng câu); dùng
`tests/agent/fakes.py`.
`tests/agent/test_as_of.py` kiểm các dạng ngày (đầy đủ, tháng/năm, năm, ngày không hợp lệ, tên văn bản có năm, ngày ban hành / ngày sinh / ngày vào làm / "từ ... đến nay" không ra `as_of`, độ chính xác), `test_filter_validity.py` kiểm `filter_validity` (có và không `as_of`, văn bản thay thế theo id và theo số hiệu, chèn ngay sau đoạn bị thay, văn bản bị thay thế khi có `as_of`, `validity_notes` một ghi chú mỗi Điều, xung đột hiệu lực, cảnh báo độ chính xác của `as_of` do `intake` ghi) và `test_agent_graph.py` kiểm graph agentic từ đầu đến cuối (cả nhánh refuse, clarify, lượt trả lời sau câu hỏi lại trên cùng thread có lịch sử, refuse rồi truy xuất không rò nhãn, reranker nhận câu độc lập, JSON intake hỏng hai lần vẫn trả lời); `test_generate.py` kiểm nhãn đoạn, khối `THỜI ĐIỂM ÁP DỤNG` và việc chỉ ghi chú `validity_notes` của đoạn còn trong ngữ cảnh vào prompt, `test_run_baseline.py` kiểm cờ `--graph agent`.
