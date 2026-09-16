"""Prompt cho node `generate`: câu trả lời có trích dẫn, structured output, chỉ từ ngữ cảnh.

Mỗi đoạn ngữ cảnh được đánh số [1], [2]... LLM trích dẫn bằng số đó cùng một câu nguyên văn ngắn;
node đổi số thành `chunk_id` và `verify_citations` đối chiếu câu nguyên văn với đoạn. Không có
nhánh trả lời bằng kiến thức nội tại: thiếu căn cứ thì nói thiếu và đặt `no_basis`.
"""

from __future__ import annotations

from datetime import date

from langchain_core.messages import HumanMessage, SystemMessage

from lawrag.tools.base import Passage

MAX_PASSAGE_CHARS = 2500

STATUS_VI = {
    "in_force": "còn hiệu lực",
    "expired_partial": "văn bản hết hiệu lực một phần, điều này còn áp dụng",
    "expired_total": "ĐÃ HẾT HIỆU LỰC",
    "not_yet_in_force": "chưa có hiệu lực",
    "suspended": "đang ngưng hiệu lực",
    "suspended_partial": "ngưng hiệu lực một phần",
    "obsolete": "không còn phù hợp",
}

SYSTEM = """Bạn là trợ lý tra cứu pháp luật lao động Việt Nam. Trả lời câu hỏi CHỈ dựa trên các đoạn điều luật được cung cấp, bằng tiếng Việt, ngắn gọn và đúng trọng tâm.

Quy tắc bắt buộc:
1. Mọi khẳng định pháp lý phải kèm trích dẫn [n] tới đoạn tương ứng. Không dùng kiến thức ngoài ngữ cảnh. Không suy đoán số liệu.
2. Trong "citations", với mỗi [n] đã dùng, ghi ref = n và quote = một câu hoặc cụm NGUYÊN VĂN (chép đúng từng chữ, dưới 200 ký tự) trong đoạn đó mà bạn dựa vào.
3. Nếu các đoạn không đủ để trả lời một ý nào đó, nói rõ ý đó chưa có căn cứ trong kho; nếu không trả lời được ý nào cả, đặt no_basis = true và answer chỉ nêu những văn bản liên quan đã thấy.
4. Đoạn được đánh dấu ĐÃ HẾT HIỆU LỰC chỉ dùng khi câu hỏi hỏi về thời điểm trong quá khứ (có dòng "Thời điểm áp dụng"), và phải nói rõ là nay đã hết hiệu lực.
5. Có cảnh báo về hiệu lực hoặc xung đột giữa văn bản thì nêu lại trong câu trả lời.
6. Câu hỏi tính toán: nêu công thức lấy từ điều luật, các giá trị đầu vào và kết quả đã được tool calculate tính; không tự tính lại.
7. Không đưa lời khuyên vượt quá điều luật; không thay thế tư vấn của luật sư.

Cấu trúc answer: kết luận ngắn trước, rồi căn cứ theo từng ý, rồi lưu ý (nếu có). Dùng [n] ngay sau ý được căn cứ.
"""


def render_context(context: list[Passage]) -> str:
    blocks = []
    for i, p in enumerate(context, start=1):
        status = p.article_eff_effect or p.eff_effect
        label = STATUS_VI.get(status or "", status or "không rõ hiệu lực")
        text = p.text if len(p.text) <= MAX_PASSAGE_CHARS else p.text[:MAX_PASSAGE_CHARS] + " […]"
        blocks.append(f"[{i}] {p.citation} ({label})\n{text}")
    return "\n\n".join(blocks)


def build_messages(
    question: str,
    context: list[Passage],
    *,
    warnings: list[str] | None = None,
    calculations: list[str] | None = None,
    hint: str | None = None,
    as_of: date | None = None,
) -> list:
    parts = [f"Câu hỏi: {question}"]
    if as_of is not None:
        parts.append(
            f"Thời điểm áp dụng: {as_of.strftime('%d/%m/%Y')}. Trả lời theo quy định có hiệu lực vào "
            "ngày này, nêu rõ mốc thời gian, và nếu quy định đó nay đã hết hiệu lực thì nói rõ."
        )
    parts.append("Các đoạn điều luật:\n\n" + render_context(context))
    if calculations:
        parts.append("Kết quả tool calculate:\n" + "\n".join(f"- {c}" for c in calculations))
    if warnings:
        parts.append("Cảnh báo cần nêu lại:\n" + "\n".join(f"- {w}" for w in warnings))
    if hint:
        parts.append(f"Yêu cầu sửa từ lần trước: {hint}")
    return [SystemMessage(content=SYSTEM), HumanMessage(content="\n\n".join(parts))]
