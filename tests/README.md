# `tests`

Cấu trúc gương theo `src/lawrag`. **Mặc định chạy offline**: không gọi mạng, không cần Docker,
không cần GPU. Test nào cần thứ khác thì mang marker, xem mục "Marker" bên dưới.

| Thư mục | Test cho | Cách giả lập |
|---|---|---|
| `tests/vbpl/` | client gateway, bảng mã, discover, crawler | `fakes.py` giả lập gateway, trả payload dựng sẵn và ném đúng loại lỗi như gateway thật |
| `tests/processing/` | cleaner, parser, chunker, pipeline, indexer, loader | `fixtures/modern_law.html` (kiểu mới có class `prov-*`) và `fixtures/legacy_doc.html` (kiểu cũ); Qdrant in-memory và embedder giả cho indexer; SQLite file có bật khóa ngoại cho loader |
| `tests/api/` | `/invoke`, `/stream`, `/resume`, tài khoản, hội thoại, quản trị (quyền admin, khóa tài khoản, ngừng văn bản, trạng thái dữ liệu, lệnh `manage`), rate limit | `TestClient`, graph agentic thật với LLM viết sẵn, SQLite trong bộ nhớ, scrypt hạ tham số (`conftest.py`) |
| `tests/storage/` | 18 bảng, ràng buộc unique, cascade, chuẩn hóa DSN | SQLite trong bộ nhớ |
| `tests/test_schemas.py` | `Chunk`, `ChunkMetadata` | không cần gì |
| `tests/test_config.py` | nạp cấu hình | `monkeypatch` biến môi trường |
| `tests/test_modal_guard.py` | lệnh vLLM và middleware khóa của Modal app (`deploy/modal_guard.py`) | app ASGI giả; không cần cài `modal` |
| `tests/test_modal_session.py` | hàng đợi, tính tiền và ngưỡng dừng, đọc output modal CLI của `deploy/modal_session.py` | output mẫu chụp từ modal CLI 1.7.0, script `modal` giả; không gọi Modal |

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
| `integration` | Qdrant, PostgreSQL thật, hoặc Langfuse Cloud | `make up`; khóa Langfuse trong `.env` |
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
