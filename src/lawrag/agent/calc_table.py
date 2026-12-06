"""Bảng trường hợp cho câu tính toán: mô hình chép quy tắc, code chọn trường hợp và tính (deviation #78).

Buổi đo 07/11, Qwen3-14B chỉ đúng 9/25 câu tính toán của test. Soát 16 câu sai: 9 câu đọc luật sai
(chọn sai trường hợp hay tỷ lệ, quên mức trần, quên làm tròn "cứ đủ 05 năm", quên tính theo tỷ lệ
tháng), 5 câu do luồng xử lý (phép tính đúng mà vẫn hỏi lại, `calc_check` chỉ nhắc nên mô hình bỏ
qua, lời văn đúng quy tắc mà con số chép từ phép tính sai). Cùng code, Qwen3-32B đúng 16/25, Claude
Haiku 5.5 đúng 23/25: phần chọn trường hợp là chỗ mô hình nhỏ yếu nhất.

Cách làm, theo hướng "dịch luật thành biểu diễn hình thức rồi để bộ giải chạy" (Faithful CoT, Jurayj
và cộng sự): mô hình không chọn và không tính, chỉ (1) chép mọi trường hợp của quy tắc trong đoạn
luật thành bảng (điều kiện, công thức, quote nguyên văn) và (2) trích dữ kiện từ câu hỏi (kèm quote).
Code kiểm bảng bằng các phép tất định dưới đây, chọn một trường hợp khớp dữ kiện, rồi tính bằng
bộ đánh giá AST của tool `calculate` (không dùng `eval`). Lỗi nào cũng thành câu tiếng Việt để mô hình
sửa ở lượt làm lại; vẫn lỗi thì không đưa con số. Khác `calc_check` (chỉ nhắc trong Observation của
vòng ReAct), các phép kiểm ở đây là bắt buộc.

Phép kiểm, theo thứ tự (`check_table`):

1. cấu trúc: có dữ kiện, có trường hợp, tên dữ kiện hợp lệ và không trùng;
2. quote dữ kiện nằm trong câu hỏi, giá trị khớp số trong quote (chia 100 với phần trăm, N + M/12 hay
   N×12 + M với "N năm M tháng", 0/1 với điều kiện có/không); dữ kiện không có quote (điều kiện có/không
   câu hỏi không nêu, giá trị 0) chỉ được dùng trong điều kiện, không được dùng trong công thức; dữ
   kiện 0/1 mà quote có số khác ("12 triệu, không kể phụ cấp") cũng không được dùng trong công thức;
3. mọi số trong câu hỏi nằm trong quote của một dữ kiện;
4. mỗi trường hợp có ít nhất một quote; quote nằm nguyên văn trong một đoạn của ngữ cảnh (công thức hay
   gộp phần "Trong đó" của nghị định với khoản luật gốc, như `calc_check`), và ít nhất một quote nằm
   trong đoạn `passage_id` (so cả cấp Điều và Khoản; mã văn bản trơn không phải một đoạn);
5. mọi tên dùng trong điều kiện và công thức là dữ kiện;
6. điều kiện và công thức đúng cú pháp;
7. đúng một trường hợp khớp dữ kiện; nhiều trường hợp cùng khớp mà công thức cho cùng một kết quả
   (luật và văn bản hướng dẫn nhắc lại một mức) thì chọn trường hợp đầu qua được phép kiểm 8–10,
   khác kết quả mới là lỗi;
8. tỷ lệ trong công thức của trường hợp được chọn có trong quote của nó (hệ số thập phân viết thẳng
   trong quote như "0,4 tháng" không tính là tỷ lệ); dữ kiện có số được dùng trong công thức của nó hay
   trong điều kiện chọn trường hợp;
9. cụm giới hạn ("tối đa", "không quá", "ít nhất", "tối thiểu", "không thấp hơn" kèm một số, đọc theo
   kiểu Việt Nam: 5.000.000, 20 triệu, 75%) trong quote của trường hợp được chọn có số đó trong công thức
   hay trong điều kiện của trường hợp (75% viết `75%` hay `0.75` đều được); "cứ đủ N" thì công thức có
   `floor` và N;
10. kết quả hữu hạn, không âm;
11. hằng số trong điều kiện (trừ 0 và 1) có trong quote luật của một trường hợp nào đó trong bảng
    hay trong đoạn của chính trường hợp đó: ngưỡng lấy từ điều luật, không tự đặt;
12. dữ kiện là điều kiện câu hỏi nêu rõ (có quote, quote không có số, giá trị 0/1) được dùng trong
    điều kiện hay công thức của ít nhất một trường hợp;
13. câu đang hỏi (câu cuối có "bao nhiêu"/"mấy") hỏi phần "tăng thêm", "chênh lệch", "trả thêm",
    "nhiều hơn" mà công thức của trường hợp được chọn có tỷ lệ % thì công thức đó không được là tổng:
    phải có dấu `-`, hoặc mọi tỷ lệ dưới 100% và thay mọi tỷ lệ bằng 0% thì ra 0;
14. bảng chỉ có một trường hợp thì ngữ cảnh không còn dòng công thức (`vế trái = vế phải`) nào của
    cùng văn bản mà vế trái chưa có trong quote của bảng ("chép ĐỦ mọi trường hợp");
15. đoạn của trường hợp được chọn không có ghi chú cần kiểm hiệu lực (`validity_hint`).

Phép kiểm 11–15 thêm sau buổi đo test 18/11 (deviation #83): bảng kiểm phủ dữ kiện, công thức và
quote nhưng điều kiện chỉ kiểm cú pháp, đại lượng được hỏi và nguồn của trường hợp không kiểm gì.

Thẻ công thức (`formula_cards.py`, deviation #90): Điều trong ngữ cảnh có thẻ thì mô hình chỉ chọn thẻ
và trích dữ kiện (`_card_attempt`); bảng dựng từ thẻ. Các phép kiểm việc chép luật (4, 8, 9, 11, 14 và
"mọi số trong câu hỏi phải có dữ kiện") đã chạy offline trên thẻ nên bỏ; giữ phép kiểm dữ kiện (quote
trong câu hỏi, giá trị khớp quote, đủ dữ kiện thẻ cần), chọn trường hợp (5–7) và kết quả (10, 13, 15).
Dữ kiện câu hỏi không nêu mà mô hình vẫn điền (giá trị bằng mặc định của thẻ, hay số 0 không có căn cứ)
được bỏ trước khi dựng bảng (`drop_unstated_facts`); dữ kiện số bằng 0 từ câu phủ định ("không có phụ
cấp") là hợp lệ. Đoạn của trường hợp được chọn phải có trong ngữ cảnh để câu trả lời trích được. Không có thẻ, mô hình
báo không thẻ nào đúng, hay thẻ không đạt sau lượt làm lại thì đi bảng tự chép như trước.
"""

