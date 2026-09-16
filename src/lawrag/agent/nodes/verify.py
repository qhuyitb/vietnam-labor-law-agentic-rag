"""Node `verify_citations` (tất định): đối chiếu từng trích dẫn với ngữ cảnh, không dùng LLM.

Ba phép kiểm, đều không cần mô hình:
1. `chunk_id` của trích dẫn phải là một đoạn đã đưa cho LLM ở lượt sinh này.
2. `quote` (nếu có) phải là chuỗi con nguyên văn của đoạn đó, so sau khi gộp khoảng trắng và bỏ
   phân biệt hoa thường và bỏ dấu; quote dài (≥ 40 ký tự) được phép lệch nhỏ (khớp ≥ 92% theo
   cửa sổ trượt) vì mô hình 14B hay chép lệch vài chữ, quote ngắn phải khớp đúng vì lệch một con số
   ("ba tháng" thay vì "nửa tháng") là sai nghĩa.
3. Mọi "Điều N" nhắc trong câu trả lời phải là Điều của một đoạn trong ngữ cảnh; sai thì cảnh
   báo (không loại), vì có thể là Điều được đoạn dẫn chiếu tới.

Trích dẫn sai bị loại và câu trả lời được sinh lại **tối đa một lần** kèm danh sách trích dẫn bị
loại; lần hai vẫn sai thì giữ phần đã kiểm được và ghi cảnh báo.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from lawrag.agent.deps import AgentDeps
from lawrag.agent.state import Citation, State
from lawrag.processing.definitions import strip_accents
from lawrag.retrieval.keyword import ARTICLE_RE

MAX_REGENERATIONS = 2  # một lần sinh + một lần sinh lại
QUOTE_MATCH_RATIO = 0.92
MIN_FUZZY_CHARS = 40  # quote ngắn phải khớp đúng, vì lệch một con số là sai nghĩa
_WS = re.compile(r"\s+")


def _norm(text: str) -> str:
    """Gộp khoảng trắng, bỏ dấu, chữ thường: mô hình hay chép thiếu dấu, không coi là sai."""
    return _WS.sub(" ", strip_accents(text)).strip().lower()


def quote_in(quote: str, text: str) -> bool:
    """`quote` có nằm trong `text` không, chấp nhận lệch nhỏ theo cửa sổ trượt."""
    q, t = _norm(quote), _norm(text)
    if not q:
        return True
    if q in t:
        return True
    if len(q) < MIN_FUZZY_CHARS:
        return False
    if len(q) > len(t):
        return SequenceMatcher(None, q, t).ratio() >= QUOTE_MATCH_RATIO
    window = len(q)
    step = max(1, window // 4)
    best = 0.0
    for start in range(0, len(t) - window + 1, step):
        best = max(best, SequenceMatcher(None, q, t[start : start + window]).ratio())
        if best >= QUOTE_MATCH_RATIO:
            return True
    return best >= QUOTE_MATCH_RATIO


def verify_citations(state: State, deps: AgentDeps) -> State:
    by_id = {p.chunk_id: p for p in state.get("context", [])}
    verified: list[Citation] = []
    rejected: list[Citation] = []
    for c in state.get("citations", []):
        p = by_id.get(c.chunk_id)
        if p is None or not quote_in(c.quote, p.text):
            rejected.append(c)
        else:
            verified.append(c.model_copy(update={"verified": True}))

    warnings: list[str] = []
    known_articles = {p.article_number for p in by_id.values() if p.article_number}
    mentioned = set(ARTICLE_RE.findall(state.get("draft_answer", "")))
    stray = sorted(mentioned - known_articles)
    if stray:
        warnings.append(
            "Câu trả lời nhắc tới Điều "
            + ", ".join(stray)
            + " không nằm trong ngữ cảnh đã truy xuất"
        )

    hint = None
    if rejected and state.get("regenerations", 0) < MAX_REGENERATIONS:
        hint = (
            "Các trích dẫn sau bị loại vì không khớp nguyên văn đoạn tương ứng: "
            + "; ".join(f"[{c.citation}] quote={c.quote!r}" for c in rejected)
            + ". Chỉ trích dẫn đúng đoạn đã cho, chép quote đúng từng chữ."
        )
    elif rejected:
        warnings.append(f"Đã loại {len(rejected)} trích dẫn không kiểm chứng được")

    return State(
        citations=verified,
        rejected_citations=rejected,
        generation_hint=hint,
        warnings=warnings,
    )


def route_after_verify(state: State) -> str:
    """Cạnh sau verify: sinh lại khi còn lượt và có trích dẫn bị loại, không thì đi tiếp."""
    if state.get("generation_hint"):
        return "generate"
    return "critique"
