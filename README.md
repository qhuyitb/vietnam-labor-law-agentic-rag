# Agentic RAG hỏi đáp pháp luật lao động Việt Nam

[![CI](https://github.com/qhuyitb/vietnam-labor-law-agentic-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/qhuyitb/vietnam-labor-law-agentic-rag/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Dataset on Hugging Face](https://img.shields.io/badge/%F0%9F%A4%97%20Dataset-vietnam--labor--law--vbpl-FFD21E)](https://huggingface.co/datasets/qhuyisthebest/vietnam-labor-law-vbpl)

![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?logo=langchain&logoColor=white)
![Qwen3-14B](https://img.shields.io/badge/LLM-Qwen3--14B%20AWQ-7C3AED)
![vLLM](https://img.shields.io/badge/vLLM-self--host-30A2FF)
![Qdrant](https://img.shields.io/badge/Qdrant-DC244C?logo=qdrant&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker%20Compose-2496ED?logo=docker&logoColor=white)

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

1. Tạo branch từ `main`, đặt tên `feature/<việc>` hoặc `fix/<việc>`.
2. Viết commit bằng tiếng Anh theo dạng `<type>(<scope>): <mô tả>`, ví dụ
   `feat(retrieval): add hybrid search with RRF`. `type` là `feat`, `fix`, `docs`, `test`,
   `refactor` hoặc `chore`; `scope` là package hoặc vùng chạm tới.
3. Chạy `make lint test` (ruff và pytest offline, đúng tập CI chạy) và sửa cho tới khi qua.
4. Mở pull request vào `main`, mô tả thay đổi và cách đã kiểm tra.

## Giấy phép

Phát hành theo giấy phép [MIT](LICENSE).