from __future__ import annotations

import ast
import logging
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import ValidationError

from lawrag.agent.calc_check import (
    expression_literals,
    format_vn,
    question_numbers,
    rates_not_in_passage,
)
from lawrag.agent.deps import AgentDeps
from lawrag.agent.llm import StructuredOutputError, invoke_structured, load_prompt
from lawrag.agent.nodes.retrieve import query_of
from lawrag.agent.quote_match import normalize_text, quote_in_text
from lawrag.agent.state import (
    CalcCase,
    CalcFact,
    CalcTable,
    CalcTableResult,
    Calculation,
    CardFacts,
    State,
    passage_id_prefixes,
)
from lawrag.config import Settings
from lawrag.numbers import numbers_in
from lawrag.tools.base import Passage
from lawrag.tools.calculate import (
    CalculateInput,
    UnsafeExpressionError,
    calculate,
    evaluate_condition,
    normalize_expression,
)

if TYPE_CHECKING:
    from lawrag.agent.formula_cards import CardFact, FormulaCard

log = logging.getLogger(__name__)

_NAME_RE = re.compile(r"^[a-z_][a-z0-9_]*$")
_ASK_RE = re.compile(r"\bbao nhiêu\b|\bmấy\b", re.IGNORECASE)
# Từ cho thấy quote là một điều kiện có/không ("dưới 15 năm", "đủ 12 tháng"): giá trị 0/1 hợp lệ
_CONDITION_WORDS = ("dưới", "trên", "từ đủ", "đủ", "chưa", "không", "hơn", "quá")
_YEAR_MONTH_RE = re.compile(r"(\d+)\s*năm\s*(\d+)\s*tháng", re.IGNORECASE)
# Cụm giới hạn kèm số; phần số (nhóm 2) đọc bằng `numbers_in` để hiểu 5.000.000, 20 triệu, 75%
_BOUND_RE = re.compile(
    r"(tối đa|không (?:được )?(?:vượt )?quá|ít nhất|tối thiểu|không (?:được )?thấp hơn)"
    r"((?:\s+(?:phải|là|bằng|đến|tới))*\s+\d[\d.,]*"
    r"(?:\s*(?:%|phần trăm|nghìn|ngàn|triệu|tỷ|tỉ)(?!\w))?)",
    re.IGNORECASE,
)
_STEP_RE = re.compile(r"cứ\s+(?:đủ|mỗi)\s+(\d+)", re.IGNORECASE)
_FUNCTIONS = frozenset({"min", "max", "round", "floor"})
# Câu hỏi hỏi phần tăng thêm chứ không hỏi tổng (phép kiểm 13)
_EXTRA_RE = re.compile(r"tăng thêm|chênh lệch|trả thêm|nhiều hơn", re.IGNORECASE)
_SENTENCE_RE = re.compile(r"(?<=[.?!])\s+")
# Tỷ lệ phần trăm viết trong biểu thức, cùng ranh giới với `expression_literals`
_RATE_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*%")
# Dòng công thức của văn bản: "<vế trái> = <vế phải>", vế phải có phép nhân hay tỷ lệ (phép kiểm 14)
_ENUM_RE = re.compile(r"^(?:\d+\.|[a-zđ]\)|-|\+)\s*")
_TIMES_RE = re.compile(r"\sx\s|×|\*|%")
# Dấu hiệu đoạn có tỷ lệ hay công thức, để xếp lên trước khi dựng ngữ cảnh cho bước bảng
_FORMULA_HINT_RE = re.compile(
    r"\d+(?:[.,]\d+)?\s*%|tháng tiền lương|lần mức|tính như sau|công thức", re.IGNORECASE
)


@dataclass(frozen=True)
class CalcSolution:
    """Lời giải của một bảng đạt mọi phép kiểm."""

    chosen: int  # chỉ số (từ 0) trường hợp được chọn
    calculation: Calculation


def needs_calc(state: State, settings: Settings) -> bool:
    """Câu hỏi đi bước bảng trường hợp: cờ bật (cả `calculate`), và Agent đã gọi `calculate` hoặc câu
    hỏi có số liệu kèm "bao nhiêu"/"mấy". Mô hình vẫn có thể báo không cần tính."""
    if not (settings.calc_table_enabled and settings.calculate_enabled):
        return False
    if state.get("calculations"):
        return True
    question = query_of(state)
    return bool(question_numbers(question)) and bool(_ASK_RE.search(question))


def _related(a: str, b: str) -> bool:
    """Hai passage_id cùng chỉ một đoạn hoặc đoạn này chứa đoạn kia (Điều và Khoản của nó)."""
    return a in passage_id_prefixes(b) or b in passage_id_prefixes(a)


def calc_passages(passages: list[Passage], calculations: list[Calculation]) -> list[Passage]:
    """Xếp đoạn cho bước bảng: đoạn chứa công thức của phép tính Agent đã gọi, rồi đoạn có tỷ lệ hay
    công thức, rồi phần còn lại; trong từng nhóm giữ thứ tự rerank.

    Ngân sách của bước bảng (`calc_table_context_budget_tokens`) nhỏ hơn của generate, nên nếu giữ
    nguyên thứ tự thì đoạn công thức đứng cuối ngữ cảnh có thể bị cắt mất.
    """
    cited = [c.passage_id for c in calculations]

    def tier(passage: Passage) -> int:
        if any(_related(passage.passage_id, pid) for pid in cited):
            return 0
        return 1 if _FORMULA_HINT_RE.search(passage.text) else 2

    return sorted(passages, key=tier)


