# Tóm tắt 5 bài nền tảng

Mỗi bài một file, gồm: bài toán, ý chính, kết quả có số, hạn chế, và **phần áp dụng vào đồ án**
chỉ rõ bài đó vào node nào, chỗ nào mình giữ nguyên, chỗ nào mình sửa và vì sao.

| # | Bài | Năm | Vào đâu trong hệ thống |
|---|---|---|---|
| [1](01-rag-lewis-2020.md) | RAG (Lewis) | 2020 | Nền móng. Bản cơ sở truy xuất một lần, cũng là baseline số 3 |
| [2](02-react-yao-2023.md) | ReAct (Yao) | 2023 | Node 4 `agent_retrieve` |
| [3](03-self-rag-asai-2024.md) | Self-RAG (Asai) | 2024 | Node 7 `grade_context`, node 11 `self_critique` |
| [4](04-crag-yan-2024.md) | CRAG (Yan) | 2024 | Node 7 `grade_context`, node 8 `expand_or_rewrite` |
| [5](05-adaptive-rag-jeong-2024.md) | Adaptive-RAG (Jeong) | 2024 | Node 2 `route`, node 3 `plan` |

## Mạch phát triển, để viết phần khảo sát của báo cáo

Năm bài này không rời rạc, chúng vá lần lượt các lỗ hổng của nhau:

1. **RAG 2020** dựng nền: kiến thức để ngoài mô hình, cập nhật bằng cách thay dữ liệu. Nhưng truy
   xuất đúng một lần và không biết mình sai.
2. **ReAct 2023** cho mô hình chủ động gọi công cụ nhiều lần thay vì nhận ngữ cảnh thụ động. Xóa
   gần hết việc bịa, nhưng vẫn không đánh giá được chất lượng thứ lấy về.
3. **Self-RAG 2024** dạy mô hình tự chấm mức liên quan và mức bám ngữ cảnh. Đổi lại phải huấn luyện.
4. **CRAG 2024** hỏi thẳng câu chưa ai hỏi: nếu truy xuất sai thì làm gì. Trả lời bằng ba mức và
   ba hành động sửa chữa, nhưng nhánh sửa chữa nặng nhất lại là tìm kiếm web.
5. **Adaptive-RAG 2024** chỉ ra rằng không phải câu hỏi nào cũng cần cùng một lượng công, và định
   tuyến theo độ phức tạp tiết kiệm được nhiều bước.

## Bốn chỗ đề tài đi xa hơn cả năm bài

Đây là phần nên nhấn trong báo cáo, vì không bài nào trong năm bài có:

1. **Lọc hiệu lực hai cấp** (node 5). Cả năm bài đều coi kho tri thức là tĩnh và đúng. Văn bản
   pháp luật thì có văn bản đã hết hiệu lực, và có Điều bị bãi bỏ trong văn bản vẫn còn hiệu lực.
   Một đoạn đúng chủ đề nhưng hết hiệu lực là câu trả lời sai, mà không bộ đánh giá ngữ cảnh nào
   trong năm bài nhìn ra được.
2. **Kiểm tra trích dẫn tất định** (node 10). Self-RAG chấm mức bám ngữ cảnh bằng chính mô hình.
   Đề tài đối chiếu từng trích dẫn với ngữ cảnh bằng mã nguồn, không dùng LLM, nên không phụ thuộc
   vào phán đoán của mô hình.
3. **Thay nhánh web search của CRAG bằng đổi chiến lược truy xuất trong kho**, cộng tool
   `check_source` chỉ kiểm tra trên nguồn chính thống. Chính tác giả CRAG nêu thiên lệch của nguồn
   web là hạn chế.
4. **Tách bạch tool và node.** ReAct để mô hình tự do chọn hành động. Đề tài bắt buộc các bước bảo
   đảm độ tin cậy phải chạy, không cho Agent bỏ qua, vì nếu để LLM tự chọn thì chính những bước
   quan trọng nhất sẽ bị bỏ.

## Ba điều mượn được mà chưa đưa vào TODO

- **Trọng số chỉnh lúc chạy** của Self-RAG: trong hệ của mình tương đương ngưỡng điểm rerank quyết
  định bỏ qua node 7, nên đọc từ cấu hình chứ không hard-code.
- **Đo riêng độ chính xác của node `route`** theo cách Adaptive-RAG đánh giá bộ phân loại, dùng
  nhãn 5 nhóm của bộ kiểm thử làm nhãn độ phức tạp.
- **Báo cáo số bước, không chỉ báo cáo độ chính xác.** Giá trị của định tuyến nằm ở chi phí.
