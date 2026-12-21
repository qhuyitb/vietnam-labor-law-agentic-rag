"""Node `generate` (LLM): sinh câu trả lời kèm trích dẫn từ `context`, structured output.

LLM chỉ trả `passage_id` và `quote`; `doc_id`, số Điều, số Khoản lấy từ đoạn trong ngữ cảnh để
verify_citations đối chiếu. Ngữ cảnh bị cắt theo ngân sách token, đoạn bị bỏ cũng bỏ khỏi `context`
để verify đối chiếu đúng những gì LLM thấy. Lượt sinh lại (đã có `draft_answer`) nhận khối phản hồi
và tăng `regenerations`: phản hồi về trích dẫn bị loại (từ verify_citations), hoặc nhận xét của
self_critique (khi đó tăng thêm `critique_rounds`). Phép tính của tool calculate vào prompt thành
khối KẾT QUẢ TÍNH để mô hình chép đúng con số thay vì tự tính.

Bật cờ `calc_table_enabled` (deviation #78) thì câu cần tính đi thêm một bước trước khi sinh:
`agent/calc_table.py` cho mô hình chép quy tắc thành bảng trường hợp, code chọn trường hợp, tính và
kiểm. Đạt thì khối KẾT QUẢ TÍNH chỉ còn phép tính của bảng; không đạt thì khối dặn không đưa con số.
Bảng tính một lần, lượt sinh lại dùng lại; ngữ cảnh đổi thì tính lại. Generate được gọi thay cho hỏi
lại (nhánh B của `route_after_grade`) mà bảng không đạt thì không sinh câu trả lời,
`route_after_generate` đưa sang hỏi lại như cũ.

Structured output hỏng sau mọi lượt sửa (`StructuredOutputError`, `ValidationError`) thì không ném
ra ngoài mà coi như không đủ căn cứ (`has_basis=False`) kèm cảnh báo, như grade_context và
self_critique; lỗi API của LLM và lỗi khác vẫn nổi lên.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date
from typing import Any, cast

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict, ValidationError

from lawrag.agent.calc_table import calc_passages, needs_calc, run_calc_table
from lawrag.agent.deps import AgentDeps
from lawrag.agent.formula_cards import candidate_cards, load_cards
from lawrag.agent.llm import StructuredOutputError, invoke_structured, load_prompt
from lawrag.agent.nodes.retrieve import query_of
from lawrag.agent.nodes.validity import PROMPT_WARNING_PREFIXES
from lawrag.agent.state import CalcTableResult, Citation, State
from lawrag.retrieval.filters import valid_on
from lawrag.tools.base import Passage

log = logging.getLogger(__name__)

# Nhãn hiệu lực cấp văn bản. "expired_partial" ở cấp văn bản nghĩa là văn bản còn hiệu lực nhưng
# một số điều đã hết; Điều không có trạng thái riêng thì vẫn áp dụng, nhãn phải nói rõ để mô hình
# 14B không hiểu nhầm là chính Điều đó đã chết (kho có khoảng 4.900 chunk như vậy).
_DOC_VALIDITY = {
    "in_force": "còn hiệu lực",
    "expired_partial": "văn bản hết hiệu lực một phần, điều này còn áp dụng",
    "expired_total": "văn bản đã hết hiệu lực",
    "not_yet_in_force": "văn bản chưa có hiệu lực",
    "suspended": "văn bản đang bị đình chỉ hoặc tạm ngưng",
    "obsolete": "văn bản không còn phù hợp",
}
# Nhãn hiệu lực riêng của Điều/Khoản (từ `expiryProvisions` của nguồn), ưu tiên hơn cấp văn bản.
_ARTICLE_VALIDITY = {
    "expired_total": "điều này đã hết hiệu lực",
    "expired_partial": "điều này hết hiệu lực một phần",
    "suspended": "điều này đang bị đình chỉ hoặc tạm ngưng",
}
# Chỉ cảnh báo của bước truy xuất và lọc hiệu lực mới đưa vào prompt; cảnh báo về ngân sách token hay trích dẫn thì không.
_RETRIEVAL_WARNING_PREFIXES = ("văn bản được hỏi bị bộ lọc hiệu lực ẩn", *PROMPT_WARNING_PREFIXES)


class GeneratedCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passage_id: str
    quote: str


class GeneratedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str
    citations: list[GeneratedCitation]
    has_basis: bool


def validity_label(passage: Passage, as_of: date | None = None) -> str:
    """Nhãn hiệu lực tiếng Việt của đoạn để đưa vào prompt.

    Thứ tự: văn bản đã bị thay thế > trạng thái riêng của Điều > trạng thái văn bản; kèm danh sách
    Khoản đã hết hiệu lực nếu có. Nhãn đó là hiệu lực **hôm nay**. Câu hỏi có `as_of` mà văn bản có
    hiệu lực vào ngày đó (cùng phép `valid_on` của `filter_validity`) thì nói điều đó trước, rồi mới
    tới hiệu lực hôm nay: buổi đo 27/10, ở q3-06 và q3-22 đoạn đúng đã được `filter_validity` giữ lại
    vì có hiệu lực vào ngày hỏi nhưng nhãn chỉ ghi "văn bản đã hết hiệu lực", mô hình chép nhãn đó
    làm quote và mọi trích dẫn bị loại.
    """
    label = _current_label(passage)
    # Điều hiệu lực của văn bản mới, `filter_validity` giữ làm căn cứ dù văn bản chưa có hiệu lực vào
    # ngày hỏi: nhãn hôm nay ("còn hiệu lực") sẽ làm mô hình áp dụng văn bản đó vào ngày hỏi
    if as_of is not None and passage.eff_from is not None and passage.eff_from > as_of:
        return (
            f"văn bản chưa có hiệu lực vào ngày {as_of:%d/%m/%Y}, có hiệu lực từ ngày "
            f"{passage.eff_from:%d/%m/%Y}"
        )
    # Không có ngày bắt đầu hiệu lực thì không khẳng định được đoạn áp dụng vào ngày hỏi
    known = passage.eff_from is not None
    # `eff_end` như `filter_validity`: nguồn để trống ngày hết thì dùng ngày suy từ văn bản thay
    if as_of is not None and known and valid_on(passage.eff_from, passage.eff_end, as_of):
        current = _DOC_VALIDITY.get("in_force")
        if label != current:
            return f"văn bản có hiệu lực vào ngày {as_of:%d/%m/%Y}, nay {label}"
    return label


def _current_label(passage: Passage) -> str:
    if passage.superseded_by_doc_id:
        label = "văn bản đã bị thay thế"
    elif passage.article_eff_effect:
        label = _ARTICLE_VALIDITY.get(
            passage.article_eff_effect, f"điều này: {passage.article_eff_effect}"
        )
    else:
        label = _DOC_VALIDITY.get(passage.eff_effect or "", "chưa rõ hiệu lực")
    if passage.expired_clauses:
        label += f"; khoản {', '.join(passage.expired_clauses)} đã hết hiệu lực"
    return label


def _passage_notes(state: State, context: list[Passage]) -> list[str]:
    """Ghi chú hiệu lực của các đoạn có trong ngữ cảnh, theo thứ tự xuất hiện, không trùng."""
    notes = state.get("validity_notes") or {}
    if not notes:
        return []
    found: list[str] = []
    for p in context:
        for key in (p.doc_id, f"{p.doc_id}:{p.article_number}"):
            note = notes.get(key)
            if note and note not in found:
                found.append(note)
    return found


def retrieval_warnings(state: State, context: list[Passage] | None = None) -> str:
    """Khối cảnh báo từ bước truy xuất để mô hình nêu lại cho người dùng; rỗng nếu không có.

    Gồm cảnh báo cấp câu hỏi trong `warnings` (lọc theo tiền tố) và ghi chú `validity_notes` của
    những đoạn có trong `context` (ngữ cảnh đã cắt theo ngân sách token).
    """
    lines = [w for w in state.get("warnings") or [] if w.startswith(_RETRIEVAL_WARNING_PREFIXES)]
    lines += [n for n in _passage_notes(state, context or []) if n not in lines]
    if not lines:
        return ""
    return "CẢNH BÁO TỪ BƯỚC TRUY XUẤT (nêu lại trong câu trả lời):\n" + "\n".join(
        f"- {w}" for w in lines
    )


def _doc_label(passage: Passage, as_of: date | None = None) -> str:
    parts = []
    if passage.doc_type:
        parts.append(passage.doc_type)
    if passage.issue_date:
        parts.append(f"ban hành {passage.issue_date:%d/%m/%Y}")
    head = ", ".join(parts)
    label = validity_label(passage, as_of)
    return f"{head}; {label}" if head else label


def format_passage(passage: Passage, as_of: date | None = None) -> str:
    """Một đoạn trong prompt: mã, trích dẫn, loại văn bản, ngày ban hành, hiệu lực, nguyên văn."""
    return (
        f"[passage_id={passage.passage_id}] {passage.citation} ({_doc_label(passage, as_of)})\n"
        f"{passage.text.strip()}"
    )


def as_of_block(state: State) -> str:
    """Dòng thời điểm áp dụng cho prompt; rỗng nếu câu hỏi không nêu thời điểm."""
    as_of = state.get("as_of")
    if as_of is None:
        return ""
    return f"THỜI ĐIỂM ÁP DỤNG: {as_of:%d/%m/%Y} (trả lời theo văn bản có hiệu lực vào ngày này)"


FOLLOWUP_HISTORY_TURNS = 2
FOLLOWUP_ASSISTANT_CHARS = 400


def followup_history_block(state: State) -> str:
    """Tóm tắt ngắn lượt hội thoại trước cho câu hỏi tiếp nối; rỗng với câu đơn lượt."""
    if not state.get("is_followup"):
        return ""
    history = state.get("chat_history") or []
    if not history:
        return ""
    lines: list[str] = []
    for turn in history[-FOLLOWUP_HISTORY_TURNS:]:
        text = turn.content
        if turn.role == "assistant" and len(text) > FOLLOWUP_ASSISTANT_CHARS:
            text = text[:FOLLOWUP_ASSISTANT_CHARS] + "…"
        lines.append(f"{turn.role}: {text}")
    # Hướng dẫn nối mạch nằm trong khối này, không sửa quy tắc 6 của prompt: câu một lượt (mọi câu
    # của bộ kiểm thử) giữ prompt y hệt bản đã đo (freeze 22/11, đo cuối 29/11)
    return (
        "LƯỢT HỘI THOẠI TRƯỚC (chỉ để nối mạch: trả lời đúng ý mới của câu hỏi, không giải thích "
        "lặp lại phần vừa trả lời; mọi căn cứ và trích dẫn vẫn lấy từ NGỮ CẢNH):\n"
        + "\n".join(lines)
        + "\n"
    )


CUT_MARK = " …(đoạn dài, đã cắt bớt)"


def _cap(
    passage: Passage, cost: int, max_tokens: int, count: Callable[[Passage], int]
) -> tuple[Passage, int]:
    """Cắt text của đoạn dài hơn `max_tokens`, thêm dấu báo đã cắt; trả (đoạn, chi phí).

    Phần đầu đoạn (passage_id, chuỗi ngữ cảnh) và dấu cắt không co theo tỷ lệ nên trừ ra trước; vẫn
    vượt thì cắt thêm. Kết quả luôn ≤ `max_tokens` (khi phần đầu còn chỗ), nên generate chạy lại trên
    `context` đã cắt không cắt thêm lần nữa."""
    overhead = count(passage.model_copy(update={"text": CUT_MARK}))
    room = max(max_tokens - overhead, 1)
    keep = max(1, int(len(passage.text) * room / max(cost - overhead, 1)))
    while True:
        capped = passage.model_copy(update={"text": passage.text[:keep].rstrip() + CUT_MARK})
        capped_cost = count(capped)
        if capped_cost <= max_tokens or keep == 1:
            return capped, capped_cost
        keep = max(1, int(keep * 0.9))


def fit_context(
    passages: list[Passage],
    count_tokens: Callable[[str], int],
    budget: int,
    as_of: date | None = None,
    max_passage_tokens: int | None = None,
) -> tuple[list[Passage], int]:
    """Xếp đoạn theo thứ tự vào ngân sách `budget` token; trả (đoạn giữ, số đoạn bỏ).

    Đoạn đầu luôn giữ. Đoạn sau không vừa phần còn lại thì bỏ và xét tiếp đoạn sau nữa, không dừng
    hẳn. Đoạn dài hơn `max_passage_tokens` bị cắt (kèm `CUT_MARK`) trước khi xếp; `context` lưu đúng
    bản đã cắt nên verify_citations đối chiếu đúng những gì mô hình thấy. Buổi đo 07/11, q2-22: đoạn
    đầu là cả "Mục II" của TT 19/2004 (lấy bằng `get_document(include_parent=true)`) chiếm hết 10k
    token, 7 đoạn sau bị bỏ, trong đó có BLLĐ Điều 47 và NĐ 145 Điều 8 đã truy xuất được.
    """

    def count(p: Passage) -> int:
        return count_tokens(format_passage(p, as_of))

    kept: list[Passage] = []
    used = 0
    for passage in passages:
        cost = count(passage)
        if max_passage_tokens is not None and cost > max_passage_tokens:
            passage, cost = _cap(passage, cost, max_passage_tokens, count)
        if kept and used + cost > budget:
            continue
        kept.append(passage)
        used += cost
    return kept, len(passages) - len(kept)


# Tiêu đề khối KẾT QUẢ TÍNH nhắc cả quy tắc 9 và 11 của prompt: buổi đo 07/12 (5 lượt, tập cân
# bằng), câu có bảng trường hợp đạt chỉ còn một câu kết luận trích đúng đoạn công thức (trung bình
# 1,2 trích dẫn, trung vị 85 ký tự), bỏ mất Điều quy định cách tính thời gian, tiền lương dù đoạn
# đó có trong ngữ cảnh
_CALC_CITE = "trích dẫn đoạn chứa công thức và mọi đoạn khác đã dùng, nêu căn cứ theo từng ý"
VERIFIED_HEAD = f"KẾT QUẢ TÍNH (đã kiểm theo bảng trường hợp; chép đúng con số, {_CALC_CITE}):"
WITHHELD_BLOCK = (
    "CHƯA TÍNH ĐƯỢC CHẮC CHẮN: phép tính chưa qua bước kiểm ({reason}). Đây là giới hạn của bước "
    "tính, không phải ngữ cảnh thiếu căn cứ: nếu các đoạn có quy định trả lời được câu hỏi thì "
    "`has_basis` vẫn là true; không tự nêu lý do khác (như còn thiếu thông tin) khi câu hỏi và ngữ "
    "cảnh không nói vậy. Nêu công thức và căn cứ, nói rõ chưa tính được con số chắc chắn, không tự "
    "đưa ra con số kết quả; vẫn được nêu các mức, tỷ lệ ghi trong điều luật."
)


def calculations_block(state: State) -> str:
    """Khối kết quả tính cho prompt; rỗng nếu không có phép tính nào.

    Bảng trường hợp (`calc_table`) đạt thì chỉ còn phép tính của bảng; không đạt thì khối dặn không
    đưa con số. Không có bảng thì là các phép tính `calculate` của agent_retrieve như trước.
    """
    calc_state = state.get("calc_table")
    if calc_state is not None and calc_state.status == "withheld":
        reason = calc_state.problems[0] if calc_state.problems else "chưa rõ lỗi"
        return WITHHELD_BLOCK.format(reason=reason)
    calculations = state.get("calculations") or []
    if not calculations:
        return ""
    if calc_state is not None and calc_state.status == "verified":
        lines = []
        for c in calculations:
            lines.append(f"- Kết quả: {c.result_text} {calc_state.unit}".rstrip())
            lines.append(f"- Công thức: {c.expression} (passage_id={c.passage_id})")
            lines += [f"- {step}" for step in c.steps]
        return VERIFIED_HEAD + "\n" + "\n".join(lines)
    lines: list[str] = []
    for c in calculations:
        lines.append(
            f"- {c.expression} với {c.variables} = {c.result_text} "
            f"(công thức từ passage_id={c.passage_id})"
        )
        lines += [f"  CHÚ Ý: {note.removeprefix('LƯU Ý: ')}" for note in c.notes]
    head = f"KẾT QUẢ TÍNH (chép đúng con số, {_CALC_CITE}):"
    if any(c.notes for c in calculations):
        head += (
            "\nPhép tính có dòng CHÚ Ý có thể thiếu dữ kiện hoặc dùng sai tỷ lệ: có phép tính khác"
            " không có CHÚ Ý thì dùng phép tính đó; không có thì nêu rõ trong câu trả lời rằng kết quả"
            " chưa dùng đủ dữ kiện của câu hỏi."
        )
    return head + "\n" + "\n".join(lines)


def _critique_feedback(state: State) -> str | None:
    """Nhận xét của self_critique khi nó gửi về sinh lại; None nếu lượt này không do self_critique."""
    critique = state.get("critique")
    if critique is None or (critique.grounded == "full" and critique.complete):
        return None
    return critique.feedback or "câu trả lời có ý không có trong ngữ cảnh"


def _feedback(state: State) -> str:
    if state.get("draft_answer") is None:
        return ""
    critique = _critique_feedback(state)
    if critique is not None:
        return (
            "\nLượt trước bị đánh giá chưa bám ngữ cảnh. Chỉ giữ ý có trong NGỮ CẢNH, sửa: "
            + critique
        )
    rejected = state.get("rejected_citations") or []
    if not rejected:
        return (
            "\nLượt trước câu trả lời không có trích dẫn nào kiểm chứng được; hãy trích dẫn đúng."
        )
    lines = [f"- passage_id={c.passage_id}, quote={c.quote!r}: {c.reject_reason}" for c in rejected]
    return "\nTrích dẫn bị loại ở lượt trước, hãy sửa:\n" + "\n".join(lines)


def _pending_clarify(state: State) -> bool:
    """Generate được gọi thay cho hỏi lại (nhánh B ở `route_after_grade`): vòng cuối chấm mơ hồ, có
    câu hỏi lại, chưa có bản nháp."""
    return (
        state.get("draft_answer") is None
        and state.get("retrieval_eval") == "ambiguous"
        and bool(state.get("clarify_question"))
    )


def route_after_generate(state: State) -> str:
    """Cạnh sau generate: đang chờ hỏi lại mà bảng trường hợp không đạt thì generate không sinh câu
    trả lời (`draft_answer` vẫn None) nên đi hỏi lại như cũ; còn lại đi verify_citations."""
    return "ask_user" if _pending_clarify(state) else "verify_citations"


def _calc_table(state: State, deps: AgentDeps, kept: list[Passage]) -> CalcTableResult:
    """Bảng trường hợp của câu hỏi: dùng lại khi ngữ cảnh không đổi (lượt sinh lại), không thì tính."""
    ids = [p.passage_id for p in kept]
    previous = state.get("calc_table")
    if previous is not None and previous.context_ids == ids:
        return previous
    as_of = state.get("as_of")
    passages, _ = fit_context(
        calc_passages(kept, state.get("calculations") or []),
        deps.count_tokens,
        deps.settings.calc_table_context_budget_tokens,
        as_of,
        max_passage_tokens=deps.settings.generate_passage_max_tokens,
    )
    context_text = "\n\n".join(format_passage(p, as_of) for p in passages)
    cards = None
    if deps.settings.formula_cards_enabled:
        cards = candidate_cards(load_cards(deps.settings.formula_cards_dir), passages)
    result = run_calc_table(query_of(state), passages, context_text, deps, cards)
    return result.model_copy(update={"context_ids": ids})


def _to_citation(generated: GeneratedCitation, by_id: dict[str, Passage]) -> Citation:
    passage = by_id.get(generated.passage_id)
    return Citation(
        passage_id=generated.passage_id,
        doc_id=passage.doc_id if passage else "",
        citation=passage.citation if passage else "",
        doc_num=passage.doc_num if passage else None,
        article_number=passage.article_number if passage else None,
        clause_number=passage.clause_number if passage else None,
        source_url=passage.source_url if passage else None,
        quote=generated.quote,
    )


def generate(state: State, deps: AgentDeps, *, use_calc_table: bool = False) -> dict[str, Any]:
    """Sinh câu trả lời và trích dẫn từ `context`; ngữ cảnh rỗng thì không gọi LLM, `has_basis=False`.

    `use_calc_table`: chỉ graph agent bật (bước bảng trường hợp khi cờ `calc_table_enabled`); bản cơ
    sở (cấu hình 3) dùng chung node này nên không đổi khi cờ bật."""
    is_retry = state.get("draft_answer") is not None
    regenerations = state.get("regenerations", 0) + (1 if is_retry else 0)
    rounds = state.get("critique_rounds", 0)
    if is_retry and _critique_feedback(state) is not None:
        rounds += 1
    context = state.get("context") or []
    if not context:
        return {
            "draft_answer": "",
            "citations": [],
            "rejected_citations": [],
            "has_basis": False,
            "regenerations": regenerations,
            "critique_rounds": rounds,
            "critique": None,
        }
    kept, dropped = fit_context(
        context,
        deps.count_tokens,
        deps.settings.generate_context_budget_tokens,
        state.get("as_of"),
        max_passage_tokens=deps.settings.generate_passage_max_tokens,
    )
    warnings = [f"bỏ {dropped} đoạn vì vượt ngân sách token ngữ cảnh"] if dropped else []
    updates: dict[str, Any] = {}
    if use_calc_table and needs_calc(state, deps.settings):
        calc_state = _calc_table(state, deps, kept)
        if _pending_clarify(state) and calc_state.status != "verified":
            # Đi hỏi lại: giữ `calculations` của agent_retrieve để vòng sau (lời gọi trùng trả từ cache,
            # không ghi lại) rerank vẫn giữ đoạn công thức. Không ghi `context` đã cắt theo ngân sách:
            # tắt HITL thì finalize và escalation đọc `context` như nhánh hỏi lại không qua generate
            return {"calc_table": calc_state, "warnings": warnings}
        updates["calc_table"] = calc_state
        if calc_state.status == "verified" and calc_state.calculation is not None:
            updates["calculations"] = [calc_state.calculation]
        elif calc_state.status == "withheld":
            updates["calculations"] = []
    view = cast(State, {**state, **updates})
    system, user_template = load_prompt("generate")
    user = user_template.format(
        context="\n\n".join(format_passage(p, state.get("as_of")) for p in kept),
        question=query_of(state),
        warnings=retrieval_warnings(state, kept),
        as_of=as_of_block(state),
        calculations=calculations_block(view),
        history=followup_history_block(state),
        feedback=_feedback(state),
    )
    try:
        result = invoke_structured(
            deps.llm, GeneratedAnswer, [SystemMessage(content=system), HumanMessage(content=user)]
        )
    except (StructuredOutputError, ValidationError) as exc:
        log.warning("generate lỗi, coi như không đủ căn cứ", exc_info=True)
        return {
            "context": kept,
            "draft_answer": "",
            "citations": [],
            "rejected_citations": [],
            "has_basis": False,
            "regenerations": regenerations,
            "critique_rounds": rounds,
            "critique": None,
            **updates,
            "warnings": [
                *warnings,
                f"generate lỗi, coi như không đủ căn cứ: {type(exc).__name__}",
            ],
        }
    by_id = {p.passage_id: p for p in kept}
    return {
        "context": kept,
        "draft_answer": result.answer.strip(),
        "citations": [_to_citation(c, by_id) for c in result.citations],
        "rejected_citations": [],
        "has_basis": result.has_basis,
        "regenerations": regenerations,
        "critique_rounds": rounds,
        "critique": None,
        **updates,
        "warnings": warnings,
    }