def _close(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-9)


def _numeric_values(quote: str) -> list[float]:
    """Giá trị số đọc được từ quote: số trong quote, phần trăm chia 100, "N năm M tháng"."""
    numbers = numbers_in(quote)
    values = list(numbers)
    if "%" in quote or "phần trăm" in quote.casefold():
        values += [n / 100 for n in numbers]
    for years, months in _YEAR_MONTH_RE.findall(quote):
        values += [int(years) + int(months) / 12, int(years) * 12 + int(months)]
    return values


def _allowed_values(quote: str) -> list[float]:
    """Giá trị hợp lệ của một dữ kiện theo quote của nó: giá trị số, thêm 0/1 khi quote là điều kiện
    có/không."""
    allowed = _numeric_values(quote)
    lowered = quote.casefold()
    if not numbers_in(quote) or any(word in lowered for word in _CONDITION_WORDS):
        allowed += [0.0, 1.0]
    return allowed


_NEGATION_RE = re.compile(r"\b(?:không|chưa)\b", re.IGNORECASE)


def _negated_zero(value: float, quote: str) -> bool:
    """Dữ kiện số bằng 0 từ câu phủ định không kèm số ("không có phụ cấp", "chưa có thâm niên")."""
    return _close(value, 0) and not numbers_in(quote) and bool(_NEGATION_RE.search(quote))


def _card_fact_supported(fact: CalcFact, spec: CardFact, question: str) -> bool:
    """Dữ kiện của thẻ có căn cứ trong câu hỏi: quote nằm trong câu hỏi và giá trị khớp quote (cờ là
    0/1; dữ kiện số khớp số trong quote, hoặc bằng 0 khi quote là câu phủ định)."""
    if not fact.quote.strip() or not quote_in_text(fact.quote, question):
        return False
    if spec.kind == "flag":
        return fact.value in (0, 1)
    return _negated_zero(fact.value, fact.quote) or any(
        _close(fact.value, a) for a in _numeric_values(fact.quote)
    )


def drop_unstated_facts(card: FormulaCard, facts: list[CalcFact], question: str) -> list[CalcFact]:
    """Bỏ dữ kiện mô hình điền cho điều câu hỏi không nêu, trước khi dựng bảng từ thẻ.

    Dữ kiện không có căn cứ trong câu hỏi (quote rỗng, quote không có trong câu hỏi, hay giá trị không
    khớp quote) mà giá trị bằng mặc định của thẻ, hoặc là dữ kiện số bằng 0, là cách mô hình nói "câu
    hỏi không nêu": bỏ ra để dùng mặc định của thẻ, thẻ không có mặc định thì trường hợp cần dữ kiện đó
    báo thiếu thay vì tính với 0. Dữ kiện khác không có căn cứ giữ lại để phép kiểm báo lỗi."""
    kept = []
    for fact in facts:
        spec = card.fact(fact.name)
        if spec is not None and not _card_fact_supported(fact, spec, question):
            if spec.default is not None and _close(fact.value, spec.default):
                continue
            if spec.kind == "number" and _close(fact.value, 0):
                continue
        kept.append(fact)
    return kept


def _flag_with_number(value: float, quote: str) -> bool:
    """Giá trị 0/1 chỉ hợp lệ nhờ từ điều kiện, trong khi quote có số mà giá trị không khớp số đó."""
    return bool(numbers_in(quote)) and not any(_close(value, a) for a in _numeric_values(quote))


def _passage_text(passage_id: str, passages: list[Passage]) -> str | None:
    """Nguyên văn đoạn `passage_id`: chính nó hay Điều chứa nó; không có thì ghép các Khoản con.

    Mã văn bản trơn (`139264`) không phải một đoạn (như `passage_id_prefixes`): trả None, không ghép
    mọi đoạn của văn bản."""
    if ":" not in passage_id:
        return None
    by_id = {p.passage_id: p for p in passages}
    for pid in passage_id_prefixes(passage_id):
        if pid in by_id:
            return by_id[pid].text
    children = [p.text for p in passages if p.passage_id.startswith(passage_id + ":")]
    return "\n".join(children) if children else None


def _cited_id(case: CalcCase, passages: list[Passage]) -> str:
    """Id đoạn trong ngữ cảnh mà câu trả lời trích được cho phép tính: chính `passage_id`, Điều chứa
    nó, hoặc Khoản con đầu tiên chứa một quote của trường hợp (bảng ghi id cấp Điều khi ngữ cảnh chỉ
    có các Khoản; verify_citations tra trích dẫn theo đúng id)."""
    ids = {p.passage_id for p in passages}
    for pid in passage_id_prefixes(case.passage_id):
        if pid in ids:
            return pid
    children = [p for p in passages if p.passage_id.startswith(case.passage_id + ":")]
    for passage in children:
        if any(quote_in_text(q, passage.text) for q in case.quotes):
            return passage.passage_id
    return children[0].passage_id if children else case.passage_id


def _formula_names(table: CalcTable) -> set[str]:
    """Tên dữ kiện dùng trong công thức của mọi trường hợp."""
    return {n for case in table.cases for n in (_names(case.formula) or set())}


def _formula_lhs(line: str, need_rhs: bool = True) -> str | None:
    """Vế trái của một dòng công thức (`Tiền lương làm thêm giờ = ... x 150% x ...`), hoặc None.

    Dòng dạng bảng (`| vế trái | = | vế phải |`) bỏ dấu cột trước; bỏ số thứ tự đầu dòng ("1.", "a)").
    Vế trái bắt đầu bằng chữ hoa, 2–15 từ; vế phải có phép nhân hay tỷ lệ (`need_rhs=False` cho quote
    của bảng, hay chép công thức đến giữa vế phải)."""
    line = _ENUM_RE.sub("", " ".join(line.replace("|", " ").split()))
    if "=" not in line:
        return None
    lhs, rhs = (part.strip() for part in line.split("=", 1))
    if not lhs or not lhs[0].isupper() or not 2 <= len(lhs.split()) <= 15:
        return None
    return lhs if not need_rhs or _TIMES_RE.search(f" {rhs} ") else None


