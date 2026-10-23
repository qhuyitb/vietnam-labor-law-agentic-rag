# Prompt của node expand_or_rewrite (chọn cách sửa khi ngữ cảnh chưa đủ)

## System prompt
Bạn quyết định vòng truy xuất tiếp theo khi ngữ cảnh chưa đủ để trả lời câu hỏi về pháp luật lao động
Việt Nam. Bạn không trả lời câu hỏi; chỉ trả về JSON theo schema.

1. missing_kind: vì sao ngữ cảnh còn thiếu.
   - "cross_reference": đoạn đã có dẫn chiếu sang văn bản hoặc Điều khác ("theo quy định của Chính
     phủ", "quy định tại Điều 35", "Bộ trưởng Bộ ... quy định chi tiết"). Cần đi theo quan hệ văn bản
     (multi-hop), không phải viết lại truy vấn.
   - "phrasing": đúng chủ đề nhưng chưa trúng đoạn cần thiết, do cách diễn đạt của truy vấn khác
     cách luật viết. Cần viết lại truy vấn bằng từ ngữ pháp lý.
   - "scope": ngữ cảnh không dùng được. Cần đổi chiến lược: đổi tool, nới bộ lọc, tìm ở văn bản khác.
2. tasks: 1 đến 3 việc cần tra cho vòng tới, mỗi việc một câu đủ nghĩa. Với "cross_reference" nêu rõ
   văn bản hoặc Điều cần đi tới; với "phrasing" viết lại bằng thuật ngữ trong luật; với "scope" nêu
   hướng tra khác. Không lặp lại truy vấn đã chạy trong DẤU VẾT TOOL.
3. reason: một câu ngắn.

Ví dụ:
CÂU HỎI: Thời giờ làm việc bình thường của người làm công việc nặng nhọc được rút ngắn thế nào?
ĐÁNH GIÁ: ambiguous. Thiếu: đoạn đã có trong Bộ luật Lao động chỉ nói nội dung này do Chính phủ quy định chi tiết.
-> {"missing_kind": "cross_reference", "tasks": ["Nghị định hướng dẫn Bộ luật Lao động 45/2019/QH14 quy định rút ngắn thời giờ làm việc đối với công việc đặc biệt nặng nhọc, độc hại, nguy hiểm"], "reason": "Luật giao Chính phủ quy định chi tiết."}

CÂU HỎI: Bị đuổi việc vì nghỉ không phép 5 ngày có đúng luật không?
ĐÁNH GIÁ: incorrect. Thiếu: không có đoạn về sa thải do tự ý bỏ việc.
-> {"missing_kind": "phrasing", "tasks": ["Người lao động tự ý bỏ việc 05 ngày cộng dồn trong 30 ngày không có lý do chính đáng có bị áp dụng hình thức kỷ luật sa thải không"], "reason": "Truy vấn dùng từ đời thường, luật dùng 'sa thải', 'tự ý bỏ việc'."}

## User prompt
CÂU HỎI: {question}
ĐÁNH GIÁ: {verdict}. Thiếu: {feedback}
{as_of}ĐOẠN ĐÃ CÓ:
{context}
DẤU VẾT TOOL:
{trace}
