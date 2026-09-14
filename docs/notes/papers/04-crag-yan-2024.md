# CRAG — Yan và cộng sự, 2024

*Corrective Retrieval Augmented Generation*, [arXiv:2401.15884](https://arxiv.org/abs/2401.15884)

## Bài toán

Một câu hỏi mà RAG trước đó không trả lời được: **hệ thống hành xử ra sao khi truy xuất sai?**
Nếu bộ truy xuất trả về đoạn lạc đề, mô hình sinh vẫn cắm đầu viết câu trả lời dựa trên đoạn đó.

## Ý chính

Thêm một **bộ đánh giá truy xuất** nhẹ, chấm chất lượng tập đoạn lấy về rồi kích hoạt một trong ba
hành động sửa chữa.

Bộ đánh giá là **T5-large 0,77 tỷ tham số** được fine-tune, trả điểm liên quan trong khoảng −1 đến
1 cho mỗi cặp (câu hỏi, tài liệu). Nhẹ hơn hẳn mô hình sinh, nên chạy thêm không tốn mấy.

Ba hành động theo hai ngưỡng:

| Nhãn | Điều kiện | Hành động |
|---|---|---|
| **Correct** | có ít nhất một tài liệu vượt ngưỡng trên | Tinh lọc chính các tài liệu đó rồi dùng |
| **Incorrect** | mọi tài liệu dưới ngưỡng dưới | Bỏ hết, thay bằng kết quả tìm kiếm web |
| **Ambiguous** | nằm giữa hai ngưỡng | Dùng cả tri thức đã tinh lọc lẫn kết quả web |

Ngưỡng là siêu tham số theo bộ dữ liệu, ví dụ PopQA dùng (0,59; −0,99), Biography dùng (0,95; −0,91).

**Thuật toán tinh lọc decompose-then-recompose** gồm ba bước: cắt tài liệu thành các dải tri thức
nhỏ một đến vài câu; chấm từng dải bằng chính bộ đánh giá và bỏ dải dưới ngưỡng −0,5, giữ 5 dải
tốt nhất; rồi ghép lại theo đúng thứ tự gốc. Mục đích là loại phần nhiễu ngay trong một tài liệu
đúng chủ đề.

Khi phải tìm web, ChatGPT rút tối đa ba từ khóa từ câu hỏi rồi gọi Google Search API, lấy 5 URL
đầu và ưu tiên Wikipedia.

## Kết quả

| Bộ dữ liệu | CRAG | Self-CRAG | Baseline tốt nhất |
|---|---|---|---|
| PopQA | 59,3 | **61,8** | Self-RAG 54,9 |
| Biography (FactScore) | 74,1 | **86,2** | Self-RAG 81,2 |
| PubHealth | **75,6** | 74,8 | SAIL 69,2 |
| ARC-Challenge | 54,8 | 67,2 | Self-RAG 67,3 |

Điểm quan trọng: CRAG cắm được vào các hệ RAG khác nhau, và ghép với Self-RAG thì cộng hưởng.

## Hạn chế (nguyên văn tóm ý)

Các tác giả nhận ba điểm: phát hiện và sửa tri thức sai chính xác hơn vẫn cần nghiên cứu thêm;
**bắt buộc phải fine-tune một bộ đánh giá truy xuất**; và **tìm kiếm web có thể mang thiên lệch và
nhiễu vào câu trả lời** vì chất lượng nguồn trên mạng rất khác nhau.

## Áp dụng vào đồ án

CRAG là bài **ảnh hưởng nhiều nhất** tới thiết kế của đề tài, và cũng là bài mà đề tài sửa nhiều
nhất.

**Phần giữ nguyên.** Node 7 `grade_context` chấm ba mức đúng theo tinh thần Correct / Ambiguous /
Incorrect, mỗi mức một hành động sửa chữa ở node 8 `expand_or_rewrite`. Đề cương mục 3.3 đã ghi
rõ ba mức là đủ, mơ hồ, và không dùng được.

**Ba chỗ sửa, đều có lý do:**

| CRAG gốc | Đề tài | Vì sao |
|---|---|---|
| Nhánh Incorrect chuyển sang **tìm kiếm web** | Đổi chiến lược truy xuất trong kho: đổi tool, nới điều kiện lọc, mở rộng phạm vi văn bản | Căn cứ pháp lý không được lấy ngoài nguồn chính thống. Đúng hạn chế thứ ba mà chính bài báo nêu. |
| Bộ đánh giá là T5-large **fine-tune riêng** | Dùng chính LLM với structured output, và **bỏ qua hẳn khi điểm rerank đã vượt ngưỡng tin cậy** | Không đủ thời gian và dữ liệu để fine-tune bộ đánh giá. Bỏ qua khi điểm cao giúp một câu hỏi thường chỉ tốn 3 đến 4 lượt gọi LLM. |
| Không có khái niệm văn bản hết hiệu lực | Thêm node 5 `filter_validity` **trước** khi chấm ngữ cảnh | Một đoạn đúng chủ đề nhưng thuộc văn bản đã hết hiệu lực là sai, mà bộ đánh giá kiểu CRAG không nhìn ra. Đây là đóng góp riêng cho miền pháp luật. |

**Thuật toán decompose-then-recompose thì không áp dụng.** Lý do: CRAG phải cắt nhỏ vì tài liệu
Wikipedia dài và trộn nhiều chủ đề. Kho của mình đã chunk theo đơn vị Điều, bản thân nó là đơn vị
ngữ nghĩa trọn vẹn do chính nhà làm luật chia. Cắt nhỏ thêm chỉ làm vỡ điều luật và hỏng trích dẫn.
Nếu muốn nhắc trong báo cáo thì nói đúng như vậy: **việc tinh lọc đã được làm ở khâu chunking**.

Ngoài ra, **tool `check_source` là phiên bản pháp lý của nhánh web search**: khi kho không có văn
bản, thay vì tìm ra ngoài, hệ thống chỉ kiểm tra trên vbpl.vn xem văn bản có tồn tại không rồi nói
thẳng là kho còn thiếu.

## Nói gì khi bảo vệ

Nếu bị hỏi "CRAG có tìm web, sao bỏ": vì đó chính là hạn chế mà tác giả CRAG tự nêu, và trong miền
pháp luật thì nguồn thứ cấp không trích dẫn được. Đề tài thay bằng đổi chiến lược truy xuất trong
kho, cộng một tool kiểm tra nguồn chính thống để biết kho thiếu hay văn bản không tồn tại.
