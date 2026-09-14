# Adaptive-RAG — Jeong và cộng sự, NAACL 2024

*Adaptive-RAG: Learning to Adapt Retrieval-Augmented LLMs through Question Complexity*,
[arXiv:2403.14403](https://arxiv.org/abs/2403.14403)

## Bài toán

Các hệ RAG trước đó chọn một chiến lược rồi áp cho **mọi** câu hỏi. Hai kiểu sai đối nghịch nhau:
hệ luôn truy xuất nhiều bước thì lãng phí thời gian và chi phí cho câu hỏi đơn giản, còn hệ luôn
truy xuất một bước thì không trả lời nổi câu hỏi cần bắc cầu qua nhiều văn bản.

## Ý chính

Phân loại **độ phức tạp của câu hỏi trước**, rồi chọn chiến lược tương ứng:

| Nhãn | Loại câu hỏi | Chiến lược |
|---|---|---|
| **A** | Trả lời được bằng kiến thức nội tại | Không truy xuất |
| **B** | Cần tra cứu một lần | Truy xuất một bước |
| **C** | Cần bắc cầu nhiều bước | Truy xuất lặp nhiều bước |

Bộ phân loại là **T5-large 770 triệu tham số**, huấn luyện trên 400 câu hỏi lấy mẫu từ sáu bộ dữ
liệu, không giao với tập kiểm thử.

Phần khéo nhất là cách **tự sinh nhãn huấn luyện, không cần người gán**, gồm hai chiến lược bù nhau:

1. **Theo kết quả thật.** Chạy cả ba chiến lược trên một câu hỏi, gán nhãn bằng chiến lược đơn
   giản nhất mà trả lời đúng. Câu nào cả ba đều sai thì để trống.
2. **Theo thiên lệch sẵn có của bộ dữ liệu.** Câu chưa có nhãn thì lấy theo nguồn: bộ dữ liệu một
   bước gán B, bộ nhiều bước gán C.

## Kết quả

Trên bộ một bước (SQuAD, Natural Questions, TriviaQA) với FLAN-T5-XL, F1 khoảng 42 đến 47 so với
Adaptive Retrieval khoảng 23 đến 36. Trên bộ nhiều bước (MuSiQue, HotpotQA, 2WikiMultiHopQA), F1
khoảng 31 đến 54 so với Self-RAG khoảng 8 đến 22.

Nhưng con số đáng chú ý với đề tài là **số bước**: Adaptive-RAG dùng 1,2 đến 1,4 bước cho câu hỏi
một bước và 2,6 đến 3,6 bước cho câu hỏi nhiều bước, trong khi hệ luôn chạy nhiều bước tốn 3,6 đến
5,5 bước cho mọi câu. Tức là **đạt chất lượng gần bằng hệ luôn-nhiều-bước với chi phí thấp hơn
đáng kể**.

## Hạn chế

Ba điểm tác giả tự nhận: nhãn tự sinh vẫn có lỗi; chưa có bộ dữ liệu chuẩn về độ phức tạp câu hỏi
nên khó đánh giá riêng bộ phân loại; và bộ phân loại mới chỉ là bản đơn giản nhất, vẫn còn khoảng
cách so với oracle.

## Áp dụng vào đồ án

- **Node 2 `route` và node 3 `plan` chính là Adaptive-RAG**, đúng như bảng đối chiếu mục 3.3.
  Node 2 phân loại, node 3 tách câu hỏi con khi cần truy xuất nhiều bước.
- **Ba nhánh của mình khác ba nhãn A/B/C**, và khác có chủ đích:

| Adaptive-RAG | Đề tài | Vì sao khác |
|---|---|---|
| A: không truy xuất, trả lời bằng kiến thức nội tại | **Từ chối lịch sự** nếu ngoài phạm vi, hoặc **hỏi lại** nếu mơ hồ | Câu hỏi pháp lý tuyệt đối không được trả lời bằng kiến thức nội tại của LLM. Đề cương ghi rõ hệ thống cố ý không có nhánh này. |
| B: truy xuất một bước | Truy xuất một bước | Giống |
| C: truy xuất nhiều bước | Tách tối đa 3 câu hỏi con, cộng đường multi-hop theo quan hệ văn bản | Miền pháp luật có sẵn đồ thị quan hệ chính thức, nên bắc cầu theo cạnh quan hệ chính xác hơn là để mô hình tự đoán bước tiếp theo |

- **Không huấn luyện bộ phân loại riêng.** Đề tài dùng chính LLM với structured output, và gộp
  node 1, 2, 3 thành một lượt gọi duy nhất. Cách này bỏ mất độ chính xác của một bộ phân loại
  chuyên dụng, nhưng tiết kiệm hai lượt gọi LLM trên đường đi của **mọi** câu hỏi, đúng tinh thần
  tiết kiệm mà chính bài báo theo đuổi.
- **Cách tự sinh nhãn thì đáng mượn cho phần đánh giá.** Bộ kiểm thử của mình đã chia sẵn 5 nhóm
  theo loại câu hỏi, nên có thể dùng nhãn nhóm làm nhãn độ phức tạp để **đo riêng độ chính xác của
  node `route`**, thay vì chỉ đo chất lượng câu trả lời cuối. Đây là một độ đo nên thêm vào mục 3.5.
- **Số bước là độ đo phải báo cáo.** Bài báo cho thấy giá trị của định tuyến nằm ở chi phí chứ
  không chỉ ở độ chính xác. Đề tài mình cũng phải đưa số vòng lặp trung bình và số lượt gọi tool
  vào bảng kết quả, nếu không thì không chứng minh được định tuyến có ích.

## Nói gì khi bảo vệ

Nếu bị hỏi "phân loại câu hỏi để làm gì, cứ truy xuất hết cho chắc": trả lời bằng con số của bài
báo, hệ luôn chạy nhiều bước tốn 3,6 đến 5,5 bước cho mọi câu mà chất lượng không hơn đáng kể, và
chỉ ra rằng với mô hình tự host trên GPU thuê thì mỗi lượt gọi LLM đều là tiền và độ trễ thật.
