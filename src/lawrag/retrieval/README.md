# `retrieval` — tìm điều luật liên quan

Nhận câu truy vấn, trả về 5–8 chunk đã xếp hạng kèm điểm số. Không gọi LLM: mọi quyết định dùng
LLM đều nằm ở `agent/nodes/`.

**Trạng thái:** code và test xong với mô hình giả trên Qdrant in-memory. Chưa chạy với BGE-M3 và
bge-reranker-v2-m3 thật, chưa đo Recall@k, vì cần kho dữ liệu (GĐ 2) và nhóm phụ thuộc `models`.

## Các module

| Module | Việc |
|---|---|
| `hit.py` | `Hit`: chunk + điểm + nguồn điểm (`dense` / `sparse` / `hybrid` / `rerank`) + hạng. Điểm rerank để riêng ở `rerank_score` cho node `grade_context`. |
| `embedder.py` | Protocol `Embedder` (dense + sparse) và `BGEM3Embedder` bọc FlagEmbedding, import lười. |
| `filters.py` | `RetrievalFilters` và hai dạng của cùng một bộ lọc: vị từ thuần `matches()` và `to_qdrant()`. Có `as_of` thì thay quy tắc hiệu lực hiện hành bằng khoảng ngày `eff_from ≤ as_of < eff_to` cấp văn bản (`valid_on`). |
| `semantic.py` | Tìm dense trên Qdrant. |
| `keyword.py` | Tìm sparse trên Qdrant, cộng đọc số hiệu và số Điều trong câu hỏi: số hiệu thành lọc cứng, số Điều thành ưu tiên. |
| `hybrid.py` | Reciprocal Rank Fusion, khử trùng lặp theo `chunk_id`. |
| `rerank.py` | Protocol `Reranker`, `CrossEncoderReranker` bọc sentence-transformers, hàm `rerank()` giữ `keep` chunk. |
| `retriever.py` | Facade `Retriever`: dense + sparse → RRF → rerank. Tool `search_legal` gọi vào đây. `semantic_only()` là cấu hình so sánh số 2. |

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
| có `article_eff_effect` riêng | tin nó: Điều bị bãi bỏ trong văn bản còn hiệu lực bị loại; Điều còn sống trong văn bản hết hiệu lực một phần được giữ |
| không có hiệu lực riêng, văn bản còn hiệu lực hoặc hết hiệu lực một phần | giữ |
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

## Cách dùng

```python
from lawrag.config import get_settings
from lawrag.retrieval.filters import RetrievalFilters
from lawrag.retrieval.retriever import Retriever

retriever = Retriever.from_settings(get_settings())   # cần nhóm `models` và Qdrant
hits = retriever.search("làm thêm giờ ban đêm được trả bao nhiêu")
hits = retriever.search("Điều 98", filters=RetrievalFilters(validity="all"))
```

`QDRANT_URL=":memory:"` trong `.env` chạy Qdrant trong tiến trình cho máy không có Docker; dữ
liệu mất khi tắt tiến trình, chỉ để thử.

Đo chất lượng: `eval/retrieval_eval.py` (chưa có, chờ schema bộ kiểm thử ở GĐ 2).

## Test

```bash
.venv/bin/pytest tests/retrieval tests/storage/test_qdrant.py -q
```

Chạy trên Qdrant in-memory với `FakeEmbedder` và `FakeReranker` tất định trong
`tests/retrieval/fakes.py`. Test kiểm luồng, bộ lọc và cách gộp; không nói gì về chất lượng
truy xuất thật. Riêng `test_filters.py` kiểm rằng vị từ Python và bộ lọc Qdrant cho cùng kết
quả trên mọi tổ hợp hiệu lực.
