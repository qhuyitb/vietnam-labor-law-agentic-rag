"""Prompt cho node `self_critique`: chấm bám ngữ cảnh và đầy đủ, theo hướng Self-RAG.

Hai tiêu chí tách rời vì hai cách sửa khác nhau: chưa bám ngữ cảnh thì chỉ sinh lại, còn thiếu ý
thì phải truy xuất thêm nếu còn vòng.
"""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

from lawrag.agent.prompts.generate import render_context
from lawrag.tools.base import Passage

SYSTEM = """Bạn là người soát câu trả lời của hệ thống tra cứu pháp luật lao động. Cho câu hỏi, các đoạn điều luật đã dùng, và câu trả lời nháp, hãy chấm:

- grounded: true nếu MỌI khẳng định pháp lý trong câu trả lời đều có trong các đoạn (đúng mức, đúng điều kiện, không thêm số liệu hay điều kiện ngoài đoạn). Một khẳng định không có căn cứ là false.
- complete: true nếu câu trả lời đã đề cập đủ các ý mà câu hỏi đặt ra (kể cả khi nói rõ ý nào chưa có căn cứ). Bỏ sót một ý là false.
- note: một câu nêu đúng chỗ sai hoặc thiếu; rỗng nếu cả hai đều true.

Ví dụ: câu hỏi hỏi "mức lương làm thêm ngày lễ và có được nghỉ bù không", trả lời chỉ nói mức 300% mà không nhắc nghỉ bù -> complete=false, note="chưa trả lời ý nghỉ bù".
"""


def build_messages(question: str, context: list[Passage], draft: str) -> list:
    body = (
        f"Câu hỏi: {question}\n\nCác đoạn điều luật:\n\n{render_context(context)}\n\n"
        f"Câu trả lời nháp:\n{draft}"
    )
    return [SystemMessage(content=SYSTEM), HumanMessage(content=body)]
