# `retrieval` — tìm điều luật liên quan

**Trạng thái: chưa cài đặt.** Thuộc GĐ 3 trong `TODO.md` (tuần 5–7).

Nhận câu truy vấn, trả về 5–8 chunk đã xếp hạng kèm điểm số. Không gọi LLM: mọi quyết định dùng
LLM đều nằm ở `agent/nodes/`.

## Sẽ gồm

| Module | Việc |
|---|---|
| `semantic.py` | Tìm dense trên Qdrant bằng vector BGE-M3. |
| `keyword.py` | BM25 / sparse vector, khớp chính xác số hiệu văn bản và số Điều. |
| `hybrid.py` | Gộp hai danh sách bằng Reciprocal Rank Fusion, khử trùng lặp. |
| `filters.py` | Lọc metadata: mặc định chỉ lấy văn bản còn hiệu lực; lọc theo loại, phạm vi, `domain`. |
| `rerank.py` | Cross-encoder `bge-reranker-v2-m3`, giữ 5–8 chunk, **trả kèm điểm** để node `grade_context` biết khi nào được bỏ qua bước chấm bằng LLM. |

## Vì sao cần cả hai kiểu tìm

Tìm ngữ nghĩa trượt khi người dùng nhập số hiệu ("Nghị định 145/2020/NĐ-CP") hoặc thuật ngữ pháp
lý cần khớp chính xác. Tìm từ khóa lại trượt khi người dùng diễn đạt bằng lời thường. Hybrid giữ
được cả hai, và RRF gộp bằng thứ hạng nên không cần chuẩn hóa điểm giữa hai thang khác nhau.

## Sẽ chạy thế nào

```bash
make reindex                                   # dựng chỉ mục trước (processing/indexer.py)
.venv/bin/python -m lawrag.eval.retrieval_eval # đo Recall@k, MRR, nDCG@k trên bộ kiểm thử
```

Qdrant có chế độ in-memory nên phần lớn test viết được mà không cần Docker.

Nếu Recall@5 trên tập dev dưới 0,85 thì mới tính tới fine-tune embedding, quy trình đầy đủ ở
[docs/fine-tune-embedding.md](../../../docs/fine-tune-embedding.md).