def _norm(text: str) -> str:
    return normalize_text(text).rstrip(" .;:")


def _uncopied_formulas(table: CalcTable, passages: list[Passage]) -> list[tuple[str, str]]:
    """Phép kiểm 14: bảng một trường hợp, các dòng công thức (vế trái, passage_id) của đoạn cùng văn
    bản mà vế trái chưa là vế trái của một quote trong bảng (so khớp đúng, không theo chuỗi con:
    "Tiền lương làm thêm giờ" nằm trong "Tiền lương làm thêm giờ vào ban đêm" mà là công thức khác)."""
    if len(table.cases) != 1:
        return []
    doc_id = table.cases[0].passage_id.split(":", 1)[0]
    copied = {
        _norm(lhs)
        for case in table.cases
        for quote in case.quotes
        if (lhs := _formula_lhs(quote, need_rhs=False)) is not None
    }
    found: dict[str, tuple[str, str]] = {}
    for passage in passages:
        if passage.doc_id != doc_id:
            continue
        for line in passage.text.splitlines():
            lhs = _formula_lhs(line)
            if lhs is not None and _norm(lhs) not in copied:
                found.setdefault(_norm(lhs), (lhs, passage.passage_id))
    return list(found.values())


def _asking_sentence(question: str) -> str:
    """Câu đang hỏi: câu cuối có "bao nhiêu"/"mấy" (tách câu ở dấu . ? ! theo sau là khoảng trắng,
    nên "60.000" không bị tách); không có thì rỗng."""
    asking = [s for s in _SENTENCE_RE.split(question) if _ASK_RE.search(s)]
    return asking[-1] if asking else ""


def _computes_total(params: CalculateInput) -> bool:
    """Phép kiểm 13: công thức có tỷ lệ % mà tính tổng (lương gốc cộng phần tăng thêm).

    Có dấu `-` thì coi là đã trừ phần lương gốc. Không có tỷ lệ % thì không đọc được phần nào là lương
    gốc nên không bắt (`floor(so_nam / 5)` hỏi số ngày tăng thêm là đúng). Còn lại là tổng khi có tỷ lệ
    từ 100% trở lên, hoặc thay mọi tỷ lệ bằng 0% mà kết quả vẫn khác 0 (có số hạng lương gốc)."""
    rates = [float(r) for r in _RATE_RE.findall(params.expression)]
    if not rates or "-" in params.expression:
        return False
    if any(r >= 100 for r in rates):
        return True
    zeroed = params.model_copy(update={"expression": _RATE_RE.sub("0%", params.expression)})
    result = calculate(None, zeroed).result
    # Công thức lỗi đã có phép kiểm 10 báo
    return result is not None and not _close(result, 0.0)


@lru_cache(maxsize=1024)
def _names(expression: str) -> frozenset[str] | None:
    """Tên biến trong biểu thức (bỏ tên hàm); None nếu sai cú pháp. Rỗng thì không có tên nào.

    Cache theo chuỗi biểu thức: các phép kiểm hỏi lại cùng điều kiện và công thức nhiều lần (mỗi
    trường hợp, mỗi lượt làm lại), nên mỗi biểu thức chỉ parse AST một lần."""
    if not expression.strip():
        return frozenset()
    try:
        tree = ast.parse(normalize_expression(expression), mode="eval")
    except (SyntaxError, UnsafeExpressionError):
        return None
    return frozenset(
        node.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Name)
        and node.id not in _FUNCTIONS
        and node.id.lower()
        not in ("true", "false")  # hằng logic kiểu JSON, `evaluate_condition` hiểu
    )


def _check_facts(table: CalcTable, question: str) -> list[str]:
    problems: list[str] = []
    if not table.facts:
        problems.append("chưa có dữ kiện nào")
    if not table.cases:
        problems.append("chưa có trường hợp nào")
    names = [f.name for f in table.facts]
    problems += [f"tên dữ kiện không hợp lệ: {n}" for n in names if not _NAME_RE.match(n)]
    problems += [
        f"tên dữ kiện bị trùng: {n}" for n in sorted({n for n in names if names.count(n) > 1})
    ]
    in_formula = _formula_names(table)
    for fact in table.facts:
        if not fact.quote.strip():
            if fact.value != 0:
                problems.append(f"dữ kiện {fact.name} khác 0 nhưng thiếu quote")
            elif fact.name in in_formula:
                # Câu hỏi không nêu một số mà công thức cần: đặt bằng 0 là ra con số sai mà vẫn "đạt"
                problems.append(
                    f"dữ kiện {fact.name} dùng trong công thức nhưng không có quote trong câu hỏi; "
                    "câu hỏi không nêu số này thì không tự đặt bằng 0"
                )
            continue
        if not quote_in_text(fact.quote, question):
            problems.append(f"dữ kiện {fact.name}: quote không có trong câu hỏi")
        elif not any(_close(fact.value, a) for a in _allowed_values(fact.quote)):
            problems.append(
                f"dữ kiện {fact.name}: giá trị {format_vn(fact.value)} không khớp số trong quote "
                f"'{fact.quote}'"
            )
        elif fact.name in in_formula and _flag_with_number(fact.value, fact.quote):
            # "12 triệu, không kể phụ cấp": chữ "không" cho phép 0/1, nhưng đưa 0/1 vào công thức là
            # bỏ con số 12 triệu mà vẫn qua phép kiểm 2 và 3
            problems.append(
                f"dữ kiện {fact.name}: giá trị {format_vn(fact.value)} là cờ có/không nhưng quote "
                f"'{fact.quote}' có số và dữ kiện được dùng trong công thức; dùng đúng số trong quote, "
                "cờ có/không chỉ dùng trong điều kiện"
            )
    # Phép kiểm 12: điều kiện có/không câu hỏi nêu rõ ("không làm thêm giờ") mà bảng không phân biệt
    used = in_formula | {n for case in table.cases for n in (_names(case.when) or set())}
    problems += [
        f"dữ kiện {fact.name} là điều kiện câu hỏi nêu rõ ('{fact.quote}') nhưng không trường hợp "
        "nào dùng; ghi điều kiện áp dụng của từng công thức theo dữ kiện này"
        for fact in table.facts
        if fact.quote.strip()
        and not numbers_in(fact.quote)
        and fact.value in (0, 1)
        and fact.name not in used
    ]
    quoted = [n for f in table.facts if f.quote for n in numbers_in(f.quote)]
    for number in dict.fromkeys(question_numbers(question)):
        if not any(_close(number, q) for q in quoted):
            problems.append(
                f"câu hỏi có số {format_vn(number)} nhưng không dữ kiện nào chứa số này trong quote"
            )
    return problems


