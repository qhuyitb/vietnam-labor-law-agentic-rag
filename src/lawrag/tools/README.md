# `tools` — 8 tool của Agent

**Trạng thái: đang cài đặt** (GĐ 4 trong `TODO.md`). Sáu retrieval tools đã có; `calculate` đã có. `check_source` còn chờ phần `vbpl/lookup.py` theo TODO.

Tool là thứ Agent **tự quyết định** gọi hay không. Khác với node, là bước bắt buộc của graph.
Mọi bước bảo đảm độ tin cậy phải là node, không được cài thành tool: nếu để LLM tự chọn thì chính
những bước quan trọng nhất sẽ bị bỏ qua.

## Module

| Module | Trạng thái | Việc |
|---|---|---|
| `base.py` | có | `ToolContext` (engine PostgreSQL, retriever; thiếu thứ nào thì `ToolUnavailableError` nói rõ lệnh cần chạy; bảng tra số hiệu chuẩn hóa và tên không dấu dựng một lần). Hợp đồng đầu ra chung: `Passage` (một đoạn điều luật, dựng được từ chunk Qdrant lẫn từ Điều/Khoản PostgreSQL, cùng chuỗi trích dẫn với `Chunk.citation`, hiệu lực văn bản và Điều, văn bản thay thế, Khoản đã chết) và `DocumentInfo`. |
| `refs.py` | có | Tách `ref`: id nội bộ (`139264:25:2`), số hiệu đầy đủ, số hiệu thiếu ký hiệu (`145/2020`), số Điều (cả La Mã), số Khoản; `normalize_doc_num` cho số hiệu viết lệch (`Ð`, dấu cách, gạch dài, gõ không dấu `ND-CP`, chữ thường); số hiệu và chữ "Điều"/"Khoản" không phân biệt hoa thường, nhận cả gõ không dấu; `expand_abbreviations` bung viết tắt hay gặp (BLLĐ, BHXH, ATVSLĐ, NĐ, TT...) thành phần đầu tên văn bản. |
| `get_document.py` | có | Tra theo số hiệu, tên văn bản (không dấu; tên trùng nhiều phiên bản thì chọn bản duy nhất còn hiệu lực và ghi chú bản cũ) hoặc id; số Điều/Khoản truyền ở tham số riêng hoặc trong `ref`. Tên đọc được cả khi kèm "của", "năm 2019" (năm dùng để lọc) hoặc gõ dạng NFD; số hiệu đủ không khớp thì lùi về `số/năm` và ghi chú. Điều/Khoản trả nguyên văn (tùy chọn kèm Điều cha, Điều liền kề); hỏi Khoản không có trong Điều thì `found=False` kèm danh sách Khoản hiện có (chỉ Điều không tách Khoản mới trả cả Điều); chỉ văn bản thì trả mục lục kèm hiệu lực từng Điều (tối đa 80); khớp nhiều văn bản thì trả tối đa 5 ứng viên, còn hiệu lực xếp trước; không có thì gợi ý `check_source`. |
| `search_legal.py` | có | Gọi `Retriever.search()` để tìm dense+sparse, gộp RRF và rerank; nhận `RetrievalFilters`, số lượng tối đa; trả `Passage` và số hiệu bị ẩn bởi lọc hiệu lực để Agent biết cần kiểm tra trạng thái. |
| `keyword_search.py` | có | Gọi tìm sparse thuần qua `Retriever.keyword_only()`; giữ nhận diện số hiệu/số Điều, lọc hiệu lực và cảnh báo số hiệu bị ẩn; trả `Passage`. |
| `get_related_documents.py` | có | Phân giải số hiệu/tên/id dùng chung; tra cạnh đã lưu theo mã `referenceType` tùy chọn và chiều `in`/`out`; trả ứng viên khi văn bản chưa phân giải duy nhất. |
| `lookup_definition.py` | có | Tra khớp chính xác sau chuẩn hóa dấu/hoa thường trong bảng `definitions`, có thể giới hạn theo văn bản; trả định nghĩa cùng `Passage` nguồn ở Điều/Khoản. |
| `resolve.py` | có | Dùng chung cho tool đọc PostgreSQL: `resolve_document` (chọn văn bản từ `ref`: id, số hiệu đủ/thiếu, tên; một kết quả, danh sách ứng viên hoặc không có) để cùng một chữ ra cùng một văn bản ở mọi tool; `related_docs` đọc `doc_relations` theo chiều và mã, văn bản ngoài kho trả id kèm link vbpl.vn. |
| `calculate.py` | có | Tính biểu thức bằng bộ đánh giá AST theo danh sách trắng (số, biến, `+ - * / **`, ngoặc, `min`, `max`, `round`, `floor`), **không dùng `eval`**. `%` sau số hoặc biến là phần trăm (`150%` = 1,5), không có chia lấy dư; nhận `×`, `÷`, `−`. Tính bằng `Decimal` (0,1 + 0,2 = 0,3; `round` làm tròn nửa lên). Chặn số mũ, độ lớn kết quả, độ dài và độ phức tạp biểu thức. Bắt buộc `passage_id` của đoạn chứa công thức, trả kèm `doc_id`, kết quả dạng số và dạng chữ, các bước thay số. Lỗi trả trong `error` để Agent sửa và gọi lại. |
| `get_document_status.py` | có | Ba lớp hiệu lực: nguồn ghi, pipeline suy ra (`superseded_by_doc_id`, hiệu lực riêng Điều/Khoản), và nhãn tổng hợp `status` (`superseded` thắng nguồn). Hiệu lực một Điều/Khoản (Khoản đã chết, `effective_status`), sự kiện trong history, văn bản sửa đổi (10), thay thế (12), bãi bỏ (1), đình chỉ (5, 11), đính chính (6). Cờ mâu thuẫn nguồn đưa vào thông báo để Agent nói rõ, không tự phân xử; có cạnh bãi bỏ/thay thế mà không suy ra `superseded` (văn bản tác động ngoài kho...) thì thông báo cũng nêu ra. Sự kiện giữ 30 cái mới nhất, cắt thì báo `x/y`; id Khoản tra thẳng bảng `clauses`; Khoản không tồn tại thì `found=False` và trả hiệu lực cấp Điều. |

