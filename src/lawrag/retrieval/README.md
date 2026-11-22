# `retrieval` — tìm điều luật liên quan

Nhận câu truy vấn, trả về 5–8 chunk đã xếp hạng kèm điểm số. Không gọi LLM: mọi quyết định dùng
LLM đều nằm ở `agent/nodes/`.

**Trạng thái:** code và test xong. Kho snapshot 2026-10-01 đã đánh chỉ mục lại ngày 2026-10-05 (32.731 point, embedding đủ 8192 token, tag `index-2026-10-01-v2` trên HF; `index-2026-10-01-v4` từ 2026-10-07 là cùng vector, payload sửa hiệu lực cấp Điều và thêm văn bản bị thay thế; `index-2026-10-01-v5` cùng vector, payload sửa hiệu lực cấp Điều chỉ chết một Điểm; trên HF chỉ còn v5); chạy
thật bằng `make search`; rerank trên CPU hiện mất khoảng 40 s mỗi câu (`docs/notes/retrieval-results.md`). Chưa
đo Recall@k (chờ bộ kiểm thử).

## Các module

| Module | Việc |
|---|---|
| `hit.py` | `Hit`: chunk + điểm + nguồn điểm (`dense` / `sparse` / `hybrid` / `rerank`) + hạng. Điểm rerank để riêng ở `rerank_score` cho node `grade_context`. |
| `embedder.py` | Protocol `Embedder` (dense + sparse) và `BGEM3Embedder` bọc FlagEmbedding, import lười; truyền `EMBEDDING_MAX_LENGTH` (8192) vì FlagEmbedding mặc định cắt ở 512 token. |
| `filters.py` | `RetrievalFilters` (`doc_types` là `Literal` các loại văn bản có trong kho, giá trị lạ báo lỗi) và `ToolFilters`, phần bộ lọc mô hình được đặt qua tool (không có `domain`, không có `doc_types` vì mô hình hay tự loại Thông tư, deviation #57; có `to_retrieval()` và `relaxed()` bỏ phần chỉ định văn bản `doc_nums`/`doc_ids` khi tìm ra 0 đoạn); hai dạng của cùng một bộ lọc: vị từ thuần `matches()` và `to_qdrant()`. Thêm `valid_on(eff_from, eff_to, as_of)`: văn bản có hiệu lực vào ngày `as_of` khi `eff_from <= as_of < eff_to` (ngày rỗng là mở), dùng ở node `filter_validity` của agent. `RetrievalFilters.as_of` (deviation #61, 2026-10-27): chỉ lấy văn bản có hiệu lực vào ngày đó ngay trong truy vấn, ngày hết là `eff_to` của nguồn, nguồn để trống thì `eff_to_inferred`; ở `ToolFilters` trường này ẩn khỏi schema (`SkipJsonSchema`), graph đặt từ câu hỏi. Đo lại truy vấn của trace 26/10 trên index v9: q3-18 đưa 95/2013 từ ngoài top 10 lên hạng 1, q3-12 đưa 38/2022 lên hạng 7 (hạng 2 khi payload có `eff_to_inferred`). `level="article"` giữ cả các Khoản của Điều dài đã tách (Điều đó không có chunk cấp Điều; trước đây lọc này làm mất 1.880 Điều, khoảng 38% kho, `LEVEL_MATCHES`). |
| `semantic.py` | Tìm dense trên Qdrant. |
| `keyword.py` | Tìm sparse trên Qdrant, cộng đọc số hiệu và số Điều trong câu hỏi: số hiệu thành lọc cứng, số Điều thành ưu tiên. Tool đã truyền `doc_nums` thì giữ của tool; lọc số hiệu ra rỗng thì tìm lại không lọc. `keyword_lookup` trả `KeywordResult` gồm hits và `hidden_doc_nums`: số hiệu hỏi đích danh mà bộ lọc hiệu lực đã ẩn (thăm dò lại với `validity="all"`), kết quả chính vẫn giữ bộ lọc; không lưu trạng thái dùng chung trên `Retriever`. |
| `hybrid.py` | Reciprocal Rank Fusion, khử trùng lặp theo `chunk_id`. |
| `rerank.py` | Protocol `Reranker` với ba backend chọn bằng `RERANKER_BACKEND`: `CrossEncoderReranker` bọc sentence-transformers trong tiến trình (mặc định; xếp cặp theo độ dài, chấm lô nhỏ để khỏi đệm theo chunk dài nhất) `TEIReranker` gọi endpoint `/rerank` của một service TEI (dành cho GPU, deviation #30) và `VLLMReranker` gọi `/rerank` của một tiến trình `vllm serve BAAI/bge-reranker-v2-m3 --task score` chạy cùng card với LLM (định dạng `model`/`query`/`documents`, nhận `results[].relevance_score`; chưa chạy thật); hàm `rerank()` giữ `keep` chunk. |
| `rerank_check.py` | `make rerank-check`: chấm cùng ứng viên thật bằng reranker trong tiến trình và reranker từ xa (`tei` hoặc `vllm`, theo `RERANKER_BACKEND` hoặc `--backend`), so chênh điểm, thứ tự và thang điểm 0–1; phải in KHỚP trước khi bật `tei` hoặc `vllm` (TEI dùng xấp xỉ GeLU khác sentence-transformers). |
| `abbreviations.py` | Bảng khai triển từ viết tắt lao động (BHXH, NLĐ, BLLĐ...): `expand_query` nối dạng đầy đủ vào cuối câu hỏi, giữ nguyên phần người dùng gõ. `Retriever` gọi ở mọi đường truy xuất (tool, `make search`, `eval-retrieval`). Bộ kiểm thử hiện chưa có câu viết tắt nên bước này chưa có số đo (deviation #37). |
| `retriever.py` | Facade `Retriever`: mở rộng viết tắt chung ở tầng truy xuất, dense + sparse → RRF (`candidates()`) → rerank khi gọi `search()`. `candidates()`/`hybrid_candidates()` trả `HybridResult` (hits, truy vấn sau mở rộng, `hidden_doc_nums`); tool `search_legal` chỉ lấy ứng viên để node rerank xử lý. `keyword_only()` trả `KeywordResult` cho `keyword_search`. `semantic_only()` là cấu hình so sánh số 2; `use_rerank=False` bỏ rerank; `last_timings` giữ thời gian từng chặng của lần tìm gần nhất. |
| `cache.py` | Protocol `Cache` (get/set có TTL), `InMemoryCache` (test, một tiến trình), `RedisCache` (compose, dùng chung giữa bản sao API; Redis lỗi thì bỏ qua cache), `make_cache` theo `CACHE_ENABLED`/`REDIS_URL`, `CachedEmbedder` (embedding câu hỏi). `Retriever.candidates` cache ứng viên hybrid trước rerank, khóa gồm truy vấn chuẩn hóa, mọi bộ lọc (kể cả `as_of`), `top_k`, `rrf_k` và namespace (collection, ngày snapshot, mô hình). Không cache câu trả lời (deviation #22). |
| `search.py` | Lệnh `make search`: chạy truy xuất thật với mô hình thật trên Qdrant, in chunk tìm được (số hiệu, Điều/Khoản, hiệu lực, độ dài, đoạn đầu hoặc toàn văn với `--full`) và thời gian từng chặng. |

Hình dạng collection (hai named vector `dense` và `sparse`, payload là Chunk làm phẳng) nằm ở
`storage/qdrant.py`, vì cả `processing/indexer.py` lẫn package này đều cần nó.

## Vì sao cần cả hai kiểu tìm

Tìm ngữ nghĩa trượt khi người dùng nhập số hiệu ("Nghị định 145/2020/NĐ-CP") hoặc thuật ngữ pháp
lý cần khớp chính xác. Tìm từ khóa lại trượt khi người dùng diễn đạt bằng lời thường. Hybrid giữ
được cả hai, và RRF gộp bằng thứ hạng nên không cần chuẩn hóa điểm giữa hai thang khác nhau.

Nhánh từ khóa dùng vector sparse của chính BGE-M3 (trọng số từ vựng, nạp vào cùng collection)
chứ không dựng chỉ mục BM25 riêng. Đề cương gọi nhánh này là "BM25 / sparse"; chọn sparse vì
không phải thêm hệ thống nào, và trọng số của BGE-M3 đã là dạng mỗi token một trọng số.

## Quy tắc hiệu lực khi lọc mặc định

Đây là lý do `processing/` phải gắn hiệu lực cấp Điều vào từng chunk:

| Chunk | Giữ hay loại |
|---|---|
| có `article_eff_effect` riêng | tin nó: Điều bị bãi bỏ trong văn bản còn hiệu lực bị loại; Điều còn sống trong văn bản hết hiệu lực một phần được giữ. Điều được nêu tên trong `expiryProvisions` mang `expired_total` (xem `processing/README.md`), nên bị loại; trừ khi chuỗi chỉ nêu tới Điểm hoặc mã chưa kiểm chứng (`HHL1P1/2/4`), khi đó giữ `expired_partial` và chunk sống nếu văn bản còn sống. Hiệu lực cấp Điều chỉ làm chunk chết thêm, không làm sống lại văn bản hết hiệu lực toàn bộ |
| không có hiệu lực riêng, văn bản còn hiệu lực hoặc hết hiệu lực một phần | giữ |
| văn bản có `superseded_by_doc_id` (bị thay thế bởi văn bản đang còn hiệu lực trong kho, cạnh mã 12) | loại, dù nguồn ghi còn hiệu lực |
| văn bản hết hiệu lực toàn bộ, chưa có hiệu lực, hoặc mã lạ | loại |

Câu hỏi nhóm 3 (hiệu lực theo thời điểm) dùng `validity="all"` rồi để node `filter_validity`
phân xử. Bộ lọc được áp **ngay trong Qdrant** trước khi lấy top-k, không lọc sau, để một bộ lọc
chặt không làm rỗng danh sách đã lấy về.

## Ba tham số tinh chỉnh

Đọc từ `config.py`, chỉ được chỉnh trên tập dev:

| Biến `.env` | Mặc định | Nghĩa |
|---|---|---|
| `RETRIEVAL_TOP_K` | 20 | mỗi nhánh dense/sparse lấy bao nhiêu trước khi gộp |
| `RRF_K` | 60 | hằng số làm phẳng của RRF |
| `RERANK_KEEP` | 8 | giữ lại bao nhiêu chunk sau rerank |
| `CACHE_ENABLED` | false | cache ứng viên truy xuất và embedding câu hỏi; bật khi demo, tắt khi đánh giá |
| `CACHE_TTL_S` | 3600 | thời gian sống của một mục cache (giây) |

## Cách chạy

Cần nhóm phụ thuộc `models`, Qdrant đang chạy và đã có index (`make index` hoặc `make index-pull`).
Mặc định reranker chạy trong tiến trình (`RERANKER_BACKEND=local`); lần đầu tải bge-reranker-v2-m3
(~2,3 GB) về cache Hugging Face của máy. Trên CPU mỗi câu hỏi mất khoảng 40 giây cho bước rerank
(`docs/notes/retrieval-results.md`), đủ cho dev và đo truy xuất theo lô, không đủ cho hỏi đáp.

`RERANKER_BACKEND=tei` gọi một service Text Embeddings Inference ở `RERANKER_URL`. Bản CPU của TEI
không chạy được mô hình này trên máy 15 GB (deviation #30), nên backend này để dành cho lúc chạy
trên GPU cạnh vLLM. `RERANKER_BACKEND=vllm` gọi `/rerank` của một tiến trình vLLM thứ hai chạy cùng card với LLM, để khỏi thuê máy thứ hai (`docs/notes/vllm-on-gpu.md` mục 5c). Trước khi bật một trong hai phải chạy `make rerank-check` và thấy `KHỚP`.

```bash
make search Q="làm thêm giờ vào ban đêm được trả lương thế nào"
make search Q="Điều 98 Bộ luật Lao động" ARGS="--validity all"
.venv/bin/python -m lawrag.retrieval.search "câu 1" "câu 2" --mode no-rerank
.venv/bin/python -m lawrag.retrieval.search --file cau_hoi.txt --mode semantic
.venv/bin/python -m lawrag.retrieval.search "mức lương tối thiểu" --doc-num 74/2024/NĐ-CP
make search Q="nghỉ hằng năm" ARGS=--full     # in toàn văn chunk kèm chunk_id
```

Mỗi câu in một dòng thời gian `dense …s, sparse …s, rerank …s` (dense và sparse tính cả thời gian
embedding câu hỏi) rồi danh sách chunk dạng `rank. [nguồn điểm] số hiệu Điều N, Khoản M (hiệu
lực) [độ dài ký tự]` kèm 160 ký tự đầu. Đoạn 160 ký tự chỉ là cắt khi hiển thị, độ dài trong ngoặc
mới là kích thước thật của chunk (issue #30); `--full` in nguyên văn kèm `chunk_id`. Mô hình nạp
một lần cho mọi câu.

## Dùng trong code

```python
from lawrag.config import get_settings
from lawrag.retrieval.filters import RetrievalFilters
from lawrag.retrieval.retriever import Retriever

retriever = Retriever.from_settings(get_settings())   # cần nhóm `models` và Qdrant
hits = retriever.search("làm thêm giờ ban đêm được trả bao nhiêu")
hits = retriever.search("Điều 98", filters=RetrievalFilters(validity="all"))
```

Đo chất lượng: `eval/retrieval_eval.py` (chưa có, chờ schema bộ kiểm thử ở GĐ 2).

## Test

```bash
.venv/bin/pytest tests/retrieval tests/storage/test_qdrant.py -q
```

Chạy trên Qdrant in-memory với `FakeEmbedder` và `FakeReranker` tất định trong
`tests/retrieval/fakes.py`. Test kiểm luồng, bộ lọc và cách gộp; không nói gì về chất lượng
truy xuất thật. Riêng `test_filters.py` kiểm rằng vị từ Python và bộ lọc Qdrant cho cùng kết
quả trên mọi tổ hợp hiệu lực.