def _check_card_facts(table: CalcTable, card: FormulaCard, question: str) -> list[str]:
    """Phép kiểm dữ kiện của bảng dựng từ thẻ: tên là dữ kiện của thẻ, không trùng, quote nằm trong
    câu hỏi, giá trị khớp số trong quote (cờ có/không là 0/1). Dữ kiện mặc định của thẻ quote rỗng.

    Không bắt mọi số của câu hỏi phải có dữ kiện: thẻ đã định đại lượng nào vào công thức, số khác
    của câu hỏi (năm, số hiệu, chi tiết bên lề) không đổi phép tính."""
    problems: list[str] = []
    names = [f.name for f in table.facts]
    problems += [f"dữ kiện bị trùng: {n}" for n in sorted({n for n in names if names.count(n) > 1})]
    for fact in table.facts:
        spec = card.fact(fact.name)
        if spec is None:
            problems.append(f"dữ kiện {fact.name} không có trong thẻ {card.id}")
            continue
        if not fact.quote.strip():
            if spec.default is None or not _close(fact.value, spec.default):
                problems.append(
                    f"dữ kiện {fact.name} thiếu quote trong câu hỏi; chép nguyên văn cụm câu hỏi nêu "
                    "dữ kiện này, câu hỏi không nêu thì bỏ dữ kiện ra"
                )
            continue
        if not quote_in_text(fact.quote, question):
            problems.append(f"dữ kiện {fact.name}: quote không có trong câu hỏi")
        elif spec.kind == "flag" and fact.value not in (0, 1):
            problems.append(f"dữ kiện {fact.name} là điều kiện có/không, giá trị phải là 1 hoặc 0")
        elif spec.kind == "number" and not (
            _negated_zero(fact.value, fact.quote)
            or any(_close(fact.value, a) for a in _numeric_values(fact.quote))
        ):
            problems.append(
                f"dữ kiện {fact.name}: giá trị {format_vn(fact.value)} không khớp số trong quote "
                f"'{fact.quote}'"
            )
    return problems


def _missing_card_facts(table: CalcTable, card: FormulaCard, chosen: int) -> list[str]:
    """Dữ kiện trường hợp được chọn cần mà câu hỏi không nêu và thẻ không có mặc định."""
    case = table.cases[chosen]
    given = {f.name for f in table.facts}
    needed = (_names(case.formula) or set()) | (_names(case.when) or set())
    return [
        f"thiếu dữ kiện {n} ({spec.description}); câu hỏi không nêu thì không tính được"
        for n in sorted(needed - given)
        if (spec := card.fact(n)) is not None
    ]


def _same_result(table: CalcTable, matched: list[int]) -> bool:
    """Mọi trường hợp khớp cho cùng một kết quả: chọn trường hợp nào cũng ra một con số.

    Gặp khi luật và văn bản hướng dẫn nhắc lại cùng một mức (lượt dev 17/11: Điều 98 BLLĐ và Điều 55
    Nghị định 145/2020 cùng "ít nhất bằng 300%"); khác kết quả hay có công thức lỗi thì vẫn mơ hồ.
    """
    values = {f.name: f.value for f in table.facts}
    results: list[float] = []
    for i in matched:
        case = table.cases[i]
        used = {n: values[n] for n in sorted(_names(case.formula) or set()) if n in values}
        params = CalculateInput(expression=case.formula, variables=used, passage_id=case.passage_id)
        result = calculate(None, params)
        if result.error is not None or result.result is None:
            return False
        results.append(result.result)
    return all(_close(results[0], r) for r in results[1:])


