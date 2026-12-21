# `agent` — điều phối bằng LangGraph

**Trạng thái: graph agentic 12 node (11 bước của đề cương, #87), có test offline; graph agentic đầy đủ chạy thật lần đầu trên vLLM 23/10**:
client LLM, State, `AgentDeps`, graph bản cơ sở (cấu hình 3, chạy thật 22/10) và graph agentic
(cấu hình 4: `intake` gộp node 1–3, `agent_retrieve` ReAct, `filter_validity`, `rerank`,
`grade_context`, `expand_or_rewrite`, `generate`, `verify_citations`, `self_critique`), cùng các bước
ngoài 11 bước của đề cương: `finalize` (hội tụ nhánh kết thúc, #39), `ask_user` (HITL, #46), `record_escalation`
(hàng đợi leo thang, #47), `retrieve_once` (chỉ bản cơ sở). Những chỗ vòng lặp khác chữ đề cương ghi
ở deviation #44–#49, #52. Kết quả chạy thật 45 câu dev (Qwen3-14B-AWQ, GPU thuê, HITL tắt):
`docs/notes/retrieval-results.md` mục "Graph agentic chạy thật lần đầu", jsonl ở
`docs/results/baseline/agent-dev-20261023-160420.jsonl`.

Một Agent duy nhất, lõi ReAct đặt bên trong một `StateGraph`. Cách kết hợp này giữ được sự linh
hoạt của ReAct khi chọn tool, đồng thời vẫn ràng buộc các bước kiểm soát bắt buộc theo hướng
Self-RAG và CRAG, thay vì phó mặc toàn bộ quyết định cho LLM.

## Module

| Module | Trạng thái | Việc |
|---|---|---|
| `llm.py` | có | `chat_model` (Qwen3-14B) và `judge_model` (Qwen3-32B) dựng `ChatOpenAI` với temperature, seed, max_tokens, timeout cố định từ `config.py`; `thinking_body` gói cách tắt thinking cho vLLM (`chat_template_kwargs.enable_thinking`) và OpenRouter (`reasoning.enabled`) theo `LLM_PROVIDER_KIND`; `invoke_structured` lấy đối tượng pydantic qua `json_schema`, JSON hỏng thì gửi lại câu hỏng kèm lỗi để mô hình sửa rồi mới ném `StructuredOutputError`. |
| `llm_check.py` | có | `make llm-check`: bốn phép thử (chat, thinking_off, structured, tool_call) lên endpoint trong `.env`: kiểm vLLM tự host mỗi lần bật pod, và kiểm provider dự phòng ngày demo. |
| `langfuse_check.py` | có | `make langfuse-check`: gọi `auth_check()` với khóa trong `.env`, in host và OK/lỗi (không in khóa); mã thoát 0/1/2 = đúng / thiếu khóa / khóa sai hoặc không gọi được. Chạy trước buổi GPU để chắc trace lên Cloud. |
| `state.py` | có | `State` (TypedDict) của graph. Đoạn văn tách hai danh sách: `retrieved` cộng dồn mọi đoạn tool trả về, `context` là danh sách sau lọc hiệu lực và rerank. `tool_trace` (`ToolCallRecord`, gồm `passage_ids` các đoạn tool trả về) và `tool_cache` cho ngân sách, phát hiện gọi trùng và hàng đợi leo thang; `truncated` đánh dấu vòng bị cắt; `missing_kind` cho expand_or_rewrite; `related_docs` cho nhánh không đủ căn cứ; `Citation` (có `verified`), `Critique`. Nhãn route dùng chung bộ giá trị với bộ kiểm thử (`retrieve`/`refuse`/`clarify`). `new_state()` dựng state ban đầu và ghi đè mọi trường riêng của câu hỏi (danh sách cộng dồn nhận `None` để reducer xóa), để câu sau trên cùng thread checkpointer không mang theo đoạn văn, trace hay kết quả của câu trước. `chat_history` là của cả phiên: `new_state(question)` không đặt khóa này (checkpoint của thread giữ lịch sử), chỉ ghi đè khi được truyền list; `finalize` nối lượt, giữ `MAX_HISTORY_TURNS` = 12 lượt cuối. `passage_query` (passage_id → chỉ số truy vấn đầu tiên tìm ra, 0 = câu độc lập, ≥ 1 = câu con) do `agent_retrieve` ghi. Trường của vòng lặp: `retrieval_tasks` (việc cho lần chạy ReAct kế tiếp), `calculations` (`Calculation`), `missing_docs` (`MissingDoc`), `grade_feedback`, `grade_skipped`, `grade_log` (`GradeRecord` cho mọi lần chấm: vòng, kết quả, chỗ thiếu, câu hỏi lại, có bỏ qua LLM không, điểm rerank cao nhất, vòng có bị cắt không), `clarifications`, `critique_rounds`; `escalation_reason` là mã của bảng `escalations`. `session_context` cũng là của cả phiên như `chat_history` (`new_state` không ghi đè): tối đa `MAX_SESSION_CONTEXT` = 8 đoạn `context` của lượt trả lời có căn cứ gần nhất, để câu nối tiếp dùng lại. `is_followup` và `chitchat_reply` do `intake` ghi. |
| `as_of.py` | có | `extract_as_of_detail(question)`: tách thời điểm áp dụng (`as_of`) từ câu hỏi bằng quy tắc tất định kèm độ chính xác (`day`/`month`/`year`), ưu tiên ngày đầy đủ > tháng/năm > năm; `extract_as_of` chỉ trả ngày. "năm yyyy" chỉ tính khi đứng đầu câu hoặc sau "vào/trong/tới/đến/từ" để không nhầm tên văn bản ("Bộ luật Lao động năm 2019"); ngày không hợp lệ bị bỏ qua; ngày không phải thời điểm áp dụng bị bỏ qua và xét ngày sau: ngay sau số hiệu văn bản, "ban hành", "ký" (ngày ban hành), "sinh" (ngày sinh), "vào làm", và "từ ..." mà phía sau có "đến nay"/"tới nay" (khoảng thời gian). Khi có node `intake` (LLM) thì dùng để kiểm chéo ngày LLM đọc ra; `has_excluded_cue` / `year_has_excluded_cue` cho `intake` dùng lại đúng dấu hiệu loại trừ (ký, sinh, ban hành, vào làm) khi xét một năm. |
| `nodes/verify_citations.py` | có | Node tất định, không dùng LLM. Giữ trích dẫn khi `passage_id` có trong `context`, `doc_id`, Điều, Khoản khớp đoạn (đoạn cấp Điều thì Khoản phải có trong nguyên văn), `quote` không rỗng và nằm trong nguyên văn (`quote_match.quote_in_text`: chuẩn hóa NFC, chữ thường, dấu nháy, khoảng trắng; `...` là chỗ lược, giữ thứ tự; quote dài cho lệch chữ nhưng mọi chỗ lệch không được chạm chữ số). Trích dẫn đúng lấy số hiệu, chuỗi trích dẫn, link từ ngữ cảnh; trích dẫn sai vào `rejected_citations` kèm `reject_reason`. Quote không khớp thì `explain_quote_mismatch` nói rõ kiểu lỗi (lý do bắt đầu bằng `QUOTE_MISMATCH`): quote lấy từ dòng tiêu đề hay nhãn hiệu lực của đoạn, quote là phép tính (ngày, số hiệu và phân số viết liền của điều luật như "1/2 năm" không tính), quote nằm ở đoạn khác trong ngữ cảnh, hay chép sai; chép sai thì kèm câu gần nhất trong đoạn (`closest_line`, `difflib` tất định, từ tỉ lệ 0,6) để lượt sinh lại chép đúng. Phép tính của `calculate` dựa trên đoạn nào thì câu trả lời phải trích đúng văn bản và Điều đó; thiếu thì thêm một trích dẫn bị loại `CALC_UNCITED` để sinh lại, hết lượt thì cảnh báo riêng. Nhãn hiệu lực của đoạn trong prompt (`generate.validity_label`) theo `as_of` khi câu hỏi có thời điểm. "Điều N" nhắc trong câu trả lời mà không có trong ngữ cảnh chỉ cảnh báo. `route_after_verify` gửi về `generate` khi có trích dẫn bị loại hoặc câu trả lời không có trích dẫn nào và `regenerations` < 1; `generate` tăng `regenerations` mỗi lần sinh lại. Bảng trường hợp đạt mà câu trả lời không nêu con số kết quả (dung sai 0,5%) thì cũng sinh lại (deviation #78). |
| `quote_match.py` | có | So khớp quote với nguyên văn, dùng chung cho `verify_citations` và `calc_table` (module lá, hai bên nhập ở đầu file): `normalize_text` (NFC, chữ thường, dấu nháy, gạch, khoảng trắng), `quote_in_text` (`...` là chỗ lược, giữ thứ tự; phần từ 40 ký tự được lệch tới tỉ lệ 0,9 với một cửa sổ cùng độ dài trượt từng ký tự, cận trên `quick_ratio` tính dần khi trượt; mọi chỗ lệch không được chạm chữ số). |
| `nodes/retrieve.py` | có | Node `retrieve_once` (chỉ bản cơ sở; graph agentic dùng `agent_retrieve`): gọi `Retriever.candidates` một lần với câu độc lập hoặc câu gốc (`query_of`), ghi `retrieved`, một `ToolCallRecord` `search_legal` và cảnh báo khi không có đoạn hoặc có văn bản bị lọc hiệu lực. Có `as_of` thì bộ lọc là `validity="all"` kèm `as_of` (chỉ văn bản có hiệu lực vào ngày đó, deviation #61). `retrieve_semantic_once` là biến thể của cấu hình so sánh số 2: `Retriever.semantic_only` (chỉ dense, không sparse, giữ `RERANK_KEEP` đoạn theo cosine), ghi thẳng `retrieved` và `context` (không có node rerank), dấu vết tên `semantic_search`. |
| `nodes/answer_no_rag.py`, `prompts/answer_no_rag.md` | có | Cấu hình so sánh số 1 (Qwen3-14B không RAG), chỉ dùng để đo: một lượt LLM không ngữ cảnh, structured output `answer`, `citations` (mô hình tự nêu `doc_num`, `article`, `clause`), `has_basis`. Trích dẫn ghi vào `citations` với `passage_id` rỗng, `verified=false`, để `eval-citations` chấm trích dẫn sai/bịa khi không có kho. Node tự ghi `outcome`: `has_basis=false` hoặc JSON hỏng → `no_basis`, còn lại `answered`. Ví dụ few-shot lấy Điều 128 BLLĐ, không có trong nhãn testset. |
| `nodes/validity.py` | có | Node `filter_validity` tất định, ghi `validated`, `validity_notes`, `warnings`. Có `as_of`: giữ văn bản hiệu lực vào ngày đó (`valid_on` trên `eff_from` và `Passage.eff_end`: `eff_to` của nguồn, nguồn để trống thì `eff_to_inferred` suy từ văn bản thay trực tiếp); văn bản bị thay thế (`superseded_by_doc_id`) mà không có ngày nào thì bỏ nếu văn bản thay nó có trong ứng viên và đã có hiệu lực vào ngày hỏi, không thì giữ kèm ghi chú "đã bị thay thế nhưng không rõ ngày"; có ngày thì ghi chú "còn áp dụng vào ngày …, bị văn bản khác thay thế từ ngày …"; lọc xong rỗng thì giữ danh sách gốc kèm cảnh báo. Không `as_of`: dùng `filters.effective_status`, bỏ Điều đã chết, chưa có hiệu lực và văn bản bị thay thế, tìm văn bản thay thế (`superseded_by_doc_id` theo id, `repealed_by_doc_id` là số hiệu thì theo `doc_nums`; truy vấn là tên Điều, không có thì câu hỏi; tối đa 3 văn bản, 2 đoạn mỗi văn bản) và chèn ngay sau đoạn bị thay. Ghi chú cấp đoạn (`validity_notes`, khóa `doc_id` hoặc `doc_id:article_number`, nhiều ghi chú cùng khóa nối bằng "; "): mâu thuẫn nguồn (`validity_conflict`), nay đã hết hiệu lực, không rõ ngày hết hiệu lực, Điều về sau bị sửa đổi/bãi bỏ, đang bị đình chỉ. Cảnh báo cấp câu hỏi (`warnings`): rỗng sau lọc, văn bản thay thế, độ chính xác của `as_of`. Có `PROMPT_WARNING_PREFIXES`. Cảnh báo độ chính xác của `as_of` do node `intake` ghi. Văn bản quản trị viên đã ngừng sử dụng (`deps.disabled_doc_ids`, bảng `disabled_documents`; chỉ khi `settings.disabled_docs_enabled`, mặc định bật, `run_baseline` tắt) bị bỏ ở cả đầu vào (nhánh "lọc xong rỗng thì giữ danh sách gốc" không đưa lại được) lẫn đầu ra (đoạn của văn bản thay thế), kèm cảnh báo "bỏ qua văn bản đang ngừng sử dụng". |
| `nodes/intake.py` | có | Node `intake`: một lượt LLM structured output (`IntakeResult`) làm contextualize + route + plan. Ghi `standalone_question`, `route_label` (`retrieve` / `refuse` / `clarify`), `refuse_kind` (`out_of_scope` / `chitchat`, thiếu thì `out_of_scope`), `route_reason`, `sub_questions` (làm sạch, bỏ trùng, tối đa 3), `clarify_question` (thiếu thì lời mặc định), `as_of`, `is_followup` (câu nối tiếp cùng chủ đề lượt trước; chỉ true khi có lịch sử và nhánh không phải `refuse`), `chitchat_reply` (lời đáp tự nhiên của mô hình cho câu xã giao / hỏi về hệ thống, chỉ khi `refuse_kind` là `chitchat`). `as_of` lấy từ regex trên câu hỏi trước; ngày chỉ có trong câu độc lập, hay ngày LLM điền (chỉ giữ năm), chỉ nhận khi năm đó có trong chữ người dùng gõ (câu hỏi + lượt user trong 6 lượt cuối) mà không phải năm của tên/số hiệu văn bản hay năm ký, năm sinh, năm vào làm; lệch nhau thì dùng regex và ghi cảnh báo. Prompt cắt mỗi lượt assistant còn 500 ký tự. Chỉ `StructuredOutputError` / `ValidationError` mới đi đường dự phòng (truy xuất câu gốc kèm cảnh báo); lỗi API của LLM và lỗi khác nổi lên. `route_after_intake`, `refusal_message`, `parse_refusals` (tiêu đề lạ trong `refuse.md` thì `ValueError`). |
| `prompts/intake.md`, `prompts/refuse.md` | có | Prompt của `intake` (system + user, few-shot lao động) và các lời trả cố định của nhánh refuse / clarify (không gọi LLM). |
| `nodes/rerank.py` | có | Node `rerank` tất định: khử trùng `passage_id` (đọc `retrieved` ở bản cơ sở, `validated` ở graph agentic qua tham số `source`), chấm bằng `deps.reranker` trên `rerank_text` với câu hỏi đã mở rộng viết tắt, giữ `rerank_keep` đoạn. Không có reranker thì giữ thứ tự RRF. Đoạn chứa công thức của `calculate` luôn được giữ (thêm vào cuối). |
| `toolbox.py` | có | Bộ 8 tool cho ReAct: `TOOLS` (tên, mô tả, schema đầu vào, hàm), `tool_specs()` dạng OpenAI cho `bind_tools` (vLLM parser hermes), `parse_args` (tên lạ, tham số sai → `ValueError`; trước đó `repair_args` chuyển `filters.top_k` của tool tìm kiếm ra ngoài), `run_tool` (lỗi tool thành Observation báo lỗi), `observation` (JSON bỏ trường rỗng + tối đa 6 đoạn × 400 ký tự để 4 lượt vẫn dưới context 16k), `result_passages`, `cache_key`. |
| `nodes/agent_retrieve.py` | có | Node 4, ReAct bằng tool calling: mỗi việc (`retrieval_tasks`, không có thì từng câu con, không có câu con thì câu độc lập) một lần chạy; lượt LLM không gọi tool là xong. Ngân sách: `max_tool_calls_per_run` (chạm thì `truncated`), `max_tool_calls_total` (dừng mọi lần chạy còn lại, #44). Lượt trùng trả từ `tool_cache` (sống qua các vòng, không tốn ngân sách tổng) và dừng lần chạy ngay. `check_source` chỉ chạy sau `get_document` cùng `ref` không thấy văn bản (văn bản có mà Điều/Khoản không có thì không tính là không thấy); `exists_not_loaded` ghi `missing_docs`. `calculate` thành `calculations`. Có `as_of` thì tool tìm kiếm luôn `validity="all"`. Dừng sớm (#55): `max_unproductive_calls` (mặc định 2) lượt tool liền không đem về đoạn mới thì kết thúc lần chạy (`calculate`, `check_source`, `get_document_status`, `get_related_documents`, lượt sai tham số không tính); `get_document_status` và `get_related_documents` chạy tối đa `max_metadata_calls_per_run` (mặc định 2) lượt mỗi lần chạy, lượt vượt trả "bỏ qua" và tính là không có đoạn mới (#58). Mỗi lần chạy có khối `LỜI GỌI ĐÃ CHẠY` liệt kê tối đa 10 lời gọi của các lần chạy trước kèm tóm tắt kết quả (#58). `filters.doc_types` mô hình vẫn gửi thì `toolbox.repair_args` bỏ đi (#57). Mô hình không gọi tool nào thì tự chạy `search_legal`, cảnh báo kèm 300 ký tự đầu câu trả lời của mô hình và lý do khối `<tool_call>` trong phần chữ không đọc được (`text_tool_call_problem`); có gọi tool mà cả lượt node không đem về đoạn nào (và chưa biết văn bản thiếu) thì cũng tự chạy `search_legal` một lần (`_ensure_passages`); lời gọi viết thành chữ `<tool_call>{...}</tool_call>` thì đọc ra và chạy (`text_tool_calls`), kèm cảnh báo. Sau mỗi lượt `calculate` gắn lời nhắc của `calc_check` vào Observation. Vòng sau có gợi ý theo `missing_kind` và danh sách đoạn đã có. Lời gọi `search_legal`/`keyword_search` nhận `as_of` của câu hỏi (kèm `validity="all"` khi có), giá trị mô hình tự điền bị ghi đè (deviation #61). Lời gọi `calculate` có `passage_id` chưa truy xuất ở câu hỏi này (kể cả mã văn bản trơn) trả `LỖI` để mô hình gọi lại, không ghi vào `calculations`. Câu nối tiếp (`is_followup`) ở vòng đầu: nạp sẵn `session_context` của lượt trước vào `retrieved` (vẫn qua `filter_validity` với `as_of` mới và `rerank` với câu mới), prompt liệt kê các đoạn đó trong khối `ĐOẠN ĐÃ CÓ TỪ LƯỢT TRƯỚC`; đã nạp mà mô hình không gọi tool thì không tự chạy `search_legal` dự phòng. |
| `calc_table.py` | có | Bảng trường hợp cho câu tính toán (deviation #78, cờ `CALC_TABLE_ENABLED`): `needs_calc` (cờ bật, Agent đã gọi `calculate` hoặc câu có số liệu kèm "bao nhiêu"/"mấy"), `run_calc_table` (LLM chép quy tắc thành `CalcTable`: dữ kiện kèm quote từ câu hỏi, các trường hợp kèm quote nguyên văn, điều kiện, công thức; làm lại một lượt kèm lỗi), `check_table` (15 phép kiểm tất định, chọn một trường hợp khớp: nhiều trường hợp khớp phải cùng kết quả, tính bằng bộ đánh giá AST của `calculate`; phép kiểm 11–15 thêm sau buổi đo 18/11, deviation #83: ngưỡng trong `when` phải có trong luật, điều kiện có/không câu hỏi nêu rõ phải được dùng, hỏi phần tăng thêm thì công thức không được là tổng, bảng một trường hợp không được bỏ sót dòng công thức cùng văn bản trong ngữ cảnh, không tính từ đoạn có `validity_hint`). Trạng thái `verified` / `withheld` (không đưa con số) / `skipped` (giữ cách cũ). Prompt `prompts/calc_table.md`, ví dụ Điều 29 BLLĐ (chủ đề không có trong bộ kiểm thử). |
| `formula_cards.py`, `prompts/calc_facts.md` | có | Thẻ công thức (deviation #90, cờ `FORMULA_CARDS_ENABLED`, cần `CALC_TABLE_ENABLED`): `FormulaCard` (dữ kiện, trường hợp kèm `passage_id`, quote, `when`, công thức), `load_cards` đọc `data/formula_cards/*.yaml` (`FORMULA_CARDS_DIR`), `candidate_cards` (thẻ có Điều trùng một đoạn trong ngữ cảnh), `card_table` (thẻ + dữ kiện → `CalcTable`), `describe_cards` (danh sách thẻ cho prompt), `validate_card` và CLI `check`/`list` (`make formula-cards-check`: quote nguyên văn trong chunk, tên biến là dữ kiện, AST của `calculate`, tỷ lệ và hằng số có trong quote). Prompt `calc_facts.md`: mô hình chọn `card_id` (hoặc rỗng) và trích dữ kiện kèm quote từ câu hỏi. |
| `formula_scope.py` | có | Phạm vi thẻ công thức theo kho (deviation #90): tầng 1 = 6 luật chuyên ngành + văn bản nối về chúng bằng cạnh mã 3/9, trừ đối tượng đặc thù; ứng viên là Điều có dấu hiệu phép tính, ghi `data/formula_cards/coverage.csv` (nhãn A–E người gán giữ nguyên khi chạy lại), in độ phủ nhãn A. `make formula-scope` |
| `calc_check.py` | có | Soát lời gọi `calculate` (tất định): số trong câu hỏi mà biểu thức không dùng (`unused_question_numbers`, bỏ ngày tháng, số hiệu, số Điều), tỷ lệ trong biểu thức không có trong nguyên văn mọi đoạn đã truy xuất, không chỉ đoạn mang `passage_id` vì công thức hay gộp tỷ lệ nhiều Khoản (`rates_not_in_passage`, "một nửa"/"1/2" tính là 50%). Số in kiểu Việt Nam, không dạng khoa học. `calculation_notes` sinh dòng "LƯU Ý" cho Observation; chỉ nhắc, không chặn phép tính. |
| `nodes/grade_context.py` | có | Node 7: ba mức `correct` / `ambiguous` / `incorrect`; điểm rerank cao nhất ≥ `grade_skip_high` hoặc ≤ `grade_skip_low` thì không gọi LLM (`grade_skipped`), không có reranker hoặc vòng bị cắt thì luôn gọi LLM; mơ hồ vì thiếu chi tiết thì ghi `clarify_question`; JSON hỏng thì coi như đủ kèm cảnh báo. Mỗi lần chấm thêm một dòng `grade_log`. `route_after_grade`, `can_loop`. |
| `nodes/expand_or_rewrite.py` | có | Node 8: LLM chọn `missing_kind` (`cross_reference` → multi-hop, `phrasing` → viết lại truy vấn, `scope` → đổi chiến lược) và 1–3 `retrieval_tasks`; `incorrect` thì bỏ ngữ cảnh cũ; tăng `iteration`, xóa bản nháp của vòng trước. Gọi từ `grade_context` hoặc `self_critique` (câu trả lời thiếu ý). |
| `nodes/self_critique.py` | có | Node 11: `Critique` (grounded `full`/`partial`/`none`, `complete`, `feedback`); `has_basis=False` thì không gọi LLM. `route_after_critique`: đạt → finalize; chưa bám ngữ cảnh → generate (tối đa 1 lần, `critique_rounds`); thiếu ý → expand_or_rewrite nếu còn vòng. |
| `nodes/ask_user.py` | có | HITL (#46): hết vòng mà vẫn mơ hồ thì `interrupt({"type": "clarify", "question": ...})`; resume ghép chi tiết vào câu độc lập, đặt lại vòng và ngân sách tool, truy xuất lại. Một lần mỗi câu hỏi; `hitl_enabled=False` thì không dừng. Resume đặt lại `calc_table` (câu hỏi đã đổi). `route_after_ask_user`. |
| `nodes/escalation.py` | có | `record_escalation` (#47): sau `finalize`, ghi câu có `escalation_reason` vào bảng `escalations` kèm ngữ cảnh (cắt 1.000 ký tự mỗi đoạn) và `tool_trace`; không có `deps.escalation_engine` thì bỏ qua; ghi lỗi chỉ cảnh báo. |
| `prompts/agent_retrieve.md`, `grade_context.md`, `expand_or_rewrite.md`, `self_critique.md` | có | Prompt của bốn node mới (system + user, few-shot lao động). `agent_retrieve.md` là bản đổi tên từ `tool_selection.md`, thêm `check_source`, `calculate` (dựng công thức từ phần "Trong đó" khi nguồn mất công thức), multi-hop, ngân sách. |
| `nodes/generate.py` | có | Node LLM sinh câu trả lời bằng structured output (`GeneratedAnswer`: `answer`, `citations` gồm `passage_id` + `quote`, `has_basis`). `fit_context` cắt ngữ cảnh theo `GENERATE_CONTEXT_BUDGET_TOKENS` (mặc định 10.000, đếm bằng `deps.count_tokens`), `format_passage` ghi nhãn mỗi đoạn gồm loại văn bản, ngày ban hành (`Passage.issue_date`) và hiệu lực (`validity_label`); `as_of_block` thêm khối `THỜI ĐIỂM ÁP DỤNG: dd/mm/yyyy` vào prompt khi câu hỏi nêu thời điểm. Cảnh báo cấp câu hỏi của `filter_validity` / `intake` (`PROMPT_WARNING_PREFIXES`) và ghi chú `validity_notes` của những đoạn còn trong ngữ cảnh sau khi cắt token (khớp `doc_id` hoặc `doc_id:article_number`, không trùng, theo thứ tự đoạn) cũng được đưa vào prompt; ghi chú của đoạn đã bị rerank hoặc cắt bỏ thì không. Khi sinh lại (sau `verify_citations`) đưa lý do các trích dẫn bị loại vào prompt và tăng `regenerations`; sinh lại do `self_critique` thì đưa nhận xét của nó và tăng thêm `critique_rounds`. `calculations_block` đưa kết quả tool calculate vào prompt (khối KẾT QUẢ TÍNH, quy tắc 9 của prompt; tiêu đề khối đòi trích đoạn chứa công thức và mọi đoạn khác đã dùng, từ 13/12). Trích dẫn chưa kiểm thành `Citation` với `verified=False`. Structured output hỏng (`StructuredOutputError` / `ValidationError`) thì trả `has_basis=False` kèm cảnh báo, không ném lỗi. `fit_context` cắt đoạn dài hơn `GENERATE_PASSAGE_MAX_TOKENS` (dấu báo đã cắt) và bỏ qua đoạn không vừa rồi xét tiếp đoạn sau. Graph agent truyền `use_calc_table=True`: bật cờ `CALC_TABLE_ENABLED` thì câu cần tính đi bước bảng trường hợp (`calc_table.py`, deviation #78); đang chờ hỏi lại (nhánh B) mà bảng không đạt thì không sinh câu trả lời, `route_after_generate` đưa sang `ask_user`. Câu nối tiếp (`is_followup`) có thêm khối `LƯỢT HỘI THOẠI TRƯỚC` (`followup_history_block`: 2 lượt cuối, lượt assistant cắt còn 400 ký tự; tiêu đề khối tự ghi hướng dẫn nối mạch, không lặp lại phần đã trả lời, căn cứ vẫn chỉ lấy từ ngữ cảnh). Câu một lượt không có khối này. |
| `prompts/generate.md` | có | Prompt của `generate`: quy tắc trích dẫn, `has_basis`, cách đọc nhãn hiệu lực hai cấp (văn bản / Điều, kèm Khoản đã hết hiệu lực; quy tắc 4 chỉ cho dùng văn bản đã hết hiệu lực khi câu hỏi về quá khứ hoặc có `THỜI ĐIỂM ÁP DỤNG` trong quá khứ), nêu lại cảnh báo của bước truy xuất (văn bản được hỏi bị bộ lọc hiệu lực ẩn), quy tắc 7 (có `THỜI ĐIỂM ÁP DỤNG` thì trả lời theo văn bản có hiệu lực vào ngày đó, nêu rõ ngày), quy tắc 8 (hai đoạn xung đột: văn bản cấp cao hơn thắng, cùng cấp thì ban hành sau, nêu cả hai căn cứ), quy tắc 6 (kết luận ngắn trước, rồi căn cứ, rồi lưu ý; giữ nguyên chữ của bản đã đo, hướng dẫn nối mạch cho câu nối tiếp nằm trong chính khối `LƯỢT HỘI THOẠI TRƯỚC` của `generate.py`); `quote` chỉ lấy từ phần nguyên văn dưới dòng `[passage_id=...]`, không lấy nhãn trong ngoặc, dòng KẾT QUẢ TÍNH hay quote của ví dụ; ví dụ few-shot là Điều 22 BLLĐ (phụ lục hợp đồng), chủ đề không có trong bộ kiểm thử, để mô hình không chép quote ví dụ vào câu thật. Quy tắc 9 (có KẾT QUẢ TÍNH vẫn nêu và trích đoạn quy định cách xác định dữ kiện của phép tính, không chỉ đoạn công thức) và 11 (mỗi đoạn câu trả lời đã dùng có trích dẫn riêng, không trích đoạn không dùng) thêm 13/12: buổi đo 07/12 trên câu nhiều nhãn, agent trích đủ nhãn ít hơn bản cơ sở (20,0% so với 33,1%), chủ yếu ở câu có bảng trường hợp đạt (8/82 so với 30/82). Prompt dùng chung cho bản cơ sở nên số đo trước 13/12 của cả hai cấu hình phải đo lại. |
| `deps.py` | có | `AgentDeps` (settings, chat model, `Retriever`, reranker, bộ đếm token, `tools`: `ToolContext` cho 8 tool, `escalation_engine`) dựng bằng `AgentDeps.from_settings` (PostgreSQL cho tool tra cứu và hàng đợi, `GatewayClient` cho `check_source`); `approx_tokens` (ước lượng theo ký tự) và `tokenizer_counter` (tokenizer thật, dùng khi có nhóm `models`). `disabled_doc_ids` (mặc định không có văn bản nào; `from_settings` đọc bảng `disabled_documents` ở mỗi lần gọi bằng `load_disabled_doc_ids`, đọc lỗi thì coi như không có và log cảnh báo). |
| `nodes/finalize.py` | có | Node tất định, điểm hội tụ của mọi nhánh kết thúc (không nằm trong 11 node của đề cương). Ghi `outcome`: `answered` khi có ngữ cảnh, mô hình báo đủ căn cứ và còn trích dẫn đã kiểm (self_critique bám một phần / thiếu ý thì vẫn `answered`, cảnh báo vào `warnings`, #48); ngược lại `no_basis` với `NO_BASIS_NOTE`, câu nháp của mô hình, danh sách văn bản liên quan (`related_docs`), `escalation_reason` (`missing_document` khi có `missing_docs`, kèm văn bản còn thiếu và link vbpl.vn; còn lại `retrieval_miss`) và chi tiết lý do trong `warnings`. Mơ hồ sau vòng cuối khi HITL tắt → `clarify`. Nhánh `route_label` `refuse` → `refused` (ngoài phạm vi: lời từ chối cố định từ `refusal_message`; câu xã giao: `chitchat_reply`, rỗng, dài quá `MAX_CHITCHAT_CHARS` = 600 ký tự hay có nội dung quy định (số Điều/Khoản/Điểm, số hiệu văn bản, số tiền, tỷ lệ) thì quay về câu cố định, vì chữ này không qua bước kiểm trích dẫn nào), `clarify` → `clarify` (câu hỏi lại). `answered` có ngữ cảnh thì lưu `session_context` cho câu nối tiếp; nhánh khác giữ nguyên `session_context` cũ. Mọi nhánh nối câu hỏi và `final_answer` vào `chat_history` (12 lượt cuối) để câu nối tiếp, kể cả câu trả lời cho câu hỏi lại, có ngữ cảnh. Không trả lời bằng kiến thức nội tại. |
| `run_baseline.py` | có | `make baseline-dev`: chạy graph bản cơ sở trên câu dev cần truy xuất (mặc định 10 câu; `ARGS="--verify --limit 0 --ids q1-01,q1-02 --no-checkpoint"`), in bảng outcome / trích dẫn giữ-loại / `gold_hit` / thời gian và ghi `docs/results/baseline/<split>-<giờ>.jsonl`. Timeout là lỗi của riêng câu đó (ghi vào `error`, chạy tiếp); chỉ lỗi kết nối LLM mới dừng ngay với mã 2. `gold_hit` chỉ để soát nhanh, độ đo chính thức thuộc `eval/`. `--graph semantic` (cấu hình 2) và `--graph no-rag` (cấu hình 1, không kiểm index, không verify) chạy như bản cơ sở, ghi `semantic-<split>-<giờ>.jsonl`, `no-rag-<split>-<giờ>.jsonl`; `config.reranker_backend` rỗng vì hai cấu hình này không rerank. Cờ `--graph agent` (hoặc `make agent-dev`) chạy graph agentic v0 với verify luôn bật, ghi `agent-<split>-<giờ>.jsonl`; mỗi dòng có thêm `as_of` và `validity_notes`. Graph agent chạy `--limit` câu truy xuất rồi thêm mọi câu kỳ vọng `refuse` của split (khớp `--ids` nếu có); dòng jsonl thêm `expected_route`, `route_label`, `refuse_kind`, `standalone_question`, `sub_questions`, mỗi đoạn `context` có `query_index` (0 = câu độc lập, ≥ 1 = câu con), dòng có `grade_log`, `config.max_unproductive_calls` và `config.max_metadata_calls_per_run`. Mọi graph ghi `config.llm_temperature`, `llm_seed`, `llm_max_tokens` và `index_id` (Makefile truyền `INDEX_ID`), và bảng in thêm `refused x/y`, `route đúng`, ma trận route kỳ vọng→thực tế, `nhóm 2 có ≥ 2 câu con`, `đoạn từ câu con trong ngữ cảnh: a/b`, và số câu mô hình không gọi tool / đọc lời gọi từ phần chữ / dừng sớm. `answered` / `gold_hit` chỉ đếm câu truy xuất. Cờ `--hitl` (`make agent-hitl`) chạy bộ câu hỏi lại `questions_hitl.jsonl` với HITL bật: hệ thống hỏi lại (ở `intake` hay `ask_user`) thì tự trả lời bằng `tra_loi_bo_sung` một lần, dòng jsonl thêm `hitl` (`asked`, `stage`, `question`, `reply`); cần PostgreSQL. `--split all` chạy cả hai split. Lượt đo mặc định **bỏ qua** danh sách văn bản quản trị viên đã ngừng sử dụng (`disabled_docs_enabled=false`), để thao tác trên trang quản trị không lặng lẽ đổi số đo; cờ `--disabled-docs` bật lại, và `config` luôn ghi `disabled_docs_enabled` cùng `disabled_doc_ids` đã áp. Mỗi dòng có `timing` (bảng theo node của `NodeTimer`) và cuối bảng in "thời gian theo node": phần trăm, giây mỗi câu, phần của LLM, số lượt LLM và token ra mỗi câu; chỉ đọc số này ở lượt `--workers 1`. |
| `timing.py` | có | `NodeTimer`: callback LangChain gắn vào lượt chạy graph, cộng theo node số lần chạy, giây, số lượt LLM, giây LLM, token vào/ra (lượt LLM gán cho node theo metadata `langgraph_node`); không đổi graph, state hay câu trả lời. `aggregate` cộng nhiều câu. Dùng để biết thời gian nằm ở LLM hay ở tool/rerank trước khi tối ưu độ trễ. |
| `graph.py` | có | `build_baseline_graph(deps, verify=, checkpointer=)` lắp graph bản cơ sở `retrieve_once → rerank → generate → [verify_citations ⇄ generate] → finalize`; nhánh "đạt" của `route_after_verify` ánh xạ sang `finalize`; `retrieval="semantic"` thay `retrieve_once → rerank` bằng `retrieve_semantic_once` (cấu hình 2). `build_no_rag_graph(deps, checkpointer=)` là graph một node `answer_no_rag` (cấu hình 1). `postgres_checkpointer` (PostgresSaver trên PostgreSQL của dự án), `langfuse_callbacks` / `flush_langfuse` (thiếu khóa thì chạy không trace), `run_question` chạy một câu hỏi trên một thread. `build_agent_graph(deps, checkpointer=)` lắp graph agentic đầy đủ (sơ đồ ở docstring của module): `intake → agent_retrieve → filter_validity → rerank → grade_context → (expand_or_rewrite ↺ | ask_user | generate → verify_citations ⇄ generate → self_critique) → finalize → record_escalation`. `resume_question` chạy tiếp graph dừng ở `ask_user`; `run_config` là config chung của một lượt chạy (thread, callbacks, session Langfuse), API dùng lại cho `graph.stream`; `RECURSION_LIMIT` = 120 bước. Graph agent có thêm cạnh `generate → ask_user` (nhánh B của bảng trường hợp, deviation #78) khi bật CRAG. |

## 11 bước của đề cương (12 node trong graph, #87)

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
hiệu Agent đang lặp. Thêm luật dừng sớm (deviation #55): `MAX_UNPRODUCTIVE_CALLS` (mặc định 2) lượt
tool liền không đem về đoạn mới thì kết thúc lần chạy node 4; đặt 0 để tắt.

## Bốn loại kết quả đầu ra

`answered`, `clarify` (hỏi lại người dùng), `refused` (ngoài phạm vi), `no_basis` (không đủ căn
cứ). Ghi vào `state.outcome` và bảng `query_logs`, để bảng kết quả đánh giá tách được bốn loại.

Khi chạy đánh giá tự động phải tắt HITL bằng `HITL_ENABLED=false`, vì pipeline không trả lời được
`interrupt()`.

## Cấu hình ablation (deviation #62)

Bỏ từng thành phần của graph agent bằng cờ env, không sửa code giữa các lượt; mặc định bật hết.

| Cấu hình | Cờ | Bỏ gì |
|---|---|---|
| 5a bỏ CRAG | `CRAG_ENABLED=false` | node `grade_context`, `expand_or_rewrite`, `ask_user`: một vòng truy xuất rồi sinh; `self_critique` chỉ còn sinh lại hoặc kết thúc |
| 5b bỏ Self-RAG | `SELF_CRITIQUE_ENABLED=false` | node `self_critique`: kiểm trích dẫn đạt thì kết thúc |
| 5c bỏ Adaptive RAG | `ADAPTIVE_ENABLED=false` | nhãn route và câu con của `intake`: mọi câu truy xuất câu độc lập, không từ chối hay hỏi lại; `get_related_documents` vẫn giữ (thay bỏ multi-hop từ 13/12, deviation #62) |
| (cũ) bỏ multi-hop | `MULTIHOP_ENABLED=false` | tool `get_related_documents` và câu con của `intake`; giữ để tái lập số đo cũ, không còn trong bảng ablation |
| 6 bỏ calculate | `CALCULATE_ENABLED=false` | tool `calculate` (đo trên nhóm 5) |

Tool bị gỡ thì mất khỏi schema tool calling, và mục mô tả, ví dụ của nó bị bỏ khỏi prompt
`agent_retrieve` (`toolbox.strip_disabled_tools`); cấu hình đầy đủ giữ nguyên prompt. `run_baseline`
ghi cờ vào `config` của jsonl và gắn `no-adaptive`, `no-crag`, `no-selfrag`, `no-multihop`, `no-calculate` vào tên
file.

## Thinking ở `agent_retrieve` (deviation #60, hướng b)

`AGENT_RETRIEVE_THINKING=true` bật thinking mode của Qwen3 **chỉ** cho vòng ReAct của `agent_retrieve`,
nơi mô hình chọn tỷ lệ, nhánh điều luật và dựng biểu thức cho `calculate`. `AgentDeps.retrieve_llm`
là client riêng với trần token `LLM_THINKING_MAX_TOKENS` (mặc định 4096, vì khối `<think>` dài; prompt cộng trần không được vượt context 16k);
`intake` (đề cương: tắt thinking ở node phân loại) và các node ép JSON (`grade_context`,
`expand_or_rewrite`, `generate`, `self_critique`, dùng `json_schema` nên không có chỗ cho `<think>`)
vẫn dùng client chung tắt thinking. `run_baseline` ghi `agent_retrieve_thinking` vào `config` và gắn
`think-retrieve` vào tên file. `LLM_THINKING=true` (bật ở mọi node) giữ cho thí nghiệm cũ 30/10.

## Bảng trường hợp cho câu tính toán (deviation #78)

`CALC_TABLE_ENABLED=true` (mặc định tắt) thêm một bước trong node `generate`. Lý do: buổi đo 07/11,
Qwen3-14B đúng 9/25 câu tính toán của test, 9 câu sai vì chọn sai trường hợp hay tỷ lệ.

1. Mô hình chép quy tắc thành bảng: dữ kiện kèm quote từ câu hỏi; mọi trường hợp kèm quote nguyên văn,
   điều kiện `when` và công thức.
2. `calc_table.check_table` kiểm tất định rồi chọn một trường hợp khớp (nhiều trường hợp khớp mà
   cùng kết quả thì lấy trường hợp đầu, khác kết quả là lỗi).
3. Bộ giải tính bằng bộ đánh giá AST của `calculate`.

Kết quả theo trạng thái:
- Đạt (`verified`): khối KẾT QUẢ TÍNH chỉ còn phép tính của bảng, và `verify_citations` bắt sinh lại nếu
  câu trả lời không nêu con số đó.
- Không đạt sau một lượt làm lại (`withheld`): prompt dặn nêu công thức, căn cứ, không đưa con số.

Nhánh B: vòng cuối chấm "mơ hồ" và có câu hỏi lại, nếu là câu tính toán thì `route_after_grade` cho
sang `generate` trước; bảng không đạt thì `route_after_generate` vẫn đưa tới `ask_user`.

Ràng buộc:
- Tắt `CALCULATE_ENABLED` (cấu hình 6) thì bảng cũng tắt. Chỉ graph agent chạy bước bảng
  (`generate(..., use_calc_table=True)`); bản cơ sở (cấu hình 3) không đổi khi bật cờ.
- Quote của một trường hợp lấy được từ nhiều đoạn trong ngữ cảnh (phần "Trong đó" của nghị định và
  khoản luật gốc), ít nhất một quote nằm trong đoạn `passage_id`; phép tính trỏ id đoạn trích dẫn được.
- Điều kiện, đại lượng hỏi và nguồn của bảng cũng phải có căn cứ (phép kiểm 11–15, deviation #83): ngưỡng
  trong `when` lấy từ quote hay đoạn luật, không từ câu hỏi; điều kiện có/không câu hỏi nêu rõ phải
  được bảng dùng; câu đang hỏi phần tăng thêm thì công thức có tỷ lệ % không được tính tổng; bảng chỉ
  một trường hợp thì mọi dòng công thức `vế trái = vế phải` cùng văn bản trong ngữ cảnh phải được chép;
  đoạn có ghi chú cần kiểm hiệu lực không làm căn cứ cho con số.
- Dữ kiện không có quote (điều kiện câu hỏi không nêu, giá trị 0) chỉ dùng trong điều kiện, không dùng
  trong công thức: thiếu số liệu thì không ra con số.
- Dữ kiện có số trong câu hỏi phải được dùng (công thức của trường hợp được chọn hoặc điều kiện chọn
  trường hợp); hệ số thập phân viết thẳng trong quote ("0,4 tháng") không bị coi là tỷ lệ.
- `run_baseline` ghi `calc_table_enabled` vào `config`, gắn `calc-table` vào tên file, và ghi trường
  `calc_table` vào mỗi dòng.

### Thẻ công thức (deviation #90)

`FORMULA_CARDS_ENABLED=true` (mặc định tắt, nên code giữ đúng số đo 22/11) thêm một lượt trước bảng tự chép:

1. `candidate_cards`: thẻ có (doc_id, Điều) trùng một đoạn trong ngữ cảnh đã giữ. Không có thì đi bảng tự chép.
2. Prompt `calc_facts.md`: mô hình chọn một thẻ (hoặc báo không thẻ nào đúng) và trích dữ kiện kèm quote.
3. `card_table` dựng `CalcTable` từ thẻ, `check_table(..., card=...)` giữ phép kiểm dữ kiện, chọn trường hợp
   và kết quả, bỏ phép kiểm chép luật vì thẻ đã kiểm offline. Đoạn của trường hợp được chọn phải nằm
   trong ngữ cảnh để câu trả lời trích được.
4. Không đạt sau lượt làm lại, hay mô hình báo không thẻ nào đúng: đi bảng tự chép như trước, giữ
   `card_id`, `card_problems` để báo cáo.

`calc_table.source` là `card` hoặc `llm`. `run_baseline` ghi `formula_cards_enabled` vào `config` và gắn
`cards` vào tên file. Thẻ do Claude soạn (`drafted_by`), chưa có người duyệt (`reviewed_by` trống): xem
`data/formula_cards/README.md`.

## Chạy song song (`--workers`)

`run_baseline --workers N` chạy N câu cùng lúc để vLLM gộp lô, giảm tổng thời gian; `config.workers`
ghi lại N. Các câu tranh GPU nên độ trễ từng câu là độ trễ lúc tải: chỉ báo độ trễ p50/p95 từ lượt
`--workers 1` (mặc định). Độ đo chất lượng (trúng nhãn, số đúng, từ chối) không phụ thuộc N, trừ nhiễu
nhỏ do vLLM gộp lô (cùng mức nhiễu giữa hai lượt tuần tự).
Câu được nộp theo nhóm chạy lâu trước (`submit_order`: nhóm 5, 2, 3, 1, 4, theo độ trễ lượt test
18/11) để cuối lượt không còn vài câu dài chạy lẻ; jsonl ghi theo thứ tự xong, bảng in theo thứ tự câu hỏi.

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
make baseline-dev ARGS="--graph semantic"          # cấu hình 2: chỉ dense, không rerank -> semantic-<split>-<giờ>.jsonl
make baseline-dev ARGS="--graph no-rag"            # cấu hình 1: Qwen3-14B không ngữ cảnh -> no-rag-<split>-<giờ>.jsonl
make agent-dev                                     # graph agentic đầy đủ (HITL tắt), 10 câu truy xuất + mọi câu từ chối của split; ghi docs/results/baseline/agent-<split>-<giờ>.jsonl
.venv/bin/python -m lawrag.agent.run_baseline --help
```

Mặc định `PostgresSaver.setup()` tự tạo bảng checkpoint ở lần chạy đầu. Cấu hình so sánh số 3 chạy
với verify tắt; `--verify` chỉ để chạy thử (deviation #40). Không gọi được LLM thì dừng với mã 2.
`make agent-dev` chạy graph agentic đầy đủ với HITL tắt (đề cương: tắt khi đánh giá); so với `dev-20261022-141447.jsonl` để thấy tác dụng. Jsonl có thêm `retrieval_eval`, `grade_skipped`, `iteration`, `tool_call_count`, `truncated`, `tool_trace`, `critique`, `calculations`, `missing_docs`, `escalation_reason`; bảng in thêm lượt tool/câu (trung bình, p95, tối đa), số vòng, kết quả grade cuối, outcome và tool đã gọi. Lượt đo không ghi bảng `escalations` (kể cả khi có PostgreSQL), để câu testset không lẫn vào hàng đợi trên trang quản trị; `escalation_reason` nằm trong jsonl. Chi tiết đầu ra ở `docs/huong-dan-chay.md` mục 3.7.

HITL trong code (API ở GĐ 5 dùng đúng hai hàm này):

```python
state = run_question(graph, question, thread_id=tid)      # cần checkpointer
if "__interrupt__" in state:                               # dừng ở ask_user
    ask = state["__interrupt__"][0].value["question"]       # câu hỏi lại cho người dùng
    state = resume_question(graph, reply, thread_id=tid)    # reply: câu người dùng trả lời
```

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
`tests/agent/test_as_of.py` kiểm các dạng ngày (đầy đủ, tháng/năm, năm, ngày không hợp lệ, tên văn bản có năm, ngày ban hành / ngày sinh / ngày vào làm / "từ ... đến nay" không ra `as_of`, độ chính xác), `test_filter_validity.py` kiểm `filter_validity` (có và không `as_of`, văn bản thay thế theo id và theo số hiệu, chèn ngay sau đoạn bị thay, văn bản bị thay thế khi có `as_of`, `validity_notes` một ghi chú mỗi Điều, xung đột hiệu lực, cảnh báo độ chính xác của `as_of` do `intake` ghi) và `test_agent_graph.py` kiểm graph agentic từ đầu đến cuối (cả nhánh refuse, clarify, lượt trả lời sau câu hỏi lại trên cùng thread có lịch sử, refuse rồi truy xuất không rò nhãn, reranker nhận câu độc lập, JSON intake hỏng hai lần vẫn trả lời); `test_generate.py` kiểm nhãn đoạn, khối `THỜI ĐIỂM ÁP DỤNG` và việc chỉ ghi chú `validity_notes` của đoạn còn trong ngữ cảnh vào prompt, `test_run_baseline.py` kiểm cờ `--graph agent` (cả số liệu vòng lặp, p95). `test_agent_graph.py` còn kiểm vòng CRAG (bỏ ngữ cảnh không dùng được rồi tìm lại), mơ hồ hết vòng khi HITL tắt ra `clarify`, HITL dừng rồi resume, hết vòng không dùng được ra `no_basis` và ghi hàng đợi, self_critique sinh lại một lần / truy xuất thêm / trả lời kèm cảnh báo, bỏ qua LLM chấm ngữ cảnh khi điểm rerank cao. `test_agent_retrieve.py` kiểm ngân sách 4/12, cache lượt trùng, tham số sai, check_source có điều kiện, calculate, `as_of`, multi-hop Luật → Nghị định; `test_grade_context.py`, `test_expand_or_rewrite.py`, `test_self_critique.py`, `test_escalation.py` kiểm từng node và hàm route.
