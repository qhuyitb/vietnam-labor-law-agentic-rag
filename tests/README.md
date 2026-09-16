# `tests`

Cấu trúc gương theo `src/lawrag`. **Mặc định chạy offline**: không gọi mạng, không cần Docker,
không cần GPU. Test nào cần thứ khác thì mang marker, xem mục "Marker" bên dưới.

| Thư mục | Test cho | Cách giả lập |
|---|---|---|
| `tests/vbpl/` | client gateway, bảng mã, discover, crawler | `fakes.py` giả lập gateway, trả payload dựng sẵn và ném đúng loại lỗi như gateway thật |
| `tests/processing/` | cleaner, parser, chunker, pipeline | `fixtures/modern_law.html` (kiểu mới có class `prov-*`) và `fixtures/legacy_doc.html` (kiểu cũ) |
| `tests/storage/` | 10 bảng, ràng buộc unique, cascade, hình dạng collection Qdrant | SQLite trong bộ nhớ, Qdrant in-memory |
| `tests/retrieval/` | dense, sparse, RRF, lọc, rerank, facade | `fakes.py`: embedder và reranker giả tất định trên Qdrant in-memory |
| `tests/eval/` | schema bộ kiểm thử, chia dev/test, Recall@k / MRR / nDCG | danh sách chunk dựng sẵn và retriever giả của `tests/retrieval/fakes.py` |
| `tests/agent/` | client LLM, node, graph | `fakes.py::FakeLLM` trả câu trả lời viết sẵn, ghi lại messages |
| `tests/tools/` | từng tool, `calculate` | retriever giả, SQLite nạp bằng `processing/loader.py`, gateway giả của `tests/vbpl/fakes.py` |
| `tests/api/` | `/invoke`, `/stream`, `/resume`, quản trị, 503 | `TestClient` với service dựng từ LLM giả, SQLite đủ 10 bảng, `InMemorySaver` |
| `tests/ui/` | hai trang Streamlit, parser SSE, hàm dựng nội dung | `streamlit.testing.v1.AppTest` với `FakeBackend` đặt vào `session_state["client"]` |
| `tests/test_schemas.py` | `Chunk`, `ChunkMetadata` | không cần gì |
| `tests/test_config.py` | nạp cấu hình | `monkeypatch` biến môi trường |

## Chạy

```bash
make test                                   # offline, đúng tập mà CI chạy
make test-all                               # cả test cần mô hình, Docker, LLM
.venv/bin/pytest tests/processing -q        # một nhóm
.venv/bin/pytest tests/processing/test_parser.py::test_legacy_html_falls_back_to_regex_and_is_flagged -q
.venv/bin/pytest -q --cov=lawrag            # kèm độ phủ
```

## Marker

Ba marker khai trong `pyproject.toml`, `--strict-markers` bật nên gõ sai tên là lỗi:

| Marker | Dùng khi test cần | Có gì để chạy |
|---|---|---|
| `models` | tải BGE-M3 hoặc bge-reranker-v2-m3 | `.venv/bin/pip install -e ".[models]"` |
| `integration` | Qdrant, PostgreSQL hoặc Langfuse thật | `make up` |
| `llm` | endpoint LLM (provider hoặc vLLM) | `LLM_BASE_URL` trong `.env` |

CI và `make test` bỏ qua cả ba. Test có marker vẫn phải tự bỏ qua sạch sẽ khi thiếu điều kiện
(`pytest.importorskip`, hoặc `pytest.skip` khi không nối được dịch vụ), để `make test-all` trên
máy thiếu một thứ không đỏ vì lý do không liên quan.

```python
import pytest

pytestmark = pytest.mark.models

def test_bge_m3_returns_1024_dims():
    pytest.importorskip("FlagEmbedding")
    ...
```

## Quy ước

- Tên test là một câu mô tả hành vi, không phải tên hàm được test.
- Mỗi test khẳng định một hành vi. Test nào cần ba câu `assert` cho cùng một hành vi thì được.
- Không test chi tiết cài đặt bên trong. Test cái hợp đồng: đầu vào thế này thì đầu ra thế kia.
- Bắt buộc có test cho: parser cấu trúc, chunker, từng tool, `calculate`, `verify_citations`,
  `filter_validity`.
