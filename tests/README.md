# `tests`

Cấu trúc gương theo `src/lawrag`. **Toàn bộ chạy offline**: không gọi mạng, không cần Docker,
không cần GPU.

| Thư mục | Test cho | Cách giả lập |
|---|---|---|
| `tests/vbpl/` | client gateway, bảng mã, discover, crawler | `fakes.py` giả lập gateway, trả payload dựng sẵn và ném đúng loại lỗi như gateway thật |
| `tests/processing/` | cleaner, parser, chunker, pipeline | `fixtures/modern_law.html` (kiểu mới có class `prov-*`) và `fixtures/legacy_doc.html` (kiểu cũ) |
| `tests/storage/` | 10 bảng, ràng buộc unique, cascade | SQLite trong bộ nhớ |
| `tests/test_schemas.py` | `Chunk`, `ChunkMetadata` | không cần gì |
| `tests/test_config.py` | nạp cấu hình | `monkeypatch` biến môi trường |

## Chạy

```bash
make test                                   # tất cả
.venv/bin/pytest tests/processing -q        # một nhóm
.venv/bin/pytest tests/processing/test_parser.py::test_legacy_html_falls_back_to_regex_and_is_flagged -q
.venv/bin/pytest -q --cov=lawrag            # kèm độ phủ
```

## Quy ước

- Tên test là một câu mô tả hành vi, không phải tên hàm được test.
- Mỗi test khẳng định một hành vi. Test nào cần ba câu `assert` cho cùng một hành vi thì được.
- Không test chi tiết cài đặt bên trong. Test cái hợp đồng: đầu vào thế này thì đầu ra thế kia.
- Bắt buộc có test cho: parser cấu trúc, chunker, từng tool, `calculate`, `verify_citations`,
  `filter_validity`.
