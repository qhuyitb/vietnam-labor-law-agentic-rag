# RAG — Lewis và cộng sự, NeurIPS 2020

*Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*, [arXiv:2005.11401](https://arxiv.org/abs/2005.11401)

## Bài toán

Mô hình ngôn ngữ lưu kiến thức trong chính trọng số của nó. Ba hệ quả: không truy cập chính xác
được một sự kiện cụ thể, không nói được lấy thông tin từ đâu, và muốn cập nhật kiến thức thì phải
huấn luyện lại. Bài báo gọi hai vấn đề sau là **provenance** và **updating world knowledge**, và
đây đúng là hai vấn đề nặng nhất của miền pháp luật.

## Ý chính

Ghép hai loại bộ nhớ: **bộ nhớ tham số** là mô hình sinh đã huấn luyện sẵn, và **bộ nhớ phi tham
số** là một chỉ mục vector của Wikipedia truy cập qua bộ truy xuất dense. Bộ truy xuất lấy top-K
đoạn liên quan, mô hình sinh đọc câu hỏi cùng các đoạn đó rồi sinh câu trả lời.

Hai biến thể khác nhau ở chỗ lấy tổng xác suất trên các đoạn ở mức nào:

| Biến thể | Cách lấy tổng | Hệ quả |
|---|---|---|
| RAG-Sequence | Cả câu trả lời dùng chung một đoạn, lấy tổng trên K đoạn ở mức chuỗi | Nhất quán, hợp với câu trả lời có một nguồn |
| RAG-Token | Mỗi token có thể dựa trên một đoạn khác nhau | Hợp khi câu trả lời phải gom nhiều nguồn |

## Cấu hình và kết quả

Bộ truy xuất là DPR, bộ sinh là BART-large 400 triệu tham số. Điểm đáng chú ý về mặt kỹ thuật:
**bộ mã hóa tài liệu và chỉ mục bị đóng băng**, chỉ bộ mã hóa câu hỏi và bộ sinh được huấn luyện.
Lý do rất thực tế: mã hóa lại toàn bộ chỉ mục sau mỗi bước huấn luyện là quá tốn.

| Mô hình | NQ | TriviaQA | WebQuestions | CuratedTrec |
|---|---|---|---|---|
| T5-11B | 34,5 | | 50,1 | 37,4 |
| REALM | 40,4 | | | 40,7 |
| DPR | 41,5 | 57,9 | | 41,1 |
| RAG-Token | 44,1 | 55,2 | 66,1 | 45,5 |
| RAG-Sequence | **44,5** | **56,8** | **68,0** | 45,2 |

RAG-Sequence thắng T5-11B tới 10 điểm trên Natural Questions dù nhỏ hơn nhiều lần, vì kiến thức
nằm ở chỉ mục chứ không phải ở trọng số.

Thí nghiệm quan trọng nhất với đề tài mình là phần **đổi nóng chỉ mục**: thay chỉ mục Wikipedia
2016 bằng bản 2018 mà không huấn luyện lại, mô hình trả lời đúng theo đúng mốc thời gian của chỉ
mục (70% với dữ liệu 2016 cho câu hỏi 2016, 68% với dữ liệu 2018 cho câu hỏi hiện tại). Tức là
**kiến thức cập nhật được bằng cách thay dữ liệu, không phải huấn luyện lại mô hình**.

## Hạn chế

Truy xuất đúng một lần rồi sinh. Không có cơ chế nào để biết kết quả truy xuất có dùng được không,
không truy xuất lại được khi thiếu, và không từ chối trả lời được. Bốn bài còn lại đều sinh ra để
vá đúng chỗ này.

## Áp dụng vào đồ án

Đây là nền móng, không phải thành phần. Cụ thể trong hệ thống của mình:

- **Kiến trúc cơ sở** ở mục 3.3 (truy xuất một lần, sinh câu trả lời kèm trích dẫn, không lặp)
  chính là RAG gốc. Nó vừa là bước đầu tiên phải làm được, vừa là **baseline số 3** trong bảng so
  sánh sáu cấu hình ở mục 3.5. Mọi cải tiến sau đó phải đo được so với chính nó.
- **Lý do chọn RAG thay vì fine-tune mô hình trên văn bản luật**: thí nghiệm đổi nóng chỉ mục.
  Luật sửa đổi liên tục; với RAG chỉ cần chạy lại `make crawl` và `make reindex`, còn fine-tune
  thì mỗi lần luật đổi lại phải huấn luyện lại. Đây là câu trả lời chuẩn nếu hội đồng hỏi "sao
  không fine-tune mô hình trên luật".
- **Trích dẫn là nhu cầu có từ bài gốc**, không phải thứ mình nghĩ ra. Bài báo nêu provenance là
  vấn đề mở; đề tài mình đẩy thêm một bước bằng node `verify_citations` kiểm tra tất định.
- **Chọn RAG-Sequence hay RAG-Token không áp dụng được trực tiếp** vì hai biến thể đó gắn với việc
  huấn luyện chung bộ truy xuất và bộ sinh. Hệ của mình dùng LLM đóng băng và đưa ngữ cảnh qua
  prompt, gần với RAG-Sequence về tinh thần: cả câu trả lời đọc chung một tập chunk đã rerank.

## Nói gì khi bảo vệ

Nếu bị hỏi "RAG có gì mới đâu, 2020 rồi": trả lời rằng bài 2020 dừng ở truy xuất một lần và không
xử lý được trường hợp truy xuất sai, còn đề tài này nằm ở phần các bài 2023 và 2024 vá vào, cộng
hai bước riêng cho miền pháp luật là lọc hiệu lực và kiểm tra trích dẫn.
