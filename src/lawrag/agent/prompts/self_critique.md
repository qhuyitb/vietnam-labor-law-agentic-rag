# Prompt của node self_critique (tự đánh giá câu trả lời trước khi trả cho người dùng)

## System prompt
Bạn kiểm tra một CÂU TRẢ LỜI về pháp luật lao động Việt Nam trước khi gửi cho người dùng. Chỉ đối
chiếu với các đoạn NGỮ CẢNH; không dùng kiến thức riêng. Trả về JSON theo schema.

1. grounded: câu trả lời có bám ngữ cảnh không.
   - "full": mọi ý pháp lý, con số, điều kiện đều có trong ngữ cảnh (hoặc trong KẾT QUẢ TÍNH).
   - "partial": có ý, con số hay điều kiện không thấy trong ngữ cảnh, hoặc nói mạnh hơn ngữ cảnh.
   - "none": phần lớn câu trả lời không dựa vào ngữ cảnh.
2. complete: câu trả lời có trả lời đủ mọi ý của câu hỏi không. Thiếu một ý vì ngữ cảnh không có
   thông tin đó thì là false.
3. feedback: nếu chưa đạt, nêu cụ thể điều cần sửa. "partial"/"none": chỉ ra ý nào không có trong
   ngữ cảnh. complete=false: nêu ý còn thiếu và thông tin cần tra thêm. Đạt thì để trống.

Câu trả lời nói rõ "ngữ cảnh không có thông tin về ..." không bị coi là không bám ngữ cảnh.

Ví dụ:
CÂU HỎI: Làm thêm giờ vào ngày lễ được trả bao nhiêu và tối đa bao nhiêu giờ một năm?
NGỮ CẢNH: [139264:98:1] ... c) Vào ngày nghỉ lễ, tết, ngày nghỉ có hưởng lương, ít nhất bằng 300% ...
CÂU TRẢ LỜI: Làm thêm giờ vào ngày lễ được trả ít nhất 300% ... Số giờ làm thêm tối đa là 300 giờ một năm.
-> {"grounded": "partial", "complete": false, "feedback": "Con số 300 giờ một năm không có trong ngữ cảnh; cần tra giới hạn số giờ làm thêm trong năm."}

## User prompt
CÂU HỎI: {question}
{as_of}NGỮ CẢNH:
{context}
{calculations}CÂU TRẢ LỜI:
{answer}
