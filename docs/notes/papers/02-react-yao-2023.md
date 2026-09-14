# ReAct — Yao và cộng sự, ICLR 2023

*ReAct: Synergizing Reasoning and Acting in Language Models*, [arXiv:2210.03629](https://arxiv.org/abs/2210.03629)

## Bài toán

Trước ReAct có hai hướng tách rời. **Chain-of-Thought** cho mô hình suy luận từng bước nhưng suy
luận hoàn toàn trong đầu, không kiểm chứng với thế giới bên ngoài, nên bịa rất nhiều. **Hướng chỉ
hành động** cho mô hình gọi công cụ nhưng không suy luận, nên không biết vì sao gọi và không xử lý
được tình huống ngoài dự kiến.

## Ý chính

Mở rộng không gian hành động: ngoài các hành động thật còn thêm **suy nghĩ** dưới dạng ngôn ngữ
tự nhiên. Suy nghĩ không tác động gì tới môi trường, nó chỉ cập nhật ngữ cảnh để bước sau dùng.
Vòng lặp thành ra xen kẽ:

```
Thought:      cần biết văn bản nào hướng dẫn Điều 35
Action:       get_related_documents(ref="Điều 35 BLLĐ", relation="hướng dẫn")
Observation:  Nghị định 145/2020/NĐ-CP, Điều 7
Thought:      giờ lấy nguyên văn Điều 7 của nghị định đó
Action:       get_document(ref="Điều 7 Nghị định 145/2020/NĐ-CP")
```

Với HotpotQA họ dùng đúng ba hành động trên Wikipedia: `search[thực thể]`, `lookup[chuỗi]` và
`finish[đáp án]`. Ít công cụ, mỗi công cụ một việc rõ ràng.

## Kết quả

| Phương pháp | HotpotQA (EM) | FEVER (Acc) |
|---|---|---|
| Standard | 28,7 | 57,1 |
| Chain-of-Thought | 29,4 | 56,3 |
| Act (chỉ hành động) | 25,7 | 58,9 |
| ReAct | 27,4 | **60,9** |
| ReAct kết hợp CoT-SC | **35,1** | 64,6 |

Điểm đáng chú ý: **ReAct một mình không thắng CoT trên HotpotQA**. Phải kết hợp mới vượt. Nhưng
phần phân tích lỗi mới là chỗ quan trọng nhất của bài:

| Loại lỗi | ReAct | CoT |
|---|---|---|
| Bịa (hallucination) | **0%** | **56%** |
| Suy luận sai | 47% | 16% |
| Kết quả tìm kiếm sai | 23% | — |
| Nhãn mơ hồ | 29% | 28% |

Tỷ lệ trả lời đúng thật sự (true positive) của ReAct là 94%, của CoT là 86%. Nghĩa là ReAct đánh
đổi: **gần như xóa sạch việc bịa, đổi lấy nhiều lỗi suy luận hơn** vì bị ràng buộc bởi quan sát
thực tế. Với miền pháp luật thì đây là đánh đổi rất đáng, vì một câu trả lời sai do suy luận còn
truy vết được, còn một điều luật bịa ra thì nguy hiểm hơn nhiều.

## Hạn chế

Tác vụ có không gian hành động lớn cần nhiều ví dụ mẫu, mà ví dụ dài thì vượt giới hạn ngữ cảnh.
23% lỗi đến từ kết quả tìm kiếm sai, tức ReAct phụ thuộc nặng vào chất lượng bộ truy xuất, bản
thân nó không sửa được truy xuất tồi.

## Áp dụng vào đồ án

- **Node 4 `agent_retrieve` chính là ReAct**, đúng như bảng đối chiếu ở mục 3.3. Vòng
  Thought – Action – Observation với tối đa 4 lượt gọi tool mỗi lần chạy.
- **Bộ 8 tool được rút gọn có chủ đích** theo tinh thần ba hành động của bài gốc. Mục 3.3 đã ghi
  lý do: mô hình 14B càng nhiều tool càng dễ chọn sai. Bài báo dùng đúng ba hành động cho HotpotQA
  là một chỗ dựa cho quyết định này.
- **Con số 0% bịa là lý lẽ mạnh nhất để dùng ReAct cho pháp luật**, nên đưa vào phần khảo sát của
  báo cáo. Nhưng phải nói kèm mặt trái: lỗi suy luận tăng lên 47%, và đó chính là lý do đề tài
  **không để ReAct tự quyết mọi thứ** mà bọc nó trong một graph có các node bắt buộc.
- **23% lỗi do truy xuất sai** giải thích vì sao mình đầu tư vào hybrid search và rerank trước khi
  làm Agent, chứ không làm ngược lại.
- **Ranh giới tool và node trong đề tài là phần đi xa hơn ReAct.** ReAct gốc để mô hình tự do
  chọn; đề tài mình bắt buộc lọc hiệu lực, rerank, kiểm tra trích dẫn phải chạy, không cho Agent
  bỏ qua. Đây là điểm nên nhấn khi so sánh.

## Nói gì khi bảo vệ

Nếu bị hỏi "sao không chỉ dùng CoT cho nhanh": vì bảng phân tích lỗi cho thấy CoT bịa 56% số lỗi,
mà trong tư vấn pháp luật thì một điều luật bịa nguy hiểm hơn hẳn một câu trả lời thiếu.
