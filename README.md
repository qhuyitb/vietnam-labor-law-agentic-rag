# Agentic RAG hỏi đáp pháp luật lao động Việt Nam

[![CI](https://github.com/qhuyitb/vietnam-labor-law-agentic-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/qhuyitb/vietnam-labor-law-agentic-rag/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![License MIT](https://img.shields.io/badge/license-MIT-green)

Hỏi đáp pháp luật lao động Việt Nam, trả lời kèm trích dẫn tới Điều, Khoản còn hiệu lực, chạy
trên Qwen3-14B tự host.

## Bối cảnh

Câu hỏi lao động thường cần nhiều tầng văn bản (Bộ luật, Nghị định, Thông tư) bị sửa đổi chồng
lên nhau, hiệu lực đổi theo thời gian, và nhiều câu phải tính toán. RAG một lượt dễ trích văn bản
đã hết hiệu lực hoặc bịa căn cứ. Hệ thống dùng một Agent ReAct trong LangGraph StateGraph 11 node:

![Kiến trúc hệ thống](docs/img/architecture.svg)

- Agent tự chọn trong 8 tool (tìm hybrid, lấy toàn văn, tra hiệu lực, `calculate`...). Còn lọc
  hiệu lực, rerank, chấm ngữ cảnh và kiểm trích dẫn là node bắt buộc, mô hình không bỏ qua được.
- Hiệu lực lưu ở cả cấp văn bản và cấp Điều, lọc theo thời điểm áp dụng.
- `verify_citations` kiểm trích dẫn bằng code, không dùng LLM. Không có căn cứ thì trả lời
  `no_basis`, không trả lời bằng kiến thức nội tại của mô hình.
- Kho dữ liệu khoảng 2.100 văn bản trên vbpl.vn, 32.700 chunk, công khai trên
  [Hugging Face](https://huggingface.co/datasets/qhuyisthebest/vietnam-labor-law-vbpl).

Sơ đồ sinh bằng [`docs/img/build_architecture.py`](docs/img/build_architecture.py).

## Cài đặt

Cần Python 3.12, Docker, Node 22.

```bash
make setup           # .venv, dependency, .env từ .env.example
make data-pull       # dữ liệu gốc + index Qdrant từ Hugging Face, bật Qdrant và PostgreSQL
make metadata-pull
make migrate
make process knowledge load-db
```

## Sử dụng

Đặt `LLM_BASE_URL` trong `.env` trỏ tới vLLM chạy Qwen3-14B
([cách dựng trên GPU thuê](docs/huong-dan-chay.md)), rồi:

```bash
make llm-check       # kiểm kết nối LLM
make api             # FastAPI
cd web && npm install && cp .env.example .env.local && npm run dev   # http://localhost:3000
```

Hướng dẫn đầy đủ kèm đầu ra mong đợi: [docs/huong-dan-chay.md](docs/huong-dan-chay.md).

## Kết quả

Bộ test 129 câu, nhãn gán từ văn bản luật. So từng câu với RAG cơ sở (hybrid + rerank, một lượt),
cùng mô hình Qwen3-14B AWQ, lượt đo 07/11/2026:

| | Agent | RAG cơ sở |
|---|---:|---:|
| Đúng tổng hợp | **79,8%** | 60,5% |
| Câu hỏi về hiệu lực | **82,8%** | 41,4% |
| Câu ngoài phạm vi hoặc không có căn cứ | **100%** | 22,2% |

Chênh lệch tổng có ý nghĩa thống kê (McNemar, p < 0,001); đổi lại, độ trễ p50 là 23,6 s so với
7,7 s. Đây chưa phải số chốt. Chi tiết và lượt đo sau: [docs/results/](docs/results/).

## Đóng góp

Quy ước code, branch và commit ở [CLAUDE.md](CLAUDE.md), việc cần làm ở [TODO.md](TODO.md).
Chạy `make lint test` trước khi mở pull request.

## Giấy phép

[MIT](pyproject.toml)
