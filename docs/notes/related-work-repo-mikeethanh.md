# Đối chiếu với repo mikeethanh/Vietnamese-Legal-Chatbot-RAG-System

Ngày xem: 2026-09-16. Repo: https://github.com/mikeethanh/Vietnamese-Legal-Chatbot-RAG-System
(20 sao, cập nhật 07/2026, ngôn ngữ chính Jupyter Notebook). Đọc README, `backend/src/*`,
`docs/backend/*`, `embed_serving/`, `monitoring/`, `llm_finetuning_serving/README.md`, `tests/`.

## Họ làm gì

| Khâu | Cách họ làm |
|---|---|
| Dữ liệu | Corpus hỏi–đáp pháp luật tải từ Hugging Face (`law_vi.jsonl`, `train_qa_format.jsonl`), mỗi bản ghi là `question` + `context`. Không crawl văn bản gốc, không có số hiệu / Điều / hiệu lực. |
| Chunk | `SemanticSplitterNodeParser` (LlamaIndex) cắt theo độ giống embedding giữa câu, dự phòng `TokenTextSplitter` 512; BM25 dùng `SentenceSplitter` 2048. |
| Embedding | BGE-M3 fine-tune riêng, phục vụ bằng Flask (`/embed`, `/similarity`) trên CPU. |
| Truy xuất | Vector (Qdrant, dense) + BM25 (`llama_index.retrievers.bm25`, in-memory, dựng lúc khởi động) → gộp bằng `hybrid_score` tự đặt (không RRF). |
| Viết lại truy vấn | Bảng đồng nghĩa pháp lý cứng (`expand_legal_query`) + LLM sinh 3 biến thể (`rewrite_query_to_multi_queries`), truy xuất cho từng biến thể rồi khử trùng. |
| Rerank | Cohere `rerank-multilingual-v3.0` (API thương mại). |
| Định tuyến | LLM chọn 1 trong 4 route: `legal_rag`, `agent_tools`, `web_search`, `general_chat`. |
| Agent | `ReActAgent` của LlamaIndex, LLM `gpt-4o-mini`; 8 tool: 5 tool tính toán viết cứng (phạt hợp đồng, tuổi pháp lý, thừa kế, tên doanh nghiệp, thời hiệu) + Google search + Tavily search + Tavily Q&A. |
| Sinh | LLM tự fine-tune (Llama-3.1-8B LoRA/Unsloth, ~100k mẫu) trên GPU droplet; **fallback về OpenAI** khi lỗi. |
| Vận hành | FastAPI + Celery + Redis/Valkey (hàng đợi và cache phiên), Streamlit, Prometheus + Grafana + alert, CI nhiều tầng (mypy, bandit, trivy, locust). |
| Đánh giá | ROUGE / BLEU / perplexity cho mô hình fine-tune; không có bộ đo truy xuất hay trích dẫn. |

## Khác biệt bản chất với đồ án này

- Kho của họ là **cặp hỏi–đáp**, không phải văn bản luật: không có `doc_id`, số Điều, hiệu lực,
  quan hệ văn bản. Vì thế họ không thể làm `verify_citations`, `filter_validity`,
  `get_related_documents`, và câu trả lời không trích dẫn được tới nguyên văn.
- Tool tính toán của họ là **hàm viết cứng theo điều luật** (số 12%, tuổi 18, Điều 651...): đổi
  luật là sửa code, và số liệu nằm trong code chứ không lấy từ kho. Đồ án này cố ý ngược lại:
  `calculate` chỉ tính, công thức lấy từ điều luật đã truy xuất, trả kèm `doc_id`.
- Họ dùng **web search** (Google, Tavily) và **API thương mại** (OpenAI, Cohere), có fallback
  OpenAI khi LLM tự host lỗi. Đề cương của mình cấm cả hai và chỉ cho `check_source` hỏi vbpl.vn
  xem văn bản có tồn tại không.
- Bảo đảm độ tin cậy của họ nằm trong prompt ("chỉ dùng tài liệu được cung cấp"); của mình là
  node tất định (lọc hiệu lực, kiểm trích dẫn) và cấu trúc graph không có nhánh trả lời bằng
  kiến thức nội tại.
- Họ dựng BM25 in-memory lúc khởi động từ toàn bộ corpus; mình dùng sparse của BGE-M3 trong
  cùng collection Qdrant, không phải giữ chỉ mục riêng trong RAM.

