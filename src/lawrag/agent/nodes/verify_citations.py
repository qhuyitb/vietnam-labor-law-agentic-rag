"""Node `verify_citations` (tất định): đối chiếu từng trích dẫn với ngữ cảnh, không dùng LLM.

Một trích dẫn (`Citation`) chỉ được giữ khi qua đủ bốn phép kiểm:

1. `passage_id` là một đoạn trong `context`, tức đoạn đã thật sự đưa cho LLM ở lượt sinh này.
2. `doc_id` khớp văn bản của đoạn đó.
3. Số Điều, số Khoản (nếu trích dẫn ghi) khớp đoạn đó. Đoạn cấp Điều không tách Khoản thì Khoản phải
   thật sự có trong nguyên văn (dòng bắt đầu bằng "2." hay "2)").
4. `quote` không rỗng và nằm trong nguyên văn đoạn đó. So sau khi chuẩn hóa NFC, chữ thường, gộp
   khoảng trắng, thống nhất dấu nháy và gạch ngang; `...` hay `…` trong quote là chỗ lược, các phần
   phải xuất hiện đúng thứ tự. Phần dài từ `MIN_FUZZY_CHARS` ký tự được phép lệch nhỏ (khớp ≥
   `FUZZY_RATIO` theo cửa sổ trượt) vì mô hình 14B hay chép sai vài chữ, nhưng **không chỗ lệch nào
   được chạm chữ số**: lệch một con số ("150%" thành "200%") là sai nghĩa, không phải chép lệch.

Trích dẫn qua kiểm được ghi lại các trường hiển thị (số hiệu, chuỗi trích dẫn, link) lấy từ đoạn
trong ngữ cảnh, không tin chuỗi LLM tự viết. Trích dẫn trượt vào `rejected_citations` kèm lý do.

Quote không khớp thì lý do nói rõ kiểu lỗi đã gặp ở buổi đo 25/10 (13/13 trích dẫn bị loại đúng
`passage_id` nhưng quote bịa), để lượt sinh lại biết phải sửa gì: quote lấy từ dòng tiêu đề hay nhãn
hiệu lực của đoạn, quote là phép tính, hay quote nằm ở một đoạn khác trong ngữ cảnh. Không thuộc
kiểu nào thì lý do kèm câu gần nhất trong đoạn (`closest_line`) để lượt sinh lại chép đúng: buổi đo
26/10, q5-10 bỏ mất cụm "ngày nghỉ có hưởng lương" giữa câu Điều 98, lượt sinh lại chỉ được nhắc
"chép đúng từng chữ" nên trượt tiếp. Lý do luôn bắt đầu bằng `QUOTE_MISMATCH` để đếm được.

Ngoài ra, "Điều N" nhắc trong câu trả lời mà không có trong ngữ cảnh thì chỉ **cảnh báo**, không loại:
có thể đó là Điều được chính đoạn trong ngữ cảnh dẫn chiếu tới.

Sinh lại tối đa `MAX_REGENERATIONS` lần (CLAUDE.md: một lần): hàm định tuyến `route_after_verify` gửi
về `generate` khi có trích dẫn bị loại hoặc câu trả lời không có trích dẫn nào, và `regenerations` còn
nhỏ hơn giới hạn. Node `generate` tăng `regenerations` mỗi lần sinh lại và đọc `rejected_citations` để
biết phải sửa gì. Hết lượt thì đi tiếp với phần đã kiểm được, kèm cảnh báo.
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any

from lawrag.agent.nodes.generate import format_passage
from lawrag.agent.state import Citation, State
from lawrag.tools.base import Passage

MAX_REGENERATIONS = 1
MIN_FUZZY_CHARS = 40
FUZZY_RATIO = 0.9
# Câu gần nhất chỉ gợi ý khi đủ giống quote; dài quá thì cắt
CLOSEST_LINE_RATIO = 0.6
CLOSEST_LINE_CHARS = 300

_WS_RE = re.compile(r"\s+")
# Ranh giới câu trong nguyên văn: xuống dòng, hoặc sau dấu chấm, chấm phẩy, hai chấm
_LINE_SPLIT_RE = re.compile(r"\n+|(?<=[.;:])\s+")
_ELLIPSIS_RE = re.compile(r"\s*(?:\.{3,}|…)\s*")
# "Điều 98", "điều 35a"; số La Mã của văn bản cũ không xét vì dễ bắt nhầm chữ thường
_ARTICLE_MENTION_RE = re.compile(r"(?i:điều)\s+(\d{1,4}[a-z]?)\b")
# Quote là phép tính: có dấu bằng, hay tên biến dạng `luong_thang`, hay số nhân/chia số
_CALC_QUOTE_RE = re.compile(r"=|\b[a-z]+_[a-z_]+\b|\d\s*[*/×]\s*\w")
QUOTE_MISMATCH = "quote không khớp nguyên văn của đoạn"
_PUNCT = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-", " ": " "})

NEXT_AFTER_REGENERATE = "generate"
NEXT_AFTER_PASS = "self_critique"


def normalize_text(text: str) -> str:
    """Dạng so sánh: NFC, chữ thường, dấu nháy và gạch thống nhất, khoảng trắng gộp."""
    text = unicodedata.normalize("NFC", text).translate(_PUNCT).casefold()
    return _WS_RE.sub(" ", text).strip()


def _close_match(part: str, chunk: str) -> bool:
    """`part` gần giống `chunk` (tỉ lệ ≥ `FUZZY_RATIO`) và mọi chỗ lệch đều không chạm chữ số.

    Chép lệch chữ ("đươc", "nữa") thì cho qua; lệch một chữ số ("Khoản 2" thành "Khoản 3", "150%"
    thành "250%") là sai nghĩa nên loại, kể cả khi con số mới tình cờ có ở chỗ khác của đoạn.
    """
    matcher = SequenceMatcher(None, part, chunk, autojunk=False)
    if matcher.ratio() < FUZZY_RATIO:
        return False
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag != "equal" and any(ch.isdigit() for ch in part[i1:i2] + chunk[j1:j2]):
            return False
    return True


def _fuzzy_in(part: str, text: str) -> bool:
    """`part` gần khớp một đoạn liên tục của `text`, theo cửa sổ trượt cùng độ dài."""
    window = len(part)
    if window >= len(text):
        return _close_match(part, text)
    step = max(1, window // 8)
    return any(
        _close_match(part, text[start : start + window])
        for start in range(0, len(text) - window + 1, step)
    )


def quote_in_text(quote: str, text: str) -> bool:
    """Quote có nằm trong nguyên văn không; phần lược bằng `...` phải xuất hiện đúng thứ tự."""
    norm_text = normalize_text(text)
    parts = [p for p in _ELLIPSIS_RE.split(normalize_text(quote)) if p.strip(" .,;:")]
    if not parts:
        return False
    pos = 0
    for part in parts:
        part = part.strip(" .,;:")
        found = norm_text.find(part, pos)
        if found >= 0:
            pos = found + len(part)
            continue
        if len(part) < MIN_FUZZY_CHARS or not _fuzzy_in(part, norm_text[pos:]):
            return False
    return True


def clause_in_passage(passage: Passage, clause: str) -> bool:
    """Đoạn là đúng Khoản đó, hoặc là đoạn cả Điều có dòng bắt đầu bằng `<clause>.` / `<clause>)`."""
    if passage.clause_number is not None:
        return passage.clause_number == clause
    return re.search(rf"(^|\n)\s*{re.escape(clause)}\s*[.)]", passage.text) is not None


def check_citation(citation: Citation, passage: Passage | None) -> str | None:
    """Lý do loại trích dẫn, hoặc None nếu trích dẫn đúng."""
    if passage is None:
        return "passage_id không có trong ngữ cảnh đã cung cấp"
    if citation.doc_id and citation.doc_id != passage.doc_id:
        return f"doc_id {citation.doc_id} không phải văn bản của đoạn {passage.passage_id}"
    if citation.article_number and citation.article_number != passage.article_number:
        return (
            f"Điều {citation.article_number} không khớp đoạn {passage.passage_id} "
            f"(Điều {passage.article_number})"
        )
    if citation.clause_number and not clause_in_passage(passage, citation.clause_number):
        return f"đoạn {passage.passage_id} không có Khoản {citation.clause_number}"
    if not citation.quote.strip():
        return "thiếu quote nguyên văn"
    if not quote_in_text(citation.quote, passage.text):
        return QUOTE_MISMATCH
    return None


def explain_quote_mismatch(quote: str, passage: Passage, context: list[Passage]) -> str:
    """Lý do chi tiết khi quote không có trong nguyên văn đoạn được trích."""
    header = format_passage(passage).split("\n", 1)[0]
    if quote_in_text(quote, header):
        return (
            f"{QUOTE_MISMATCH}: quote lấy từ dòng tiêu đề hoặc nhãn trong ngoặc (tên văn bản, loại, "
            "hiệu lực), không phải nguyên văn; chép một câu ở phần nguyên văn bên dưới dòng đó"
        )
    if _CALC_QUOTE_RE.search(quote):
        return (
            f"{QUOTE_MISMATCH}: quote là phép tính hoặc kết quả tính; trích câu của điều luật nêu "
            "công thức hoặc tỷ lệ"
        )
    others = [
        p.passage_id
        for p in context
        if p.passage_id != passage.passage_id and quote_in_text(quote, p.text)
    ]
    if others:
        return (
            f"{QUOTE_MISMATCH}: quote có trong đoạn {others[0]}, không phải đoạn "
            f"{passage.passage_id}; sửa passage_id cho đúng đoạn chứa quote"
        )
    reason = f"{QUOTE_MISMATCH}: chép đúng từng chữ một câu có trong đoạn, không viết lại"
    closest = closest_line(quote, passage.text)
    if closest:
        reason += (
            f'; không bỏ chữ ở giữa (lược thì dùng "..."); câu gần nhất trong đoạn: "{closest}"'
        )
    return reason


def closest_line(quote: str, text: str) -> str | None:
    """Câu trong nguyên văn giống quote nhất (sau chuẩn hóa), None nếu không câu nào đủ giống."""
    norm_quote = normalize_text(quote)
    best, best_ratio = None, CLOSEST_LINE_RATIO
    for line in _LINE_SPLIT_RE.split(text):
        line = line.strip()
        if not line:
            continue
        ratio = SequenceMatcher(None, norm_quote, normalize_text(line)).ratio()
        if ratio >= best_ratio:
            best, best_ratio = line, ratio
    if best is None:
        return None
    return best if len(best) <= CLOSEST_LINE_CHARS else best[:CLOSEST_LINE_CHARS] + "…"


def _canonical(citation: Citation, passage: Passage) -> Citation:
    """Trích dẫn đã kiểm, trường hiển thị lấy từ đoạn trong ngữ cảnh."""
    clause = citation.clause_number or passage.clause_number
    display = passage.citation
    if clause and passage.clause_number is None:
        display = f"Khoản {clause} {passage.citation}"  # đoạn cả Điều, trích dẫn chỉ một Khoản
    return citation.model_copy(
        update={
            "doc_id": passage.doc_id,
            "doc_num": passage.doc_num,
            "article_number": passage.article_number,
            "clause_number": clause,
            "citation": display,
            "source_url": passage.source_url,
            "verified": True,
            "reject_reason": None,
        }
    )


def stray_articles(answer: str, context: list[Passage]) -> list[str]:
    """Số Điều nhắc trong câu trả lời mà không đoạn nào trong ngữ cảnh mang."""
    known = {p.article_number for p in context if p.article_number}
    mentioned = dict.fromkeys(m.group(1) for m in _ARTICLE_MENTION_RE.finditer(answer))
    return [n for n in mentioned if n not in known]


def verify_citations(state: State) -> dict[str, Any]:
    context = state.get("context") or []
    by_id = {p.passage_id: p for p in context}
    verified: list[Citation] = []
    rejected: list[Citation] = []
    seen: set[tuple[str | None, ...]] = set()
    for citation in state.get("citations") or []:
        key = (
            citation.passage_id,
            citation.doc_id,
            citation.article_number,
            citation.clause_number,
            normalize_text(citation.quote),
        )
        if key in seen:
            continue  # trích dẫn lặp lại y hệt
        seen.add(key)
        passage = by_id.get(citation.passage_id)
        reason = check_citation(citation, passage)
        if reason == QUOTE_MISMATCH and passage is not None:
            reason = explain_quote_mismatch(citation.quote, passage, context)
        if reason is None and passage is not None:
            verified.append(_canonical(citation, passage))
        else:
            rejected.append(
                citation.model_copy(update={"verified": False, "reject_reason": reason})
            )

    warnings: list[str] = []
    answer = state.get("draft_answer") or ""
    stray = stray_articles(answer, context)
    if stray:
        warnings.append(
            "câu trả lời nhắc Điều " + ", ".join(stray) + " không có trong ngữ cảnh đã truy xuất"
        )
    if not needs_regeneration(answer, verified, rejected, state.get("regenerations", 0)):
        if rejected:
            warnings.append(f"đã loại {len(rejected)} trích dẫn không kiểm chứng được")
        if answer and not verified:
            warnings.append("câu trả lời không còn trích dẫn nào kiểm chứng được")
    return {"citations": verified, "rejected_citations": rejected, "warnings": warnings}


def needs_regeneration(
    answer: str, verified: list[Citation], rejected: list[Citation], regenerations: int
) -> bool:
    has_problem = bool(rejected) or (bool(answer.strip()) and not verified)
    return has_problem and regenerations < MAX_REGENERATIONS


def route_after_verify(state: State) -> str:
    """Cạnh sau verify_citations: sinh lại khi còn lượt và có vấn đề, không thì đi tiếp."""
    if needs_regeneration(
        state.get("draft_answer") or "",
        state.get("citations") or [],
        state.get("rejected_citations") or [],
        state.get("regenerations", 0),
    ):
        return NEXT_AFTER_REGENERATE
    return NEXT_AFTER_PASS
