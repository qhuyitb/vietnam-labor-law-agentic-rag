# Rà soát trên mạng: đồ án còn thiếu gì (2026-09-16)

Tìm theo năm hướng: benchmark truy xuất pháp luật tiếng Việt, mô hình embedding/reranker tiếng
Việt, RAG pháp luật có yếu tố thời gian, multi-hop theo quan hệ văn bản, đánh giá trích dẫn mức
claim. Chỉ ghi thứ đã đọc được nguồn gốc; con số nào chưa kiểm được ở bản gốc thì không ghi.

## 1. Mô hình embedding và reranker tiếng Việt sẵn có

| Mô hình | Là gì | Số liệu công bố |
|---|---|---|
| [AITeamVN/Vietnamese_Embedding](https://huggingface.co/AITeamVN/Vietnamese_Embedding) | BGE-M3 fine-tune trên ~300k bộ ba tiếng Việt, 0.6B, 1024 chiều, max 2048 token, Apache 2.0 | Legal Zalo 2021 (không có trong dữ liệu train): Acc@1 0.727 vs BGE-M3 0.568; Acc@3 0.899 vs 0.773; MRR@10 0.818 vs 0.682 |
| AITeamVN/Vietnamese_Embedding_v2, [Vietnamese_Reranker](https://huggingface.co/AITeamVN/Vietnamese_Reranker) | bản train 1,1 triệu bộ ba; tác giả ghi điểm miền pháp luật của v2 giảm nhẹ so với v1 | — |
| [bkai-foundation-models/vietnamese-bi-encoder](https://huggingface.co/bkai-foundation-models/vietnamese-bi-encoder) | PhoBERT-base-v2, 768 chiều, train có 80% Legal Zalo 2021; cần tách từ trước khi encode | — |
| [Qwen3-Embedding / Qwen3-Reranker](https://qwenlm.github.io/blog/qwen3-embedding/) 0.6B / 4B / 8B | đa ngữ >100 ngôn ngữ, bản 8B đứng đầu MTEB multilingual (06/2025); cùng họ với LLM của đồ án | — |

**Liên quan tới đồ án.** Đề cương chốt BGE-M3 + bge-reranker-v2-m3, fine-tune embedding là tùy
chọn khi Recall@5 < 0,85. Trước khi tự fine-tune (tốn GPU, cần dữ liệu), nên **so sánh ngay các
mô hình đã fine-tune tiếng Việt** trên tập dev. Chú ý: Vietnamese_Embedding không công bố giữ
đầu ra sparse, nên nếu dùng thì nhánh sparse vẫn phải lấy từ BGE-M3 gốc (hai mô hình, tốn RAM
CPU gấp đôi) hoặc chuyển nhánh từ khóa sang BM25 thật. Đổi mô hình là đổi thiết kế đã chốt →
phải ghi deviation và người dùng quyết.

## 2. RAG pháp luật theo thời điểm (temporal)

- [Temporal Misgrounding in Legal RAG (FiscalQA Pro, 2026)](https://arxiv.org/html/2608.09393v1):
  kho 32.436 phiên bản điều luật thuế Pháp có ngày hiệu lực đầu–cuối, 209 câu hỏi gắn năm cụ
  thể. RAG "tĩnh" lấy đúng phiên bản áp dụng tại thời điểm hỏi **0%** số lần, độ chính xác chặt
  2,7% (ngang LLM không RAG 3,0%); có chỉ mục theo phiên bản và truy xuất có điều kiện ngày thì
  98,3%. Độ đo **provenance**: phiên bản đúng thời điểm có nằm trong top-5 không. Chấm tất định
  theo nugget, không dùng LLM judge vì judge cũng thiên về luật hiện hành.
- [SAT-Graph RAG (2025)](https://arxiv.org/html/2505.00039v4): mô hình hóa sự kiện lập pháp
  (sửa đổi, bãi bỏ) thành nút truy vấn được để lấy đúng phiên bản tại một ngày.

**Đồ án đang ở đâu.** Có hiệu lực hai cấp và `filter_validity`, nhưng câu hỏi về quá khứ chỉ bật
`needs_history` → `validity="all"`, **không lọc theo ngày**. Kho cũng chỉ giữ văn bản hiện hành
(không giữ nguyên văn cũ của Điều đã bị sửa). Nhóm 3 của bộ kiểm thử ("hiệu lực, thời điểm áp
dụng") đo đúng chỗ này.

**Đã làm 16/09** (deviations #15, TODO GĐ 4 và GĐ 6): trường `as_of` (ngày áp dụng) do intake trích từ câu hỏi; `RetrievalFilters`
lọc `eff_from ≤ as_of < eff_to` ở cấp văn bản; `citation_eval` thêm độ đo provenance cho nhóm 3.
**Không làm được đầy đủ** nếu không có nguyên văn các phiên bản cũ của Điều — ghi vào hạn chế,
hoặc lấy thêm văn bản hợp nhất (VBHN) các mốc khác nhau.

## 3. Multi-hop theo quan hệ văn bản, tiếng Việt

[ViHERMES (HCMUT, 02/2026)](https://arxiv.org/pdf/2602.07361): benchmark hỏi–đáp nhiều bước trên
văn bản quy phạm y tế Việt Nam, câu hỏi cần lần theo chuỗi sửa đổi, so sánh giữa văn bản, tổng
hợp thủ tục. Hệ thống biểu diễn văn bản ở mức đơn vị pháp lý (Điều/Khoản), mô hình hóa quan hệ
sửa đổi / thay thế / bổ sung / dẫn chiếu, mở rộng ngữ cảnh theo quan hệ, và tách agent hiểu ý
định – truy xuất theo đồ thị – kiểm câu trả lời. Dữ liệu và code công khai:
https://github.com/ura-hcmut/ViHERMES.

**Liên quan.** Rất gần đồ án (cùng tiếng Việt, cùng vbpl-style quan hệ, cùng ý multi-hop +
kiểm câu trả lời). Hai việc lấy được: (1) trích dẫn trong chương tổng quan và bảng so sánh;
(2) học **pipeline sinh câu hỏi multi-hop** của họ (gom cụm ngữ nghĩa các đoạn liên quan rồi
LLM sinh kèm bằng chứng) để làm bản nháp nhóm 2 — `eval/draft_questions.py` hiện chỉ ghép một
Điều với một đoạn hướng dẫn.

## 4. Đánh giá mức claim thay vì điểm 1–5

- [ClaimRAG-LAW (2026)](https://arxiv.org/pdf/2605.21071): tách câu trả lời thành claim nhỏ
  nhất, kiểm từng claim với nguồn; dùng bộ độ đo của RAGChecker (Ru et al.) để **tách lỗi truy
  xuất khỏi lỗi sinh**. Dẫn lại: LLM đa dụng hallucinate 58–82% câu hỏi pháp luật, công cụ pháp
  lý chuyên dụng vẫn 17–33%.
- [LegalBench-RAG](https://www.alphaxiv.org/abs/2408.10343): đo truy xuất bằng span văn bản
  nhỏ nhất đủ để trích dẫn (Precision@k/Recall@k mức đoạn).

**Liên quan.** `answer_eval.py` hiện chấm faithfulness bằng một điểm 1–5. Chuyển sang claim-level
(judge tách claim → kiểm từng claim với đúng đoạn được trích) cho số liệu giải thích được, và
phục vụ trực tiếp việc "phân tích lỗi: phân loại nguyên nhân truy xuất / sinh" ở GĐ 6.

## 5. Bộ dữ liệu để đo thêm

| Bộ | Quy mô | Dùng làm gì |
|---|---|---|
| Legal Zalo 2021 | — | benchmark truy xuất văn bản luật tiếng Việt quen thuộc, mô hình ở mục 1 đều báo số trên đây |
| ALQAC (2021–2025), VLSP-LTER | — | truy xuất, QA, suy diễn pháp luật tiếng Việt |
| [TVPL](https://arxiv.org/html/2412.00657v1) | 165.334 truy vấn train, 10.000 test, 224.006 đoạn | benchmark mới từ thuvienphapluat.vn |

**Liên quan.** Deviation #8 đang chờ kiểm "Zalo/ALQAC có câu lao động dùng được không". Lọc các
câu có đáp án thuộc Bộ luật Lao động / Luật BHXH / Luật Việc làm cho ra **tập truy xuất phụ** đo
Recall@k khách quan, bổ sung cho 150–200 câu tự viết; và nếu phải fine-tune embedding thì có sẵn
dữ liệu. Phải kiểm lại giấy phép từng bộ trước khi dùng.

## Tài liệu tổng quan nên trích trong báo cáo

- [LLM Agents in Law: Taxonomy, Applications, and Challenges (2026)](https://arxiv.org/pdf/2601.06216)
- [Benchmarking Vietnamese Legal Knowledge of LLMs (VietLegal, 2025)](https://arxiv.org/pdf/2512.14554)
- [Improving Vietnamese Legal Document Retrieval using Synthetic Data](https://arxiv.org/html/2412.00657v1)
- [Which Works Best for Vietnamese? Practical Study of IR Methods across Domains (EACL 2026 Findings)](https://aclanthology.org/2026.findings-eacl.110/) — chưa đọc được toàn văn, cần đọc trước khi trích.
