# `eval` — đo chất lượng

**Trạng thái: chưa cài đặt.** Bộ kiểm thử thuộc GĐ 2, các script đo thuộc GĐ 3 và GĐ 6.

## Bộ kiểm thử

150–200 câu, chia 5 nhóm, lưu ở `data/testset/questions.jsonl`. Người viết câu hỏi làm theo
[`docs/huong-dan-viet-cau-hoi.md`](../../../docs/huong-dan-viet-cau-hoi.md) (đợt 1: 50 câu, điền bảng theo
`data/testset/questions_template.csv`).


| Nhóm | Nội dung | Đo cái gì |
|---|---|---|
| 1 | Tra cứu trực tiếp một điều khoản | truy xuất cơ bản |
| 2 | Nhiều bước: luật → nghị định / thông tư hướng dẫn | multi-hop |
| 3 | Hiệu lực và thời điểm áp dụng | lọc hiệu lực |
| 4 | Ngoài phạm vi hoặc không có căn cứ trong kho | khả năng từ chối |
| 5 | Tính toán theo công thức trong luật (khoảng 20 câu) | tool `calculate` |

Chia **dev khoảng 25% và test 75%**. Mọi ngưỡng (top_k, trọng số RRF, ngưỡng rerank) chỉ được
tinh chỉnh trên dev; báo cáo kết quả trên test, chạy một lần.

## Sẽ gồm

| Module | Đo gì |
|---|---|
| `retrieval_eval.py` | Recall@k, MRR, nDCG@k so với điều/khoản đúng. |
| `answer_eval.py` | RAGAS (Faithfulness, Answer Relevancy, Context Precision/Recall) và Answer Correctness. |
| `citation_eval.py` | Precision/recall trích dẫn, phân bố 4 loại kết quả, tỷ lệ từ chối đúng, độ chính xác kết quả số; độ chính xác phân loại của node `route` so với nhãn route kỳ vọng, ma trận nhầm lẫn, tỷ lệ câu nhóm (2) được tách ≥ 2 câu con (đề cương 3.5). |

## Mô hình chấm điểm

LLM-as-judge là **Qwen3-32B AWQ tự host**, khác và lớn hơn Qwen3-14B của hệ thống, để giảm thiên
vị tự đánh giá. Không dùng API thương mại ở bất kỳ khâu nào.

Vì judge cùng họ Qwen3, các độ đo tất định (Recall@k, precision/recall trích dẫn, độ chính xác
kết quả số) là **bằng chứng chính**; LLM-as-judge chỉ bổ trợ.

## Sáu cấu hình so sánh

1. Qwen3-14B không RAG
2. RAG chỉ semantic search
3. RAG hybrid + rerank, truy xuất một lần (baseline)
4. Agentic RAG đầy đủ
5. Agentic RAG bỏ self-critique hoặc bỏ multi-hop
6. Agentic RAG bỏ tool `calculate`

Tất cả chạy trên **bản self-host**, cùng một mô hình, `HITL_ENABLED=false`.