def _check_cases(
    table: CalcTable, passages: list[Passage], card: FormulaCard | None = None
) -> tuple[list[str], list[int]]:
    """Phép kiểm 4–7; trả (lỗi, chỉ số các trường hợp khớp dữ kiện). Nhiều trường hợp khớp mà khác
    kết quả là lỗi và trả danh sách rỗng. Bảng của thẻ (`card`) bỏ phép kiểm chép luật (4, 11, 14):
    đã kiểm offline, và trường hợp không áp dụng không cần có đoạn trong ngữ cảnh."""
    problems: list[str] = []
    values = {f.name: f.value for f in table.facts}
    matched: list[int] = []
    all_evaluated = True  # mọi điều kiện xét được: khi đó mới kết luận "không trường hợp nào khớp"
    # Phép kiểm 11: ngưỡng trong điều kiện lấy từ quote của mọi trường hợp (trường hợp "ngược lại" dùng
    # ngưỡng nêu ở trường hợp anh em) hay từ đoạn của chính trường hợp đó
    table_numbers = [v for case in table.cases for q in case.quotes for v in _numeric_values(q)]
    for i, case in enumerate(table.cases):
        label = f"trường hợp {i + 1}"
        if card is not None:
            when_names = _names(case.when)
            unknown = sorted(n for n in (when_names or set()) if n not in values)
            if when_names is None or unknown:
                # Dữ kiện câu hỏi không nêu: điều kiện không xét được, `_missing_card_facts` báo
                all_evaluated = False
                continue
            try:
                if evaluate_condition(case.when, values):
                    matched.append(i)
            except UnsafeExpressionError as exc:
                all_evaluated = False
                problems.append(f"{label}: điều kiện lỗi: {exc}")
            continue
        own = _passage_text(case.passage_id, passages)
        grounded = table_numbers + (_numeric_values(own) if own is not None else [])
        problems += [
            f"{label}: điều kiện dùng số {format_vn(value)} không có trong quote luật nào của bảng; "
            "ngưỡng phải lấy từ điều luật, số liệu của câu hỏi đã nằm trong dữ kiện"
            for value in dict.fromkeys(v for v, _ in expression_literals(case.when))
            if value not in (0, 1) and not any(_close(value, n) for n in grounded)
        ]
        if own is None:
            problems.append(f"{label}: passage_id {case.passage_id} không có trong ngữ cảnh")
        if not case.quotes:
            problems.append(f"{label}: thiếu quote nguyên văn câu luật nêu trường hợp này")
        missing = [q for q in case.quotes if not any(quote_in_text(q, p.text) for p in passages)]
        problems += [
            f"{label}: quote '{q}' không khớp nguyên văn đoạn nào trong ngữ cảnh" for q in missing
        ]
        if own is not None and case.quotes and not missing:
            if not any(quote_in_text(q, own) for q in case.quotes):
                problems.append(
                    f"{label}: không quote nào nằm trong đoạn {case.passage_id}; passage_id là mã "
                    "đoạn chứa quy tắc của trường hợp này"
                )
        when_names, formula_names = _names(case.when), _names(case.formula)
        if formula_names is None:
            problems.append(f"{label}: công thức lỗi: sai cú pháp")
        unknown = sorted(
            n for n in (when_names or set()) | (formula_names or set()) if n not in values
        )
        problems += [f"{label}: biến {n} chưa có trong dữ kiện" for n in unknown]
        if when_names is None:
            problems.append(f"{label}: điều kiện lỗi: sai cú pháp")
        if when_names is None or unknown:
            all_evaluated = False
            continue
        try:
            if evaluate_condition(case.when, values):
                matched.append(i)
        except UnsafeExpressionError as exc:
            all_evaluated = False
            problems.append(f"{label}: điều kiện lỗi: {exc}")
    if card is None:
        problems += [
            f"ngữ cảnh còn công thức '{lhs} = …' ở đoạn {pid} mà bảng chỉ chép một trường hợp; chép "
            "thêm mỗi công thức thành một trường hợp với điều kiện áp dụng của nó"
            for lhs, pid in _uncopied_formulas(table, passages)
        ]
    if table.cases and not matched and all_evaluated:
        problems.append(
            "không trường hợp nào khớp dữ kiện; sửa điều kiện hoặc dữ kiện"
            if card is None
            else "không trường hợp nào của thẻ khớp dữ kiện; kiểm lại các điều kiện có/không"
        )
    if len(matched) > 1 and not _same_result(table, matched):
        listed = ", ".join(str(i + 1) for i in matched)
        problems.append(f"nhiều trường hợp cùng khớp ({listed}); sửa điều kiện cho loại trừ nhau")
        matched = []
    return problems, matched


def _check_chosen(
    table: CalcTable,
    chosen: int,
    question: str,
    passages: list[Passage],
    card: FormulaCard | None = None,
) -> tuple[list[str], Calculation | None]:
    """Phép kiểm 8–10, 13, 15 trên trường hợp được chọn; đạt thì tính. Bảng của thẻ bỏ 8, 9 và phép
    kiểm số của câu hỏi chưa dùng (thẻ đã kiểm offline), thêm: đủ dữ kiện và đoạn có trong ngữ cảnh."""
    case = table.cases[chosen]
    label = f"trường hợp {chosen + 1}"
    quotes = " ".join(case.quotes)
    values = {f.name: f.value for f in table.facts}
    used = {n: values[n] for n in sorted(_names(case.formula) or set()) if n in values}
    cited = _cited_id(case, passages)
    params = CalculateInput(expression=case.formula, variables=used, passage_id=cited)
    quote_numbers = numbers_in(quotes)
    if card is not None:
        return _check_card_chosen(table, chosen, question, passages, card, params, cited)
    problems = [
        f"{label}: tỷ lệ {format_vn(rate)}% không có trong quote của trường hợp"
        for value, rate in rates_not_in_passage(params, quotes)
        # Hệ số thập phân viết thẳng trong quote ("cộng thêm 0,4 tháng tiền lương") không phải tỷ lệ
        if not (value != rate and any(_close(value, n) for n in quote_numbers))
    ]
    # Spec: mọi số liệu của câu hỏi phải được dùng, ở công thức của trường hợp này hay ở điều kiện
    # chọn trường hợp (lượt dev 17/11: công thức bỏ quên số giờ mà bảng vẫn đạt)
    in_use = (_names(case.formula) or set()) | {
        n for c in table.cases for n in (_names(c.when) or set())
    }
    problems += [
        f"dữ kiện {fact.name} có số trong câu hỏi nhưng {label} không dùng; đưa vào công thức nếu đó "
        "là số liệu của phép tính"
        for fact in table.facts
        if fact.quote.strip() and question_numbers(fact.quote) and fact.name not in in_use
    ]
    literals = [value for value, _ in expression_literals(case.formula)]
    # Giới hạn áp bằng điều kiện của trường hợp ("không quá 12 giờ" thành `... <= 12` trong `when`)
    # cũng là đã dùng, như khi áp bằng min/max (lượt test 17/11, q2-39)
    applied = literals + [value for value, _ in expression_literals(case.when)]
    for match in _BOUND_RE.finditer(quotes):
        found = numbers_in(match.group(2))
        if not found:
            continue
        bound = found[0]
        percent = "%" in match.group(2) or "phần trăm" in match.group(2).casefold()
        targets = [bound, bound / 100] if percent else [bound]  # 75% viết 75% hay 0.75
        phrase = match.group(1).casefold()
        present = list(applied)
        if phrase in ("ít nhất", "tối thiểu") or "thấp hơn" in phrase:
            # Mức tối thiểu ("ít nhất bằng 02 tháng tiền lương") có thể vào công thức qua dữ kiện câu
            # hỏi cũng nêu số đó (lượt dev 17/11); mức trần thì vẫn phải viết thẳng trong min(...)
            present += list(used.values())
        if not any(_close(target, lit) for target in targets for lit in present):
            problems.append(
                f"{label}: quote có '{match.group(0)}' mà công thức không có số {format_vn(bound)}; áp "
                "giới hạn bằng min/max, hoặc tách quote nếu cụm này thuộc trường hợp khác"
            )
    if _EXTRA_RE.search(_asking_sentence(question)) and _computes_total(params):
        problems.append(
            f"câu hỏi hỏi phần tăng thêm nhưng công thức của {label} tính tổng; lấy phần trả thêm theo "
            "tỷ lệ luật ghi, hoặc lấy tổng trừ phần lương gốc"
        )
    hint = next((p.validity_hint for p in passages if p.passage_id == cited), None)
    if hint:
        problems.append(
            f"{label} lấy từ {cited} có ghi chú cần kiểm hiệu lực ({hint}); dùng quy tắc của văn bản "
            "còn hiệu lực trong ngữ cảnh"
        )
    compact = case.formula.replace(" ", "")
    for match in _STEP_RE.finditer(quotes):
        step = float(match.group(1))
        if "floor(" not in compact or not any(_close(step, lit) for lit in literals):
            problems.append(
                f"{label}: quote có '{match.group(0)}' nên công thức phải dùng floor(...) với số "
                f"{format_vn(step)}"
            )
    result = calculate(None, params)
    if result.error is not None:
        problems.append(f"{label}: công thức lỗi: {result.error}")
    elif result.result is None or not math.isfinite(result.result) or result.result < 0:
        problems.append("kết quả âm hoặc không hữu hạn")
    if problems or result.result_text is None:
        return problems, None
    head = f'Trường hợp {chosen + 1}: {case.when or "luôn áp dụng"} — "{" … ".join(case.quotes)}"'
    return [], Calculation(
        expression=case.formula,
        variables=used,
        passage_id=cited,
        doc_id=result.doc_id,
        result_text=result.result_text,
        steps=[head, *result.steps],
    )


