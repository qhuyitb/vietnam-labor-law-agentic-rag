"""Prompt sinh tiêu đề tạm và tóm tắt cho Điều mà parser báo không có tiêu đề.

Kết quả chỉ dùng cho embedding và hiển thị gợi ý (`ChunkMetadata.generated_title`,
`generated_summary`), **không bao giờ** dùng làm nội dung trích dẫn (đề cương 3.1, rủi ro 4.4).
"""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

SYSTEM = """Bạn đặt tiêu đề cho một điều luật lao động Việt Nam không có tiêu đề trong văn bản gốc.

Trả về JSON {"title": "...", "summary": "..."}:
- title: 5–12 chữ, kiểu tiêu đề Điều trong luật ("Thời giờ làm việc bình thường", "Trợ cấp thôi việc"), không có chữ "Điều", không có số.
- summary: một câu 20–40 chữ nói điều luật quy định gì, không thêm nội dung ngoài nguyên văn.
Chỉ dựa vào nguyên văn được đưa."""


def build_messages(citation: str, text: str) -> list:
    return [SystemMessage(content=SYSTEM), HumanMessage(content=f"{citation}\n\n{text[:4000]}")]
