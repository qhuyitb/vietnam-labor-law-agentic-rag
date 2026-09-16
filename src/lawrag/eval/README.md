# `eval` — đo chất lượng

Bộ kiểm thử và các script đo. Độ đo tất định (Recall@k, trích dẫn, kết quả số) là bằng chứng
chính; LLM-as-judge chỉ bổ trợ. Mọi số liệu báo cáo đo trên bản self-host, `HITL_ENABLED=false`.

## Các module

| Module | Việc | Trạng thái |
|---|---|---|
| `testset.py` | Schema câu hỏi (`Question`, `ExpectedRef`), đọc/ghi `questions.jsonl`, chia dev/test phân tầng theo nhóm (`make testset-check`, `make testset-split`). | có |
| `retrieval_eval.py` | Recall@k, MRR, nDCG@k so với điều/khoản đúng, gộp theo nhóm; ba cấu hình `semantic` / `sparse` / `hybrid` (`make eval-retrieval`). | có, chưa chạy trên kho thật |
| `answer_eval.py` | RAGAS (Faithfulness, Answer Relevancy, Context Precision/Recall) và Answer Correctness với judge Qwen3-32B self-host. | chưa, GĐ 6 |
| `citation_eval.py` | Precision/recall trích dẫn, phân bố 4 loại kết quả, tỷ lệ từ chối đúng (nhóm 4), độ chính xác kết quả số (nhóm 5). | chưa, GĐ 6 |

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
 "snapshot_date": "2026-09-14", "annotator": "H", "split": "dev"}
```

Ràng buộc schema kiểm tự động: nhóm 4 không được `expected_outcome=answered`; câu trả lời
được phải có ít nhất một `expected_ref`; nhóm 5 phải có `expected_value`; `id` không trùng.
`expected_refs` khớp theo `doc_id` + số Điều; ghi số Khoản khi câu hỏi nhắm đúng một Khoản, khi
đó chunk cả Điều vẫn tính trúng vì nó chứa Khoản.

Chia **dev khoảng 25% và test 75%**, phân tầng theo nhóm, seed cố định (42), nên chia lại vẫn
ra đúng bộ đó. Mọi ngưỡng (top_k, RRF k, ngưỡng rerank) chỉ tinh chỉnh trên dev; báo cáo trên
test, chạy một lần.

## Cách chạy

```bash
make testset-check                       # kiểm schema, in số câu theo nhóm và theo split
make testset-split                       # gán split rồi ghi lại questions.jsonl
make eval-retrieval                      # hybrid trên dev
make eval-retrieval CONFIG=semantic      # hoặc sparse
make eval-retrieval CONFIG=hybrid SPLIT=test   # chỉ chạy một lần khi đã chốt tham số
```

Dạng đầy đủ:

```bash
.venv/bin/python -m lawrag.eval.testset split --dev-ratio 0.25 --seed 42
.venv/bin/python -m lawrag.eval.retrieval_eval --config hybrid --split dev --ks 1 3 5 10 --out-dir docs/results
```

`eval-retrieval` cần kho đã `make index` và nhóm phụ thuộc `models`. In bảng Markdown theo
nhóm ra màn hình để dán vào `docs/notes/retrieval-results.md`, và ghi chi tiết từng câu (top
chunk_id) vào `docs/results/retrieval-<config>-<split>.json` để phân tích lỗi.

## Mô hình chấm điểm

LLM-as-judge là **Qwen3-32B AWQ tự host**, khác và lớn hơn Qwen3-14B của hệ thống, để giảm thiên
vị tự đánh giá. Không dùng API thương mại ở bất kỳ khâu nào. Vì judge cùng họ Qwen3, các độ đo
tất định là bằng chứng chính, judge chỉ bổ trợ.

## Sáu cấu hình so sánh

1. Qwen3-14B không RAG
2. RAG chỉ semantic search (`retrieval_eval --config semantic`)
3. RAG hybrid + rerank, truy xuất một lần (`--config hybrid`, cũng là baseline graph)
4. Agentic RAG đầy đủ
5. Agentic RAG bỏ self-critique hoặc bỏ multi-hop
6. Agentic RAG bỏ tool `calculate`

## Test

```bash
.venv/bin/pytest tests/eval -q
```

Chạy offline: độ đo kiểm trên danh sách chunk dựng sẵn, luồng end-to-end chạy với retriever giả
của `tests/retrieval/fakes.py` trên Qdrant in-memory.
