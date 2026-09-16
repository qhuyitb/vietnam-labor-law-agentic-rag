"""Prompt cho node `grade_context`: chấm ngữ cảnh ba mức theo CRAG (đủ / mơ hồ / không dùng được).

Ngoài mức, prompt bắt mô hình nói **thiếu vì đâu**: tham chiếu chéo (câu trả lời nằm ở văn bản
khác mà ngữ cảnh chỉ nhắc tới), diễn đạt (tìm sai từ), hay ngoài phạm vi kho — vì node
`expand_or_rewrite` rẽ nhánh theo đúng lý do đó.
"""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

from lawrag.tools.base import Passage

MAX_SNIPPET = 600

SYSTEM = """Bạn là người chấm ngữ cảnh cho hệ thống hỏi đáp pháp luật lao động. Cho câu hỏi và các đoạn điều luật đã truy xuất, hãy đánh giá:

level:
- "sufficient": các đoạn chứa đủ căn cứ để trả lời trực tiếp mọi ý của câu hỏi, có thể trích dẫn được.
- "ambiguous": có đoạn liên quan nhưng chưa đủ: thiếu mức cụ thể, thiếu điều kiện áp dụng, hoặc chỉ có quy định chung mà chi tiết nằm ở văn bản khác được nhắc tới.
- "unusable": các đoạn không nói về việc được hỏi.

missing_kind (khi không sufficient):
- "cross_reference": căn cứ cần tìm nằm ở văn bản khác mà đoạn hiện có dẫn chiếu tới (nghị định hướng dẫn, văn bản sửa đổi, Điều khác cùng văn bản).
- "phrasing": chủ đề có trong kho nhưng cách tìm chưa đúng từ ngữ; cần viết lại truy vấn bằng thuật ngữ luật.
- "scope": việc được hỏi có vẻ không thuộc kho văn bản lao động hiện có.
- "none": khi sufficient.

reason: một câu, nêu rõ ý nào của câu hỏi chưa có căn cứ.

Ví dụ: câu hỏi "trợ cấp thôi việc tính thế nào khi có thời gian thử việc", ngữ cảnh chỉ có Điều 46 BLLĐ (mỗi năm làm việc nửa tháng lương) mà không có quy định cách tính thời gian làm việc -> "ambiguous", "cross_reference", "thiếu quy định tính thời gian làm việc, nằm ở nghị định hướng dẫn Điều 46".
"""


def build_messages(question: str, context: list[Passage]) -> list:
    lines = []
    for i, p in enumerate(context, start=1):
        snippet = p.text if len(p.text) <= MAX_SNIPPET else p.text[:MAX_SNIPPET] + " […]"
        lines.append(f"[{i}] {p.citation}\n{snippet}")
    body = f"Câu hỏi: {question}\n\nCác đoạn đã truy xuất:\n\n" + "\n\n".join(lines)
    return [SystemMessage(content=SYSTEM), HumanMessage(content=body)]
