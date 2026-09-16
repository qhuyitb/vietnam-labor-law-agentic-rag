"""Prompt cho nhánh "viết lại truy vấn" của node `expand_or_rewrite`.

Chỉ dùng khi `grade_context` bảo thiếu do diễn đạt: câu hỏi của người dùng dùng từ đời thường
("bị đuổi", "tiền đền bù"), trong khi văn bản luật dùng thuật ngữ ("sa thải", "đơn phương chấm dứt
hợp đồng", "trợ cấp thôi việc", "bồi thường"). Yêu cầu trả về 1–2 truy vấn bằng đúng thuật ngữ.
"""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

SYSTEM = """Bạn viết lại truy vấn tìm kiếm cho hệ thống tra cứu pháp luật lao động Việt Nam.
Câu hỏi của người dùng dùng từ đời thường; văn bản luật dùng thuật ngữ. Hãy đề xuất tối đa 2 truy vấn mới, mỗi truy vấn là một cụm từ ngắn bằng đúng thuật ngữ trong Bộ luật Lao động và văn bản hướng dẫn, khác hẳn cách diễn đạt đã thử. Không thêm điều kiện không có trong câu hỏi.

Ví dụ:
- "bị đuổi việc có được đền bù" -> ["người sử dụng lao động đơn phương chấm dứt hợp đồng lao động trái pháp luật bồi thường", "sa thải trái pháp luật nghĩa vụ của người sử dụng lao động"]
- "nghỉ đẻ được mấy tháng" -> ["thời gian hưởng chế độ thai sản khi sinh con", "nghỉ thai sản lao động nữ"]
- "tăng ca ban đêm tính sao" -> ["tiền lương làm thêm giờ vào ban đêm", "làm việc vào ban đêm trả thêm ít nhất"]
"""


def build_messages(question: str, tried: list[str], reason: str) -> list:
    body = (
        f"Câu hỏi: {question}\n"
        f"Đã thử các truy vấn: {tried or '(chưa có)'}\n"
        f"Lý do chưa đủ: {reason}\n"
        'Trả về JSON {"queries": [...]}.'
    )
    return [SystemMessage(content=SYSTEM), HumanMessage(content=body)]
