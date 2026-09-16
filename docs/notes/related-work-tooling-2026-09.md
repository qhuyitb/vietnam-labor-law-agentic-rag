# Rà soát framework và công cụ vận hành (2026-09-16)

Câu hỏi: ngoài Celery / Grafana đã xét ở `related-work-repo-mikeethanh.md`, còn framework hay ứng
dụng nào hệ thống RAG thực tế hay dùng mà đồ án nên áp dụng. Xét theo đúng ràng buộc của đồ án:
không API thương mại, GPU thuê theo buổi, hạ tầng chạy trên một máy cá nhân hoặc VPS nhỏ.

## Kết luận nhanh

| Nhóm | Công cụ | Áp dụng? |
|---|---|---|
| Giám sát LLM | Langfuse (đang dùng) | **Có lỗi phiên bản, phải xử lý** — xem mục 1 |
| Giám sát LLM | Arize Phoenix | Phương án thay Langfuse nếu không muốn stack nặng |
| Hàng đợi tác vụ | Celery, arq, Dramatiq | Không |
| Cổng LLM | LiteLLM proxy | Không bắt buộc; nếu dùng thì chỉ cho demo, tắt khi đánh giá |
| Khung đánh giá | RAGAS, DeepEval, Promptfoo | Không thêm; đã có script tự viết (deviation #12) |
| Guardrails | NeMo Guardrails, Guardrails AI | Không |
| Structured output | vLLM + xgrammar | Đang dùng gián tiếp; **cần kiểm schema khi có GPU** — mục 5 |
| Debug graph | LangGraph Studio | Tùy chọn, không bắt buộc |
| Cache | Semantic cache (Redis, GPTCache) | Không — nguy hiểm với câu trả lời pháp luật |

## 1. Langfuse: SDK và server đang lệch phiên bản

- `docker/docker-compose.yml` chạy `langfuse/langfuse:2`; `pyproject.toml` ghi `langfuse>=2.50`
  nên `.venv` cài SDK **4.15.2**; `api/service.py` dùng `langfuse.langchain.CallbackHandler`
  (API của SDK v3 trở lên).
- Theo [ma trận tương thích chính thức](https://langfuse.com/self-hosting/upgrade/versioning):
  server OSS v2 đã **end of life**; SDK Python v3 và v4 **không hỗ trợ** server v2, cần server
  v3 ≥ 3.63.0 hoặc v4. Chỉ SDK v2 còn chạy với server v2.
- Hậu quả: khi bật khóa Langfuse, trace sẽ không vào được server — chưa lộ ra vì chưa chạy
  thật. Đây là lỗi của đồ án, không phải chuyện "nên học".
- Server v3 trở lên cần web + worker + Postgres + **ClickHouse + Redis + S3/MinIO**
  ([hướng dẫn nâng cấp](https://langfuse.com/self-hosting/upgrade/upgrade-guides/upgrade-v2-to-v3)),
  nặng cho máy cá nhân / VPS nhỏ.

**Đã chọn A (16/09)**, kèm tracer tự viết vì bộ tích hợp LangChain của SDK v2 không chạy với LangChain 1.x — xem `src/lawrag/api/tracing.py`.

Ba cách đã cân nhắc (deviation #16):

| Cách | Làm gì | Được | Mất |
|---|---|---|---|
| A. Giữ server v2, ghim SDK v2 | `langfuse>=2.50,<3`, đổi import sang `langfuse.callback.CallbackHandler`, chỉ bind cổng 3000 vào localhost | Ít việc nhất, đúng chữ đề cương, compose giữ nguyên | Server hết hỗ trợ bảo mật; không nên mở ra Internet trên VPS |
| B. Lên Langfuse v3/v4 | Thêm ClickHouse, Redis, MinIO, worker vào compose | Bản được hỗ trợ, đúng đề cương | +4 container, vài GB RAM |
| C. Đổi sang Arize Phoenix | 1 container, lưu vào Postgres sẵn có, instrument bằng OpenTelemetry / OpenInference (có sẵn cho LangGraph) | Nhẹ, chuẩn OTel, đổi backend sau không phải sửa code | Lệch đề cương (chọn Langfuse), phải sửa Hình 2, docx, compose, `service.py` |

Nguồn: [Langfuse vs Arize Phoenix](https://www.morphllm.com/comparisons/arize-phoenix-vs-langfuse),
[Phoenix GitHub](https://github.com/Arize-ai/phoenix). Phoenix 4.0 bỏ lưu trace trong bộ nhớ, cần
`PHOENIX_DATABASE_URL` trỏ Postgres.

## 2. Hàng đợi tác vụ (Celery, arq, Dramatiq) — không

Các bài so sánh 2026 ([1](https://blog.rajpoot.dev/posts/fastapi/fastapi-background-tasks-2026/),
[2](https://dangquan1402.github.io/llm-engineering-notes/2026/04/02/lightweight-task-queues-for-llm-apps.html))
khuyên arq cho gọi LLM bất đồng bộ, Celery cho việc nặng CPU. Đồ án không cần cả hai: câu hỏi
người dùng đi qua SSE (`/stream`) và giữ kết nối tới khi xong; đánh giá chạy tuần tự bằng CLI
(`make run-agent`). Chỉ cân nhắc arq nếu demo có nhiều người hỏi đồng thời vượt số worker uvicorn.

## 3. Cổng LLM (LiteLLM proxy) — không bắt buộc

[LiteLLM](https://openrouter.ai/blog/insights/openrouter-vs-litellm/) đứng trước vLLM tự host và
provider, tự chuyển sang dự phòng khi endpoint chính lỗi
([ví dụ vLLM → cloud](https://stevescargall.com/blog/2026/04/run-free-llms-at-scale-litellm-gateway-with-groq-nvidia-nim-openrouter-and-local-vllm/)).
Khớp ý "dự phòng khẩn cấp ngày demo" của đề cương, nhưng: (1) thêm một container; (2) **nguy hiểm
khi đánh giá** — nếu pod GPU chập chờn, proxy lặng lẽ chuyển sang provider và số liệu trộn hai
nguồn, trái quy định "mọi số liệu đo trên bản self-host". Cách hiện tại (đổi `.env` bằng tay) rõ
ràng hơn. Nếu dùng thì chỉ bật ở profile demo.

## 4. Khung đánh giá (RAGAS, DeepEval, Promptfoo) — không thêm

[So sánh 2026](https://qaskills.sh/blog/promptfoo-vs-deepeval-vs-ragas-2026): RAGAS chuyên độ đo
RAG, DeepEval hợp chạy trong CI với ngưỡng chặn merge, Promptfoo mạnh red-team và so nhiều mô hình.
Chạy judge trong CI cần LLM mà CI của đồ án không có (không API thương mại, không GPU), nên
DeepEval-trong-CI không áp dụng được. Độ đo tất định đã có ở `eval/`, judge tự viết ở
`answer_eval.py` (deviation #12).

## 5. Structured output trên vLLM — cần kiểm khi có GPU

`agent/llm.py` gửi `response_format` dạng `json_schema`; vLLM thực thi bằng guided decoding
([tài liệu](https://docs.vllm.ai/en/latest/features/structured_outputs/)), mặc định backend
xgrammar. Đã có báo lỗi khi JSON schema chứa tính năng xgrammar không hỗ trợ
([issue #15236](https://github.com/vllm-project/vllm/issues/15236)). Schema pydantic của đồ án có
`minLength`, `minimum`/`maximum`, `enum` (Literal) — phải chạy thử từng schema (`IntakeResult`,
`Grade`, `Answer`, `Critique`, `JudgeScore`, `DraftSet`, `TitleDraft`) trên vLLM thật, và ghi
backend dùng được vào `docs/notes/gpu-setup.md`. Thêm vào TODO GĐ 4 mục chạy thử trên vLLM.

## 6. Guardrails (NeMo Guardrails, Guardrails AI) — không

[NeMo Guardrails](https://github.com/NVIDIA-NeMo/Guardrails) thêm rail đầu vào / hội thoại / truy
xuất / đầu ra, chặn prompt injection. Đồ án đã có các chốt tương đương bằng graph: `intake` từ chối
ngoài phạm vi, không có nhánh trả lời bằng kiến thức nội tại, `verify_citations` tất định, ngữ cảnh
chỉ lấy từ văn bản chính thống (không có web search nên không nhận văn bản lạ). Thêm một framework
nữa chỉ tăng độ trễ và số lượt LLM. Trong báo cáo nên nhắc OWASP Top 10 cho ứng dụng LLM (prompt
injection, excessive agency) và chỉ ra chốt nào của graph xử lý rủi ro nào.

## 7. LangGraph Studio — tùy chọn

Giao diện xem graph và state từng bước, chạy lại từ checkpoint
([giới thiệu](https://markaicode.com/langgraph-studio-visual-debugger-agent-graphs/)). Có ích để
debug và quay video demo luồng node, nhưng cần `langgraph.json` + dev server; giao diện Studio là
web của LangChain nên có thể cần tài khoản. Không bắt buộc; `/stream` + trang Streamlit đã hiện
từng bước.

## 8. Semantic cache — không

Cache câu trả lời theo độ giống câu hỏi giúp nhanh
([Redis](https://redis.io/docs/latest/develop/use-cases/semantic-cache/)), nhưng rủi ro chính là
trả câu trả lời cũ ([bài phân tích](https://pyimagesearch.com/2026/05/04/semantic-caching-for-llms-ttls-confidence-and-cache-safety/)).
Với pháp luật, hai câu gần giống nhau có thể khác thời điểm áp dụng (`as_of`) hoặc khác snapshot
kho, nên cache sai là trả lời sai. Đồ án đã có cache ở mức hợp lý: cache lời gọi tool trùng trong
một câu hỏi.