Mỗi tool là hàm thuần `tool(ctx, input) -> output` với input/output là pydantic model. Node
`agent_retrieve` sẽ bọc chúng thành tool của LangChain.

## Bộ 8 tool

| Nhóm | Tool | Việc |
|---|---|---|
| Tìm kiếm | `search_legal(query, filters, top_k)` | Hybrid + rerank + lọc metadata. Mặc định cho phần lớn câu hỏi. |
| | `keyword_search(query, top_k)` | BM25 thuần, dùng khi cần khớp chính xác số hiệu hoặc thuật ngữ. |
| Tra cứu | `get_document(ref, include_parent, include_neighbors)` | Lấy nguyên văn. `ref` nhận cả id nội bộ lẫn số hiệu người dùng nhập. |
| | `get_document_status(ref)` | Trạng thái hiệu lực, lịch sử sửa đổi, văn bản thay thế. |
| | `get_related_documents(ref, relation, direction)` | Đi theo quan hệ văn bản. Là trục của multi-hop. |
| | `lookup_definition(term, scope)` | Tra thuật ngữ trong điều "Giải thích từ ngữ". |
| | `check_source(ref)` | **Chỉ gọi khi `get_document` không thấy.** Tìm trên vbpl.vn xem văn bản có tồn tại không, trả về link. Không tải, không nạp lúc chạy. Không tự gửi request: gọi `vbpl/lookup.py`, test dùng fake của `vbpl/`. |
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

## Cách chạy

Tool chạy bên trong Agent, không có lệnh `make` riêng. Cần PostgreSQL đã nạp kho:

```bash
make up && make migrate && make load-db
```

Gọi thử trong Python:

```python
from lawrag.config import get_settings
from lawrag.storage.db import make_engine
from lawrag.tools.base import ToolContext
from lawrag.tools.get_document import GetDocumentInput, get_document
from lawrag.tools.get_document_status import GetDocumentStatusInput, get_document_status

ctx = ToolContext(engine=make_engine(get_settings().postgres_dsn))
get_document(ctx, GetDocumentInput(ref="Điều 25 khoản 2 45/2019/QH14"))
get_document_status(ctx, GetDocumentStatusInput(ref="27/2014/NĐ-CP"))
```

## Test

```bash
.venv/bin/pytest tests/tools -q
```

`test_retrieval_tools.py` dùng Qdrant in-memory và embedder/reranker giả; các bài kiểm tra quan hệ và định nghĩa dùng SQLite trong bộ nhớ. Không cần Docker, API thật, GPU hoặc Langfuse.

`test_calculate.py` không cần cơ sở dữ liệu: ba tình huống làm thêm giờ (Điều 98), trợ cấp thôi việc (Điều 46, tháng lẻ theo NĐ 145/2020), phép năm theo thâm niên (Điều 114), và các biểu thức phải bị từ chối. Các tool còn lại chạy offline trên SQLite trong bộ nhớ, kho mẫu dựng bằng ORM ở `tests/tools/fakes.py` (gồm số hiệu
viết lệch như nguồn, văn bản bị thay thế, Khoản đã hết hiệu lực).

