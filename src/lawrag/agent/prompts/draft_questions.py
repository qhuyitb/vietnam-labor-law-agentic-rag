"""Prompt sinh câu hỏi nháp theo khía cạnh cho bộ kiểm thử (nhóm 1 và 2), người duyệt lại toàn bộ.

Cách làm theo `docs/notes/related-work-data.md`: với mỗi Điều, liệt kê 1–5 khía cạnh mà một
người lao động / doanh nghiệp thật có thể hỏi, mỗi khía cạnh một câu hỏi tự nhiên (không chép
tiêu đề Điều, không nhắc số Điều), kèm câu trả lời ngắn lấy đúng từ nguyên văn. Nhóm 2 nhận thêm
đoạn của văn bản hướng dẫn và phải hỏi câu mà trả lời cần cả hai đoạn.
"""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

SYSTEM = """Bạn soạn câu hỏi kiểm thử cho hệ thống hỏi đáp pháp luật lao động Việt Nam, từ nguyên văn điều luật được đưa.

Với điều luật, liệt kê 1–5 KHÍA CẠNH khác nhau mà người lao động, người sử dụng lao động hoặc cán bộ nhân sự ngoài đời có thể hỏi (mức hưởng, điều kiện, thời hạn, thủ tục, trường hợp ngoại lệ...). Mỗi khía cạnh viết MỘT câu hỏi và MỘT câu trả lời ngắn.

Quy tắc:
- Câu hỏi bằng lời của người hỏi thật: có tình huống, dùng từ đời thường, KHÔNG nhắc số Điều, số hiệu văn bản, không dùng cụm "theo điều này", "khoản trên", "quy định tại".
- Câu hỏi phải trả lời được chỉ bằng đoạn được đưa (và đoạn hướng dẫn nếu có). Không hỏi thứ đoạn không nói.
- Câu trả lời ngắn, số liệu và điều kiện chép đúng từ nguyên văn.
- Nếu có đoạn hướng dẫn (nghị định / thông tư), ít nhất một câu hỏi phải cần CẢ HAI đoạn mới trả lời đủ (luật nêu nguyên tắc, hướng dẫn nêu cách tính hoặc chi tiết); đánh dấu needs_both = true cho câu đó.
- Điều chỉ là định nghĩa, phạm vi điều chỉnh, hiệu lực thi hành thì trả về danh sách rỗng.

Ví dụ với Điều 98 BLLĐ (lương làm thêm giờ):
- khía cạnh "mức ngày thường": "Tôi tăng ca 2 tiếng vào thứ ba, công ty trả gấp mấy lần lương bình thường?" -> "Ít nhất bằng 150% đơn giá tiền lương theo giờ ngày thường."
- khía cạnh "làm đêm": "Làm thêm vào ban đêm thì được trả thêm bao nhiêu so với làm thêm ban ngày?" -> "Ngoài mức làm thêm giờ còn được trả thêm 20% tiền lương tính theo đơn giá ngày làm việc bình thường."
"""


def build_messages(
    citation: str,
    text: str,
    *,
    guidance_citation: str | None = None,
    guidance_text: str | None = None,
) -> list:
    parts = [f"Điều luật: {citation}\n{text}"]
    if guidance_text:
        parts.append(f"Đoạn hướng dẫn: {guidance_citation}\n{guidance_text}")
    parts.append(
        'Trả về JSON {"items": [{"aspect": "...", "question": "...", "answer": "...", "needs_both": false}, ...]}.'
    )
    return [SystemMessage(content=SYSTEM), HumanMessage(content="\n\n".join(parts))]
