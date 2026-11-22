# `tools` — 8 tool của Agent

**Trạng thái: bảy tool tra cứu đã có** (GĐ 4 trong `TODO.md`): `search_legal`, `keyword_search`,
`get_document`, `get_document_status`, `get_related_documents`, `lookup_definition`. `calculate`
cũng đã có. `check_source` chỉ tra metadata số hiệu hoặc tên văn bản trên vbpl.vn sau khi
`get_document` không tìm thấy văn bản; tool không tải hoặc nạp nội dung.

Tool là thứ Agent **tự quyết định** gọi hay không. Khác với node, là bước bắt buộc của graph.
Mọi bước bảo đảm độ tin cậy phải là node, không được cài thành tool: nếu để LLM tự chọn thì chính
những bước quan trọng nhất sẽ bị bỏ qua.

## Module

| Module | Trạng thái | Việc |
|---|---|---|
| `base.py` | có | `ToolContext` (engine PostgreSQL, retriever, gateway VBPL tùy chọn; tài nguyên không dùng thì không cần cấu hình; thiếu tài nguyên bắt buộc thì báo `ToolUnavailableError` kèm lệnh cần chạy; bảng tra số hiệu chuẩn hóa và tên không dấu dựng một lần). Hợp đồng đầu ra chung: `Passage` (một đoạn điều luật, dựng được từ chunk Qdrant lẫn từ Điều/Khoản PostgreSQL, cùng chuỗi trích dẫn với `Chunk.citation`, hiệu lực văn bản và Điều, văn bản thay thế, Khoản đã chết) và `DocumentInfo`. `Passage.issue_date` (ngày ban hành của văn bản; `generate` ghi vào nhãn đoạn để mô hình áp quy tắc 8 "cùng cấp thì ban hành sau", `filter_validity` không dùng). `Passage.generated_title` / `generated_summary` là tiêu đề và tóm tắt do máy sinh cho Điều không có tên; chỉ dùng dựng `Passage.rerank_text` cho rerank, không đưa cho LLM sinh câu trả lời và không trích dẫn. `DocumentInfo.from_row` đổi id văn bản trong `validity_conflict_note` thành số hiệu (`readable_note`) và thêm `superseded_by_doc_num`, để Agent không nhận id nội bộ làm `ref`. |
| `refs.py` | có | Tách `ref`: id nội bộ (`139264:25:2`), số hiệu đầy đủ, số hiệu thiếu ký hiệu (`145/2020`), số Điều (cả La Mã), số Khoản; `normalize_doc_num` cho số hiệu viết lệch (`Ð`, dấu cách, gạch dài, gõ không dấu `ND-CP`, chữ thường); số hiệu và chữ "Điều"/"Khoản" không phân biệt hoa thường, nhận cả gõ không dấu; `expand_abbreviations` bung viết tắt hay gặp (BLLĐ, BHXH, ATVSLĐ, NĐ, TT...) thành phần đầu tên văn bản. |
| `get_document.py` | có | Tra theo số hiệu, tên văn bản (không dấu; tên trùng nhiều phiên bản thì chọn bản duy nhất còn hiệu lực và ghi chú bản cũ) hoặc id; số Điều/Khoản truyền ở tham số riêng hoặc trong `ref`. Tên đọc được cả khi kèm "của", "năm 2019" (năm dùng để lọc) hoặc gõ dạng NFD; số hiệu đủ không khớp thì lùi về `số/năm` và ghi chú. Điều/Khoản trả nguyên văn (tùy chọn kèm Điều cha, Điều liền kề); hỏi Khoản không có trong Điều thì `found=False` kèm danh sách Khoản hiện có (chỉ Điều không tách Khoản mới trả cả Điều); chỉ văn bản thì trả mục lục kèm hiệu lực từng Điều (tối đa 80); khớp nhiều văn bản thì trả tối đa 5 ứng viên, còn hiệu lực xếp trước; không có thì gợi ý `check_source`. |
| `resolve.py` | có | Dùng chung cho tool đọc PostgreSQL: `resolve_document` (chọn văn bản từ `ref`: id, số hiệu đủ/thiếu, tên; một kết quả, danh sách ứng viên hoặc không có) để cùng một chữ ra cùng một văn bản ở mọi tool; `related_docs` đọc `doc_relations` theo chiều và mã, ưu tiên quan hệ phả hệ/hướng dẫn, trả `(related, total, truncated)` và link cho văn bản ngoài kho. `external_names` đọc tên, số hiệu của văn bản ngoài kho cho `related_docs`. |
| `calculate.py` | có | Tính biểu thức bằng bộ đánh giá AST theo danh sách trắng (số, biến, `+ - * / **`, ngoặc, `min`, `max`, `round`, `floor`), **không dùng `eval`**. `%` sau số hoặc biến là phần trăm (`150%` = 1,5), không có chia lấy dư; nhận `×`, `÷`, `−`. Tính bằng `Decimal` (0,1 + 0,2 = 0,3; `round` làm tròn nửa lên). Chặn số mũ, độ lớn kết quả, độ dài và độ phức tạp biểu thức. Bắt buộc `passage_id` của đoạn chứa công thức, trả kèm `doc_id`, kết quả dạng số và dạng chữ, các bước thay số. Lỗi trả trong `error` để Agent sửa và gọi lại. Thêm `evaluate_condition` cho điều kiện của bảng trường hợp (`agent/calc_table.py`): nhận thêm phép so sánh `== != < <= > >=`, `and`, `or`, `not` (`%` đứng trước chúng vẫn là phần trăm) và hằng logic `true`/`false` (so sánh thì là 1/0); rỗng là luôn đúng; lỗi ném `UnsafeExpressionError`. Tool `calculate` vẫn từ chối so sánh. |
| `get_document_status.py` | có | Ba lớp hiệu lực: nguồn ghi, pipeline suy ra (`superseded_by_doc_id`, hiệu lực riêng Điều/Khoản), và nhãn tổng hợp `status` (`superseded` thắng nguồn). Hiệu lực một Điều/Khoản (Khoản đã chết, `effective_status`), sự kiện trong history, văn bản sửa đổi (10), thay thế (12), bãi bỏ (1), đình chỉ (5, 11), đính chính (6). Cờ mâu thuẫn nguồn đưa vào thông báo để Agent nói rõ, không tự phân xử; có cạnh bãi bỏ/thay thế mà không suy ra `superseded` (văn bản tác động ngoài kho...) thì thông báo cũng nêu ra. Sự kiện giữ 30 cái mới nhất, cắt thì báo `x/y`; id Khoản tra thẳng bảng `clauses`; Khoản không tồn tại thì `found=False` và trả hiệu lực cấp Điều. Câu "Đã bị … thay thế" luôn nêu số hiệu, kể cả khi `superseded_by_doc_id` suy từ câu chữ (không có cạnh mã 12, 74/126 văn bản bị thay thế trong kho). `passages` trả nguyên văn Điều hiệu lực của văn bản (tên "Hiệu lực thi hành"/"Hiệu lực và …"/"Hiệu lực của …", rồi tên có chữ "hiệu lực", rồi "Điều khoản thi hành" nói về hiệu lực; 1.385/2.156 văn bản có) và của tối đa hai văn bản trong kho đã thay thế, bãi bỏ nó, để câu trả lời về hiệu lực có đoạn trích dẫn được (metadata hiệu lực không trích được). |
| `search_legal.py` | có | Tìm ứng viên hybrid dense+sparse qua `Retriever` (mở rộng viết tắt chung ở tầng truy xuất); trả `Passage` và cảnh báo số hiệu bị lọc theo hiệu lực. Bộ lọc mô hình đặt được: `validity`, `doc_nums`, `doc_ids`, `level` (không có `domain`, `doc_types`, deviation #57). Lọc có chỉ định văn bản (`doc_nums`, `doc_ids`) mà ra 0 đoạn thì tìm lại một lần không có phần đó (`ToolFilters.relaxed`), ghi `relaxed_filters` và báo trong `message` (#56). Node graph chịu trách nhiệm rerank ứng viên một lần. |
| `keyword_search.py` | có | Tìm sparse để khớp số hiệu, số Điều và thuật ngữ; giữ bộ lọc hiệu lực và báo số hiệu bị ẩn. Nới bộ lọc chỉ định văn bản khi ra 0 đoạn như `search_legal`. |
| `get_related_documents.py` | có | Đi theo cạnh `doc_relations`, ưu tiên quan hệ phả hệ/hướng dẫn trước dẫn chiếu mở, lọc nhóm quan hệ và chiều `in`/`out`/`both`; trả `total` và `truncated` cùng danh sách bị giới hạn, link cho văn bản ngoài kho và ứng viên khi `ref` mơ hồ. Nhận cả id Điều/Khoản (passage_id, ví dụ `139264:98`) và quy về văn bản chứa nó, như `get_document`. Hỏi `replacement` hoặc `all` thì trả thêm `direct_replacement`: văn bản thay **trực tiếp** (`documents.replaced_directly_by_doc_id`, gồm cả quan hệ chỉ có trong câu chữ), không phụ thuộc `direction`, và nêu ở đầu `message` (trace q3-12 26/10: mô hình dùng `out` để tìm văn bản thay 90/2019 và nhận về văn bản 90/2019 đã thay). Văn bản ngoài kho có kèm số hiệu và tên lấy từ bảng `external_documents` (trước chỉ có id, trace q3-06 26/10: mô hình lấy id gọi `get_document` rồi `check_source`), và `message` nói rõ `get_document` không đọc được các văn bản này. |
| `lookup_definition.py` | có | Tra bảng `definitions`, ưu tiên khớp chính xác sau chuẩn hóa, chỉ dò chuỗi con khi không có khớp chính xác; mọi kết quả kèm `Passage` nguồn. |
| `check_source.py` | có | Chỉ gọi sau khi `get_document` không thấy; tra số hiệu đầy đủ, số hiệu thiếu ký hiệu hoặc cụm tên qua `vbpl/lookup.py`; trả tối đa 5 kết quả, xếp tên khớp nguyên văn rồi tiền tố rồi chuỗi con; giới hạn số trang, timeout và số lần thử bằng `CHECK_SOURCE_MAX_PAGES`, `CHECK_SOURCE_TIMEOUT_S`, `CHECK_SOURCE_MAX_RETRIES`. Phân biệt văn bản đã có trong kho, có trên vbpl.vn nhưng chưa nạp, không tìm thấy hoặc nguồn tạm lỗi. Chỉ trả metadata và link, không tải hoặc nạp văn bản. |

Mỗi tool là hàm thuần `tool(ctx, input) -> output` với input/output là pydantic model. Node
`agent_retrieve` sẽ bọc chúng thành tool của LangChain.

## Bộ 8 tool

| Nhóm | Tool | Việc |
|---|---|---|
| Tìm kiếm | `search_legal(query, filters, top_k)` | Hybrid dense+sparse + RRF + lọc metadata; trả ứng viên để graph rerank một lần. Mặc định cho phần lớn câu hỏi. |
| | `keyword_search(query, filters, top_k)` | Sparse thuần, dùng khi cần khớp chính xác số hiệu, số Điều hoặc thuật ngữ. |
| Tra cứu | `get_document(ref, include_parent, include_neighbors)` | Lấy nguyên văn. `ref` nhận cả id nội bộ lẫn số hiệu người dùng nhập. |
| | `get_document_status(ref)` | Trạng thái hiệu lực, lịch sử sửa đổi, văn bản thay thế. |
| | `get_related_documents(ref, relation, direction)` | Đi theo quan hệ văn bản. Là trục của multi-hop. |
| | `lookup_definition(term, scope)` | Tra thuật ngữ trong điều "Giải thích từ ngữ". |
| | `check_source(ref)` | Chỉ gọi sau khi `get_document` không thấy; kiểm tra số hiệu hoặc tên qua `vbpl/lookup.py`, trả link nếu văn bản có trên nguồn nhưng chưa nạp. Không tải hoặc nạp văn bản lúc chạy. |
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
from lawrag.retrieval.retriever import Retriever
from lawrag.tools.search_legal import SearchLegalInput, search_legal
from lawrag.tools.keyword_search import KeywordSearchInput, keyword_search
from lawrag.tools.get_related_documents import GetRelatedDocumentsInput, get_related_documents
from lawrag.tools.lookup_definition import LookupDefinitionInput, lookup_definition

settings = get_settings()
ctx = ToolContext(
    engine=make_engine(settings.postgres_dsn),
    retriever=Retriever.from_settings(settings),
)
get_document(ctx, GetDocumentInput(ref="Điều 25 khoản 2 45/2019/QH14"))
get_document_status(ctx, GetDocumentStatusInput(ref="27/2014/NĐ-CP"))
search_legal(ctx, SearchLegalInput(query="làm thêm giờ vào ban đêm"))
keyword_search(ctx, KeywordSearchInput(query="Điều 98 Bộ luật Lao động"))
get_related_documents(ctx, GetRelatedDocumentsInput(ref="45/2019/QH14", relation="guidance"))
lookup_definition(ctx, LookupDefinitionInput(term="người lao động"))
```

Prompt chọn tool và ví dụ few-shot theo tình huống lao động: `../agent/prompts/agent_retrieve.md`.
Node ReAct `agent_retrieve` gọi cả 8 tool qua `agent/toolbox.py` (schema cho tool calling, Observation
rút gọn, lỗi tool trả lại cho mô hình).

## Test

```bash
.venv/bin/pytest tests/tools -q
```

`test_calculate.py` không cần cơ sở dữ liệu: ba tình huống làm thêm giờ (Điều 98), trợ cấp thôi việc (Điều 46, tháng lẻ theo NĐ 145/2020), phép năm theo thâm niên (Điều 114), và các biểu thức phải bị từ chối. Các tool PostgreSQL chạy offline trên SQLite trong bộ nhớ, dữ liệu tổng hợp ở `tests/tools/fakes.py`; truy xuất chạy trên Qdrant in-memory với embedder/reranker giả. Không test nào sửa hay chạy trên nguyên văn luật trong kho thật.