def _check_card_chosen(
    table: CalcTable,
    chosen: int,
    question: str,
    passages: list[Passage],
    card: FormulaCard,
    params: CalculateInput,
    cited: str,
) -> tuple[list[str], Calculation | None]:
    """Phép kiểm 10, 13, 15 cho trường hợp được chọn của bảng dựng từ thẻ, thêm đủ dữ kiện và đoạn
    của trường hợp có trong ngữ cảnh; đạt thì tính."""
    case = table.cases[chosen]
    label = f"trường hợp {chosen + 1} của thẻ {card.id}"
    problems = _missing_card_facts(table, card, chosen)
    if _passage_text(case.passage_id, passages) is None:
        problems.append(f"{label}: đoạn {case.passage_id} chưa có trong ngữ cảnh")
    if problems:
        return problems, None
    if _EXTRA_RE.search(_asking_sentence(question)) and _computes_total(params):
        problems.append(
            f"câu hỏi hỏi phần tăng thêm nhưng {label} tính tổng; thẻ này không đúng đại lượng hỏi"
        )
    hint = next((p.validity_hint for p in passages if p.passage_id == cited), None)
    if hint:
        problems.append(f"{label} lấy từ {cited} có ghi chú cần kiểm hiệu lực ({hint})")
    result = calculate(None, params)
    if result.error is not None:
        problems.append(f"{label}: công thức lỗi: {result.error}")
    elif result.result is None or not math.isfinite(result.result) or result.result < 0:
        problems.append("kết quả âm hoặc không hữu hạn")
    if problems or result.result_text is None:
        return problems, None
    head = (
        f"Thẻ {card.id}, trường hợp {chosen + 1}: {case.when or 'luôn áp dụng'} — "
        f'"{" … ".join(case.quotes)}"'
    )
    return [], Calculation(
        expression=case.formula,
        variables=params.variables,
        passage_id=cited,
        doc_id=result.doc_id,
        result_text=result.result_text,
        steps=[head, *result.steps],
    )


def check_table(
    table: CalcTable,
    question: str,
    passages: list[Passage],
    card: FormulaCard | None = None,
) -> tuple[list[str], CalcSolution | None]:
    """Chạy mọi phép kiểm; có lỗi thì trả (lỗi, None), đạt thì trả ([], lời giải). `card`: bảng
    dựng từ thẻ công thức, chạy bộ phép kiểm của thẻ."""
    if card is None:
        problems = _check_facts(table, question)
    else:
        problems = _check_card_facts(table, card, question)
    case_problems, matched = _check_cases(table, passages, card)
    problems += case_problems
    if not matched:
        if card is not None and not problems:
            # Điều kiện có dữ kiện câu hỏi không nêu nên không xét được trường hợp nào
            given = {f.name for f in table.facts}
            needed = {n for c in table.cases for n in (_names(c.when) or set())} - given
            problems = [
                f"thiếu dữ kiện {n} ({spec.description}) để xét điều kiện của thẻ"
                for n in sorted(needed)
                if (spec := card.fact(n)) is not None
            ] or ["không trường hợp nào của thẻ khớp dữ kiện"]
        return problems, None
    # Nhiều trường hợp khớp cùng kết quả: trường hợp đầu qua phép kiểm 8–10 là căn cứ của con số
    first_problems: list[str] = []
    for chosen in matched:
        chosen_problems, calculation = _check_chosen(table, chosen, question, passages, card)
        if calculation is not None:
            break
        first_problems = first_problems or chosen_problems
    else:
        return problems + first_problems, None
    if problems:
        return problems, None
    return [], CalcSolution(chosen=chosen, calculation=calculation)


def _feedback(table: CalcTable, problems: list[str]) -> str:
    return (
        "BẢNG LƯỢT TRƯỚC:\n"
        + table.model_dump_json()
        + "\nLỖI CẦN SỬA:\n"
        + "\n".join(f"- {p}" for p in problems)
    )


