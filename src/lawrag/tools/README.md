# `tools` — 8 tool của Agent

**Trạng thái: chưa cài đặt.** Thuộc GĐ 4 trong `TODO.md` (tuần 7–10).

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