## Học được gì, áp dụng thế nào

| # | Ý của họ | Áp dụng vào đồ án | Việc |
|---|---|---|---|
| 1 | Multi-query: LLM sinh 3 cách diễn đạt rồi truy xuất cho từng cái, khử trùng | Mình đã có viết lại truy vấn nhưng chỉ ở vòng 2 khi `grade_context` báo thiếu do diễn đạt. Có thể thêm **tùy chọn** sinh 2 biến thể ngay ở lượt `search_legal` đầu tiên cho câu hỏi đời thường, rồi RRF ba danh sách. Tốn thêm 1 lượt LLM mỗi câu; chỉ bật nếu Recall@5 trên dev thấp | Thêm cấu hình ablation `multi_query` vào `eval/run_agent.py` sau khi có bộ dev; không làm mặc định |
| 2 | Bảng đồng nghĩa pháp lý cứng để mở rộng truy vấn ("đền bù" → "bồi thường", "đuổi việc" → "sa thải") | Mình mới có bảng **viết tắt** (`abbreviations.py`, 33 mục). Thêm bảng đồng nghĩa đời thường → thuật ngữ lao động (đuổi việc → sa thải / đơn phương chấm dứt; tiền đền bù → bồi thường / trợ cấp; nghỉ đẻ → thai sản; tăng ca → làm thêm giờ) nối vào `expand_query` là rẻ và tất định, giảm lần phải viết lại bằng LLM | **Đã làm 16/09**: `SYNONYMS` 44 mục trong `processing/abbreviations.py`, có test; còn đo Recall@5 trước / sau trên dev |
| 3 | Phục vụ embedding bằng một service HTTP riêng (`/embed`) | Đúng cái đã bàn: nếu VPS yếu, tách BGE-M3 + reranker ra container riêng. Của mình đã có protocol `Embedder` / `Reranker` nên chỉ cần thêm `HttpEmbedder` gọi TEI hoặc vLLM `/v1/embeddings`; không cần Flask tự viết | Chỉ làm khi đo RAM trên VPS thật |
| 4 | Route có nhánh `general_chat` (chào hỏi) tách khỏi từ chối | `intake` của mình gộp chào hỏi vào `out_of_scope` và trả lời từ chối khá cứng. Thêm nhãn `chitchat` trả câu chào ngắn, không ghi leo thang | **Đã làm 16/09**: nhãn `chitchat`, node `chitchat` trong `finalize.py` |
| 5 | Prometheus + Grafana + alert cho CPU / RAM / API down | Đề cương chọn Langfuse cho trace; giám sát hệ thống chưa có. Với demo trên VPS một máy, `docker stats` và `/health` là đủ; ghi vào hướng phát triển | Không làm |
| 6 | Celery + Redis để chạy câu hỏi nền, client poll `task_id` | Mình dùng SSE stream từng bước, đơn giản hơn và không thêm hai dịch vụ. Giữ nguyên | Không làm |
| 7 | Fine-tune LLM 8B bằng LoRA trên ~100k mẫu Q&A | Đề cương chốt Qwen3-14B không fine-tune, chỉ tùy chọn fine-tune **embedding** nếu Recall thấp. Fine-tune LLM cần dữ liệu và GPU mà mình không có; đánh giá ROUGE/BLEU cũng không đo được trích dẫn | Không làm; ghi hướng phát triển |
| 8 | CI: mypy, bandit, trivy, locust | Có thể thêm `mypy` (đã có type hint) và `bandit` vào CI với chi phí thấp; trivy và locust không cần cho đồ án | Cân nhắc `mypy --ignore-missing-imports` ở mức cảnh báo |
| 9 | Tài liệu giải thích từng module bằng tiếng Việt (`docs/backend/*_EXPLAINED.md`) | Mình đã có README mỗi package; dạng "explained" dài hơn hợp với phần cài đặt trong báo cáo, có thể tái dùng README | Khi viết báo cáo |

Ba thứ **không** nên học: hàm tính toán viết cứng số liệu luật (trái nguyên tắc căn cứ từ kho),
web search / fallback API thương mại (trái đề cương), và gộp BM25 in-memory dựng lúc khởi động
(không cần khi Qdrant đã giữ sparse).
