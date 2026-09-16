# `tools` — 8 tool của Agent

**Trạng thái: đủ 8 tool, test offline** (GĐ 4 trong `TODO.md`). Chưa chạy với BGE-M3, Qdrant
và PostgreSQL thật.

## Các module

| Module | Việc |
|---|---|
| `base.py` | `ToolContext` (retriever, phiên PostgreSQL, gateway, cấu hình — tiêm từ ngoài để test không cần Docker) và `Passage`, hợp đồng đầu ra chung của mọi tool. |
| `documents.py` | Dùng chung cho bốn tool tra cứu: `resolve_document` phân giải `ref` (id, số hiệu đầy đủ, số hiệu thiếu ký hiệu, tên bỏ dấu; nhiều khớp thì trả ứng viên), dựng `Passage` từ dòng `articles` / `clauses`, `citation_for` cùng định dạng với `Chunk.citation`. |
| `search_legal.py` | Hybrid + rerank + lọc (`validity`, `doc_types`, `doc_nums`); nối dạng đầy đủ của từ viết tắt vào truy vấn trước khi tìm. |
| `keyword_search.py` | Chỉ nhánh sparse, số hiệu trong câu thành lọc cứng, số Điều đẩy lên đầu. |
| `get_document.py` | Nguyên văn Điều / Khoản; không nêu Điều thì trả mục lục; `include_parent`, `include_neighbors`; không thấy thì gợi ý `check_source`. |
| `get_document_status.py` | Hiệu lực hai cấp, sự kiện `article_status`, văn bản sửa đổi / thay thế / bãi bỏ / đình chỉ (chiều vào mã 10 / 12 / 1 / 5+11); trả nguyên cờ `validity_conflict`. |
| `get_related_documents.py` | Quan hệ theo nhóm mã (`guidance` 9, `amendment` 10, `replacement` 12, `repeal` 1, `suspension` 5+11, `consolidation` 7, `citation` 3/4/8/14), chiều `in` / `out` / `both`; đánh dấu văn bản chưa nạp (`in_corpus=False`). |
| `lookup_definition.py` | Khớp `term_normalized` đúng rồi mới chứa chuỗi; giới hạn theo `doc_id`; định nghĩa còn hiệu lực lên trước. |
| `check_source.py` | Kho có thì không gọi mạng; không thì hỏi `POST /doc/all` theo từ khóa, trả `exists_not_loaded` kèm link, `not_found`, hoặc `unavailable`. Không tải, không nạp. |
| `calculate.py` | Bộ đánh giá biểu thức số học bằng AST với danh sách trắng, không `eval`; kết quả kèm các bước và `doc_id` điều luật chứa công thức. |
| `registry.py` | `SPECS` (tên, mô tả cho LLM, schema, hàm chạy), `run_tool(ctx, name, args)` là đường gọi chung, `build_tools(ctx)` bọc 8 tool thành `StructuredTool`. |

## Cách dùng

```python
from lawrag.tools.base import ToolContext
from lawrag.tools.registry import build_tools, run_tool

ctx = ToolContext(settings, retriever=Retriever.from_settings(settings),
                  session_factory=sessionmaker(create_engine(settings.postgres_dsn)),
                  gateway=GatewayClient(settings))
result = run_tool(ctx, "get_document", {"ref": "45/2019/QH14", "article_number": "98"})
llm_with_tools = llm.bind_tools(build_tools(ctx))   # cho vòng ReAct
```

Tool chỉ đọc: Qdrant qua `Retriever`, PostgreSQL qua `session_factory` (bảng nạp bằng
`make load-db`), vbpl.vn qua `gateway` chỉ trong `check_source`. Mọi lỗi nghiệp vụ (không thấy
văn bản, biểu thức sai) trả trong `message` / `error` của kết quả để Agent đọc và sửa lời gọi;
chỉ thiếu cấu hình (`ToolUnavailableError`) mới ném ra ngoài.

Tool là thứ Agent **tự quyết định** gọi hay không. Khác với node, là bước bắt buộc của graph.
Mọi bước bảo đảm độ tin cậy phải là node, không được cài thành tool: nếu để LLM tự chọn thì chính
những bước quan trọng nhất sẽ bị bỏ qua.

## Bộ 8 tool

| Nhóm | Tool | Việc |
|---|---|---|
| Tìm kiếm | `search_legal(query, filters, top_k)` | Hybrid + rerank + lọc metadata. Mặc định cho phần lớn câu hỏi. |
| | `keyword_search(query, top_k)` | BM25 thuần, dùng khi cần khớp chính xác số hiệu hoặc thuật ngữ. |
| Tra cứu | `get_document(ref, include_parent, include_neighbors)` | Lấy nguyên văn. `ref` nhận cả id nội bộ lẫn số hiệu người dùng nhập. |
| | `get_document_status(ref)` | Trạng thái hiệu lực, lịch sử sửa đổi, văn bản thay thế. |
| | `get_related_documents(ref, relation, direction)` | Đi theo quan hệ văn bản. Là trục của multi-hop. |
| | `lookup_definition(term, scope)` | Tra thuật ngữ trong điều "Giải thích từ ngữ". |
| | `check_source(ref)` | **Chỉ gọi khi `get_document` không thấy.** Tìm trên vbpl.vn xem văn bản có tồn tại không, trả về link. Không tải, không nạp lúc chạy. |
| Tính toán | `calculate(expression, variables)` | Nhận biểu thức và tham số, tính bằng bộ đánh giá AST an toàn. **Không dùng `eval`.** |

## Vì sao chỉ 8 tool

Số tool càng nhiều thì mô hình 14B càng dễ chọn sai. Các chức năng gần nhau được gộp bằng tham số
thay vì tách thành tool riêng: `get_document` gộp luôn việc phân giải số hiệu,
`get_document_status` gộp kiểm tra hiệu lực với lịch sử phiên bản.

## Tool thiết kế tổng quát, không riêng cho lao động

Cả 8 tool thao tác trên cấu trúc chung của văn bản quy phạm pháp luật Việt Nam. Tính đặc thù lao
động nằm ở ba chỗ khác: kho dữ liệu chỉ chứa văn bản lao động, ví dụ few-shot trong prompt lấy từ
tình huống lao động, và bộ kiểm thử. Metadata có sẵn trường `domain` để mở rộng lĩnh vực chỉ cần
thêm điều kiện lọc.

## Hợp đồng đầu ra

Mỗi tool trả về kết quả có cấu trúc gồm `doc_id`, số hiệu, vị trí điều khoản, nguyên văn và trạng
thái hiệu lực, để node `verify_citations` phía sau đối chiếu được. Riêng `calculate` trả kèm
`doc_id` của điều luật chứa công thức.

## Test

```bash
.venv/bin/pytest tests/tools -q
```

`calculate` có test cho ba tình huống lao động (Điều 98, 46, 114) và một danh sách biểu thức phải
bị chặn (`__import__`, thuộc tính, chỉ số, lambda, chuỗi, số mũ lớn). Bảy tool còn lại chạy trên
`tests/tools/conftest.py`: retriever giả của `tests/retrieval/fakes.py` trên Qdrant in-memory,
SQLite nạp bằng `processing/loader.py` từ kho mẫu của `tests/processing/test_knowledge.py`, và
gateway giả chỉ có `list_documents`.
