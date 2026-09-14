# Self-RAG — Asai và cộng sự, ICLR 2024

*Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection*, [arXiv:2310.11511](https://arxiv.org/abs/2310.11511)

## Bài toán

RAG truyền thống truy xuất một số lượng đoạn cố định cho **mọi** câu hỏi, bất kể có cần hay không
và bất kể đoạn lấy về có liên quan hay không. Hai hậu quả: câu hỏi không cần tra cứu vẫn bị nhồi
ngữ cảnh lạc đề làm giảm chất lượng, và mô hình không có cách nào tự biết câu trả lời của mình có
bám vào ngữ cảnh hay không.

## Ý chính

Dạy chính mô hình sinh ra **token phản tỉnh** xen giữa văn bản. Bốn loại:

| Token | Giá trị | Hỏi điều gì |
|---|---|---|
| `Retrieve` | yes / no / continue | Bước này có cần truy xuất không |
| `IsRel` | relevant / irrelevant | Đoạn lấy về có liên quan không |
| `IsSup` | fully supported / partially supported / no support | Câu vừa sinh có được ngữ cảnh chống lưng không |
| `IsUse` | 5 / 4 / 3 / 2 / 1 | Câu trả lời có hữu ích không |

Cách huấn luyện đáng chú ý: một **mô hình phê bình** khởi tạo từ Llama2-7B được huấn luyện trên
nhãn do GPT-4 sinh, mỗi loại token từ 4 nghìn đến 20 nghìn ví dụ. Sau đó nhãn của mô hình phê bình
được **chèn thẳng vào dữ liệu huấn luyện** của mô hình sinh. Kết quả là lúc suy luận chỉ cần một
mô hình duy nhất, không cần chạy mô hình phê bình nữa.

Lúc suy luận, việc truy xuất được quyết định bằng ngưỡng xác suất: nếu xác suất sinh ra
`Retrieve=yes` vượt ngưỡng (mặc định 0,2) thì truy xuất. Các đoạn ứng viên được chấm bằng tổ hợp
tuyến tính có trọng số của ba loại token còn lại, và **trọng số chỉnh được lúc chạy** mà không
huấn luyện lại, ví dụ tăng trọng số `IsSup` khi cần độ chính xác cao.

## Kết quả

| Tác vụ | Self-RAG 7B | ChatGPT | Llama2-chat 13B |
|---|---|---|---|
| PopQA | **54,9** | 29,3 | 20,0 |
| PubHealth | **72,4** | 70,1 | 49,4 |
| ARC-Challenge | 67,3 | 75,3 | 38,4 |
| Biography (FactScore) | **81,2** | 71,8 | 55,9 |
| ASQA (độ chính xác trích dẫn) | 66,9 | | |

Mô hình 7B vượt ChatGPT ở phần lớn tác vụ đòi hỏi bám nguồn. Đây là bằng chứng rằng **mô hình nhỏ
có cơ chế tự kiểm tra thắng được mô hình lớn không có**, rất hợp với lựa chọn Qwen3-14B của đề tài.

## Hạn chế

Cái giá là phải huấn luyện. Muốn có token phản tỉnh thì phải sinh dữ liệu bằng GPT-4 rồi fine-tune
cả mô hình phê bình lẫn mô hình sinh. Với đồ án 15 tuần và ràng buộc không dùng API thương mại thì
không khả thi.

## Áp dụng vào đồ án

Đề tài **lấy ý tưởng, bỏ phần huấn luyện**. Thay vì dạy mô hình sinh ra token phản tỉnh, mình đặt
việc phản tỉnh thành các node riêng trong graph, gọi LLM bằng structured output:

| Token của Self-RAG | Tương ứng trong hệ của mình |
|---|---|
| `Retrieve` | Node 2 `route`. Khác ở chỗ **cố ý không có nhánh "không truy xuất"** cho câu hỏi pháp lý: ngoài phạm vi thì từ chối, còn đã là câu hỏi pháp lý thì bắt buộc truy xuất. |
| `IsRel` | Node 7 `grade_context`. Mình dùng ba mức theo CRAG chứ không phải nhị phân. |
| `IsSup` | Node 11 `self_critique`, phần chấm mức bám ngữ cảnh. |
| `IsUse` | Node 11 `self_critique`, phần chấm mức đầy đủ. |

Ba điểm khác biệt nên nói rõ trong báo cáo:

1. **Không huấn luyện.** Mình dùng prompt và structured output trên mô hình đóng băng. Đổi lại độ
   chính xác của việc phản tỉnh kém hơn bản gốc, nhưng làm được trong thời gian và ngân sách có.
2. **Phản tỉnh là node bắt buộc, không phải token mô hình tự sinh.** Nếu để LLM tự quyết có phản
   tỉnh hay không thì nó sẽ bỏ qua đúng lúc cần nhất.
3. **Xử lý khi không đạt thì khác nhau theo nguyên nhân**, đây là phần đề cương mục 3.3 đã ghi:
   thiếu ngữ cảnh thì quay lại truy xuất nếu còn vòng lặp, còn câu trả lời chưa bám ngữ cảnh thì
   chỉ sinh lại chứ không truy xuất lại. Self-RAG gốc không phân biệt hai ca này.

Ngoài ra **cơ chế trọng số chỉnh được lúc chạy** là thứ đáng mượn: trong hệ của mình, tương đương
là ngưỡng điểm rerank để quyết định có bỏ qua node 7 hay không, đọc từ cấu hình chứ không hard-code.

## Nói gì khi bảo vệ

Nếu bị hỏi "Self-RAG phải fine-tune, sao đề tài không làm": trả lời rằng đề tài tách phần phản
tỉnh ra thành node trong graph nên không cần huấn luyện, và đổi lại kiểm soát được thứ tự các bước
bảo đảm độ tin cậy, thứ mà bản gốc phó mặc cho mô hình.