def _card_attempt(
    question: str,
    passages: list[Passage],
    context_text: str,
    cards: list[FormulaCard],
    deps: AgentDeps,
) -> CalcTableResult | None:
    """Lượt thẻ công thức: mô hình chọn thẻ và trích dữ kiện, code dựng bảng từ thẻ rồi kiểm; làm lại
    tối đa `calc_table_retries` lượt kèm lỗi. Trả kết quả `verified`, hoặc None kèm lý do trong
    `CalcTableResult` có `status="skipped"` (mô hình báo không thẻ nào đúng, structured output hỏng,
    hay thẻ không đạt) để generate đi bảng tự chép."""
    from lawrag.agent.formula_cards import card_table, describe_cards

    by_id = {c.id: c for c in cards}
    system, user_template = load_prompt("calc_facts")
    feedback = ""
    problems: list[str] = []
    card_id: str | None = None
    attempts = 0
    for _ in range(deps.settings.calc_table_retries + 1):
        attempts += 1
        user = user_template.format(
            cards=describe_cards(cards), context=context_text, question=question, feedback=feedback
        )
        try:
            choice = invoke_structured(
                deps.llm, CardFacts, [SystemMessage(content=system), HumanMessage(content=user)]
            )
        except (StructuredOutputError, ValidationError) as exc:
            log.warning("thẻ công thức: structured output hỏng", exc_info=True)
            problems = [*problems, f"structured output hỏng: {type(exc).__name__}"]
            break
        if not choice.card_id.strip():
            problems = [*problems, "mô hình báo không thẻ nào đúng đại lượng câu hỏi"]
            break
        card = by_id.get(choice.card_id.strip())
        if card is None:
            problems = [f"không có thẻ {choice.card_id} trong danh sách"]
            feedback = (
                "LỖI CẦN SỬA:\n- "
                + problems[0]
                + f"; mã hợp lệ: {', '.join(by_id)}. Không thẻ nào tính đúng đại lượng câu hỏi "
                "thì để card_id rỗng."
            )
            continue
        card_id = card.id
        table = card_table(card, drop_unstated_facts(card, choice.facts, question))
        problems, solution = check_table(table, question, passages, card)
        if solution is not None:
            return CalcTableResult(
                status="verified",
                attempts=attempts,
                table=table,
                chosen=solution.chosen,
                calculation=solution.calculation,
                unit=card.unit,
                source="card",
                card_id=card.id,
            )
        feedback = (
            f"LƯỢT TRƯỚC: card_id={card.id}, facts={choice.model_dump_json(include={'facts'})}\n"
            "LỖI CẦN SỬA:\n" + "\n".join(f"- {p}" for p in problems)
        )
    return CalcTableResult(
        status="skipped", attempts=attempts, problems=[], card_id=card_id, card_problems=problems
    )


def run_calc_table(
    question: str,
    passages: list[Passage],
    context_text: str,
    deps: AgentDeps,
    cards: list[FormulaCard] | None = None,
) -> CalcTableResult:
    """Gọi LLM chép bảng, kiểm, làm lại tối đa `calc_table_retries` lượt kèm danh sách lỗi.

    `cards`: thẻ công thức ứng viên (Điều trong ngữ cảnh có thẻ, deviation #90); có thì thử lượt thẻ
    trước, đạt thì dùng, không thì đi bảng tự chép và giữ `card_id`, `card_problems` để báo cáo.

    `verified`: đạt mọi phép kiểm, có con số. `withheld`: còn lỗi sau lượt cuối, không đưa con số.
    `skipped`: mô hình báo câu không cần tính, hoặc structured output hỏng ngay lượt đầu (giữ cách cũ);
    sau một bảng không đạt thì hai trường hợp này là `withheld`.
    `context_ids` để trống; generate ghi vào.
    """
    card_info: dict[str, object] = {}
    card_attempts = 0
    if cards:
        card_result = _card_attempt(question, passages, context_text, cards, deps)
        if card_result is not None and card_result.status == "verified":
            return card_result
        if card_result is not None:
            card_attempts = card_result.attempts
            card_info = {
                "card_id": card_result.card_id,
                "card_problems": card_result.card_problems,
            }
    result = _run_llm_table(question, passages, context_text, deps)
    if not card_info:
        return result
    return result.model_copy(update={**card_info, "attempts": result.attempts + card_attempts})


def _run_llm_table(
    question: str, passages: list[Passage], context_text: str, deps: AgentDeps
) -> CalcTableResult:
    """Bảng mô hình tự chép (đường của deviation #78)."""
    system, user_template = load_prompt("calc_table")
    failed: CalcTable | None = None  # bảng lượt trước, không qua phép kiểm
    problems: list[str] = []
    attempts = 0
    for _ in range(deps.settings.calc_table_retries + 1):
        attempts += 1
        feedback = _feedback(failed, problems) if failed is not None else ""
        user = user_template.format(context=context_text, question=question, feedback=feedback)
        try:
            table = invoke_structured(
                deps.llm, CalcTable, [SystemMessage(content=system), HumanMessage(content=user)]
            )
        except (StructuredOutputError, ValidationError) as exc:
            log.warning("bảng trường hợp: structured output hỏng", exc_info=True)
            broken = f"structured output hỏng: {type(exc).__name__}"
            if failed is None:
                return CalcTableResult(status="skipped", attempts=attempts, problems=[broken])
            return CalcTableResult(
                status="withheld", attempts=attempts, problems=[*problems, broken], table=failed
            )
        if not table.needs_calculation:
            if failed is None:
                return CalcTableResult(status="skipped", attempts=attempts, table=table)
            # Bảng lượt trước đã không đạt: báo "không cần tính" ở lượt làm lại không được đưa phép
            # tính chưa kiểm của agent_retrieve trở lại prompt
            return CalcTableResult(
                status="withheld",
                attempts=attempts,
                problems=[*problems, "lượt làm lại báo không cần tính sau khi bảng không đạt"],
                table=failed,
            )
        problems, solution = check_table(table, question, passages)
        if solution is not None:
            return CalcTableResult(
                status="verified",
                attempts=attempts,
                table=table,
                chosen=solution.chosen,
                calculation=solution.calculation,
                unit=table.unit,
            )
        failed = table
    return CalcTableResult(status="withheld", attempts=attempts, problems=problems, table=failed)
