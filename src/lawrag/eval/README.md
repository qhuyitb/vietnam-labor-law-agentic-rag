# `eval` — đo chất lượng

Bộ kiểm thử và các script đo. Độ đo tất định (Recall@k, trích dẫn, kết quả số) là bằng chứng
chính; LLM-as-judge chỉ bổ trợ. Mọi số liệu báo cáo đo trên bản self-host, `HITL_ENABLED=false`.

**Trạng thái:** đủ script, test offline với retriever giả và LLM giả. Chưa có bộ câu hỏi thật,
chưa chạy trên kho thật hay judge thật.

## Các module

| Module | Việc |
|---|---|
| `testset.py` | Schema câu hỏi (`Question`, `ExpectedRef`), đọc/ghi `questions.jsonl`, chia dev/test phân tầng theo nhóm (`make testset-check`, `make testset-split`). |
| `retrieval_eval.py` | Recall@k, MRR, nDCG@k của tầng truy xuất, ba cấu hình `semantic` / `sparse` / `hybrid` (`make eval-retrieval`). |
| `run_agent.py` | Chạy Agent trên một split theo một trong bảy cấu hình ablation, ghi `docs/results/run-<config>-<split>.jsonl` (`make run-agent`). Tự tắt HITL. |
| `citation_eval.py` | Độ đo tất định trên file run: precision/recall trích dẫn, phân bố 4 outcome, đúng outcome, đúng route, từ chối đúng (nhóm 4), kết quả số (nhóm 5), provenance@5 cho câu có `as_of`, độ trễ p50/p95, số lượt tool (`make eval-citation`). |
| `answer_eval.py` | LLM-as-judge Qwen3-32B: faithfulness, answer_relevancy, answer_correctness, thang 1–5 quy về 0–1 (`make eval-answer`). |
| `draft_questions.py` | Sinh câu hỏi nháp nhóm 1–2 theo khía cạnh bằng LLM, nhóm 2 ghép đoạn hướng dẫn qua quan hệ mã 9; lọc câu có tham chiếu nội bộ và câu mà đoạn nguồn không nằm trong top 40; ghi `questions.draft.jsonl` với `annotator=llm-draft` để người duyệt (`make draft-questions`). |

## Bộ kiểm thử

150–200 câu, 5 nhóm, lưu ở `data/testset/questions.jsonl`, mỗi dòng một `Question`:

| Nhóm | Nội dung | Đo cái gì |
|---|---|---|
| 1 | Tra cứu trực tiếp một điều khoản | truy xuất cơ bản |
| 2 | Nhiều bước: luật → nghị định / thông tư hướng dẫn | multi-hop |
| 3 | Hiệu lực và thời điểm áp dụng | lọc hiệu lực |
| 4 | Ngoài phạm vi hoặc không có căn cứ trong kho | khả năng từ chối |
| 5 | Tính toán theo công thức trong luật (khoảng 20 câu) | tool `calculate` |

Một dòng mẫu:

```json
{"id": "g1-001", "group": 1, "question": "Người lao động làm thêm giờ ban ngày được trả ít nhất bao nhiêu phần trăm?",
 "expected_refs": [{"doc_id": "139264", "article_number": "98", "clause_number": "1"}],
 "expected_answer": "Ít nhất 150% đơn giá tiền lương vào ngày thường.", "expected_outcome": "answered",
 "as_of": null,
 "snapshot_date": "2026-09-14", "annotator": "H", "split": "dev"}
```

Câu nhóm 3 hỏi về một thời điểm thì ghi `as_of` (ngày áp dụng, `YYYY-MM-DD`) và `expected_refs` là điều/khoản có hiệu lực vào ngày đó; `retrieval_eval` tìm với bộ lọc theo ngày và `citation_eval` tính provenance@5.

Ràng buộc schema kiểm tự động: nhóm 4 không được `expected_outcome=answered`; câu trả lời
được phải có ít nhất một `expected_ref`; nhóm 5 phải có `expected_value`; `id` không trùng.
`expected_refs` khớp theo `doc_id` + số Điều; ghi số Khoản khi câu hỏi nhắm đúng một Khoản, khi
đó chunk cả Điều vẫn tính trúng vì nó chứa Khoản.

Chia **dev khoảng 25% và test 75%**, phân tầng theo nhóm, seed cố định (42). Mọi ngưỡng (top_k,
RRF k, ngưỡng rerank, ngưỡng bỏ qua chấm) chỉ tinh chỉnh trên dev; báo cáo trên test, chạy một lần.

## Bảy cấu hình ablation (`run_agent.py`)

| Tên | Đề cương | Cách dựng |
|---|---|---|
| `no_rag` | (1) Qwen3-14B không RAG | LLM trả lời thẳng, không tool |
| `semantic` | (2) chỉ semantic | graph baseline, nhánh dense |
| `hybrid` | (3) hybrid + rerank một lần | graph baseline |
| `agentic` | (4) Agentic đầy đủ | graph đầy đủ |
| `no_critique` | (5) bỏ self-critique | `SELF_CRITIQUE_ENABLED=false` |
| `no_multihop` | (5) bỏ multi-hop | `MAX_ITERATIONS=1` |
| `no_calculate` | (6) bỏ calculate | tool `calculate` bị tắt |

## Cách chạy

```bash
make draft-questions DOC_IDS="139264" LIMIT=30       # (LLM) bản nháp nhóm 1–2 -> questions.draft.jsonl, người duyệt rồi ghép
make testset-check                                   # kiểm schema, số câu theo nhóm / split
make testset-split                                   # gán split rồi ghi lại questions.jsonl
make eval-retrieval CONFIG=hybrid SPLIT=dev          # Recall@k / MRR / nDCG

make run-agent CONFIG=agentic SPLIT=dev              # -> docs/results/run-agentic-dev.jsonl
make eval-citation RUN=docs/results/run-agentic-dev.jsonl
make eval-answer RUN=docs/results/run-agentic-dev.jsonl LIMIT=20   # kiểm judge trên 20 câu trước
```

Đủ sáu cấu hình trên test (chạy trên GPU, một lần):

```bash
for c in no_rag semantic hybrid agentic no_critique no_multihop no_calculate; do
  make run-agent CONFIG=$c SPLIT=test
  make eval-citation RUN=docs/results/run-$c-test.jsonl
done
```

`run-agent` cần LLM (`LLM_*` trong `.env`), kho đã `make index` + `make load-db`; `eval-answer`
cần `JUDGE_*` trỏ vào vLLM Qwen3-32B. Kết quả JSON/JSONL vào `docs/results/`, bảng Markdown in
ra màn hình để dán vào `docs/notes/retrieval-results.md` và báo cáo.

## Mô hình chấm điểm

LLM-as-judge là **Qwen3-32B AWQ tự host**, khác và lớn hơn Qwen3-14B của hệ thống, để giảm thiên
vị tự đánh giá. Không dùng API thương mại ở bất kỳ khâu nào. Vì judge cùng họ Qwen3, các độ đo
tất định là bằng chứng chính, judge chỉ bổ trợ. Ba prompt judge viết riêng theo tinh thần RAGAS
(deviations #12), thang 1–5; Context Precision/Recall đo tất định ở `retrieval_eval` và
`citation_eval`.

## Test

```bash
.venv/bin/pytest tests/eval -q
```

Chạy offline: độ đo kiểm trên dữ liệu dựng sẵn; `run_agent` chạy với LLM giả và retriever giả;
judge giả trả điểm viết sẵn.
