# Vietnam Labor Law Agentic RAG

[![CI](https://github.com/qhuyitb/vietnam-labor-law-agentic-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/qhuyitb/vietnam-labor-law-agentic-rag/actions/workflows/ci.yml)
[![MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

Hệ thống tra cứu và hỏi đáp pháp luật lao động Việt Nam. Câu trả lời dẫn tới văn bản, Điều hoặc Khoản để người đọc đối chiếu. Khi chưa đủ căn cứ, hệ thống có thể hỏi lại hoặc liệt kê văn bản liên quan. Kết quả phục vụ tra cứu và không thay thế tư vấn pháp lý.

![Sơ đồ kiến trúc hệ thống](docs/img/architecture.svg)

- LangGraph điều phối truy xuất, lọc hiệu lực theo thời điểm, đánh giá ngữ cảnh và kiểm tra trích dẫn.
- BGE-M3 và Qdrant hỗ trợ tìm kiếm kết hợp từ khóa và ngữ nghĩa. PostgreSQL lưu dữ liệu tra cứu, Redis hỗ trợ bộ nhớ đệm và hạn mức.
- Backend FastAPI và giao diện Next.js dùng tiếng Việt. Mô hình mặc định là Qwen3-14B-AWQ qua endpoint tương thích OpenAI.

## Chạy trên máy local

Cần Python 3.12+, Docker Compose v2, Node.js 22.18+ và một endpoint vLLM có hỗ trợ gọi công cụ. Các lệnh dưới đây lấy dữ liệu từ [dataset công khai trên Hugging Face](https://huggingface.co/datasets/qhuyisthebest/vietnam-labor-law-vbpl), không cần token để tải.

```bash
make setup
make data-pull
make metadata-pull
make migrate
SNAPSHOT_DATE=2026-12-06 make process knowledge load-db
```

`make data-pull` tải dữ liệu gốc `snapshot-2026-12-06` và khôi phục chỉ mục Qdrant `index-2026-12-06-v2`. Chỉ mục này có 33.325 điểm. Hãy đánh chỉ mục lại khi đổi dữ liệu hoặc thay đổi bước tiền xử lý làm thay đổi tập chunk.

Trong `.env`, đặt `LLM_BASE_URL`, `LLM_MODEL` và `LLM_API_KEY` theo endpoint của bạn. Cài thêm phụ thuộc cho embedding và rerank, rồi chạy API trong một terminal.

```bash
.venv/bin/pip install -e ".[models]" -c constraints.txt
make llm-check
make api
```

Trong terminal khác, chạy giao diện rồi mở [localhost:3000](http://localhost:3000).

```bash
cd web
npm ci
cp .env.example .env.local
npm run dev
```

- [Hướng dẫn chạy và xử lý sự cố](docs/huong-dan-chay.md)
- [Bản đồ mã nguồn](src/lawrag/README.md)
- [API](src/lawrag/api/README.md)
- [Giao diện](web/README.md)

## Đánh giá

Trên tập 150 câu tiếng Việt, 30 câu mỗi nhóm, Agent đạt **77,6 ± 1,4%** đúng tổng hợp. RAG truy xuất hybrid và rerank một lượt đạt **61,2 ± 0,6%**. Mỗi cấu hình chạy năm lượt với cùng Qwen3-14B-AWQ và chỉ mục `2026-12-06-v2`. RAG một lượt đạt điểm cao hơn ở nhóm câu nhiều bước (94,7% so với 82,7%). [Tập câu hỏi và cấu hình chia tập](data/testset/) · [Cách chạy bộ đánh giá](src/lawrag/eval/README.md).

## Đóng góp

Mở issue khi có lỗi hoặc đề xuất. Khi báo lỗi tra cứu, hãy kèm số hiệu văn bản, Điều/Khoản, thời điểm áp dụng và cách tái hiện bằng dữ liệu mẫu. Chạy `make lint test` trước khi mở PR. Nếu sửa giao diện, chạy thêm `npm run lint` và `npm test` trong `web/`.

## Giấy phép

Mã nguồn dùng giấy phép [MIT](LICENSE). Dữ liệu văn bản pháp luật lấy từ [Cơ sở dữ liệu quốc gia về văn bản pháp luật](https://vbpl.vn/) và có thông tin sử dụng đi kèm trong [dataset card](https://huggingface.co/datasets/qhuyisthebest/vietnam-labor-law-vbpl).
