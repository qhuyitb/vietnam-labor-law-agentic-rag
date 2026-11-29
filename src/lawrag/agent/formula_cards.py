"""Cơ sở tri thức công thức: thẻ công thức viết sẵn cho quy tắc tính trong kho (deviation #90).

Bảng trường hợp (`calc_table.py`, deviation #78) bắt mô hình chép lại quy tắc từ điều luật ở mỗi câu
hỏi; lượt đo batch 3 (22/11) có 13/40 câu nhóm 5 tìm đúng căn cứ mà bảng chép không qua phép kiểm nên
không ra con số. Thẻ công thức là bảng đó viết sẵn một lần cho mỗi quy tắc tính của văn bản lõi (kiểu
"rules as code" như OpenFisca, Catala), có quote nguyên văn và người duyệt; lúc chạy mô hình chỉ còn
chọn thẻ và trích dữ kiện của câu hỏi, code chọn trường hợp và tính như cũ.

Phạm vi thẻ chọn theo kho, không theo bộ câu hỏi: quy tắc tính trong văn bản còn hiệu lực của bốn luật
lõi và văn bản hướng dẫn trực tiếp của chúng (`data/formula_cards/README.md`). Mỗi file YAML trong
`data/formula_cards/` là danh sách thẻ của một văn bản.

`make formula-cards-check` kiểm mọi thẻ với `data/processed/chunks.jsonl` (`validate_card`):
quote nằm nguyên văn trong đoạn `passage_id`, tên trong điều kiện và công thức là dữ kiện của thẻ,
biểu thức parse được bằng bộ đánh giá AST của `calculate`, tỷ lệ trong công thức và hằng số trong
điều kiện có trong quote của thẻ.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from lawrag.agent.calc_check import expression_literals, format_vn
from lawrag.agent.quote_match import quote_in_text
from lawrag.agent.state import CalcCase, CalcFact, CalcTable
from lawrag.tools.base import Passage
from lawrag.tools.calculate import UnsafeExpressionError, normalize_expression

FactKind = Literal["number", "flag"]


class CardFact(BaseModel):
    """Một dữ kiện thẻ cần từ câu hỏi. `flag` là điều kiện có/không (1 hoặc 0).

    `default`: giá trị khi câu hỏi không nêu (ví dụ phụ cấp không nêu thì 0, điều kiện đặc biệt
    không nêu thì 0); None thì câu hỏi phải nêu, không thì không tính."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str
    kind: FactKind = "number"
    default: float | None = None


class CardCase(BaseModel):
    """Một trường hợp của quy tắc: điều kiện, công thức, quote nguyên văn trong đoạn `passage_id`."""

    model_config = ConfigDict(extra="forbid")

    passage_id: str
    quotes: list[str]
    when: str = ""
    formula: str
    # Đoạn khác có quote của trường hợp (luật gốc nêu mức, Điều tăng thêm); lúc chạy chỉ `passage_id`
    # phải có trong ngữ cảnh vì câu trả lời trích đoạn đó cho con số
    extra_passages: list[str] = Field(default_factory=list)


class FormulaCard(BaseModel):
    """Một thẻ công thức: một đại lượng tính theo một Điều (có thể nhiều Khoản)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    doc_id: str
    doc_num: str
    article: str
    title: str
    asked: str
    unit: str
    facts: list[CardFact]
    cases: list[CardCase]
    drafted_by: str
    reviewed_by: list[str] = Field(default_factory=list)
    note: str = ""

    def fact(self, name: str) -> CardFact | None:
        return next((f for f in self.facts if f.name == name), None)


def article_key(passage_id: str) -> str:
    """`doc_id:Điều` của một passage_id (`139264:98:1` → `139264:98`); mã văn bản trơn giữ nguyên."""
    return ":".join(passage_id.split(":")[:2])


def load_cards_from(paths: Iterable[Path]) -> list[FormulaCard]:
    cards: list[FormulaCard] = []
    for path in sorted(paths):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
        cards += [FormulaCard.model_validate(item) for item in data]
    ids = [c.id for c in cards]
    duplicated = sorted({i for i in ids if ids.count(i) > 1})
    if duplicated:
        raise ValueError(f"thẻ công thức trùng id: {', '.join(duplicated)}")
    return cards


@lru_cache(maxsize=4)
def load_cards(directory: str) -> tuple[FormulaCard, ...]:
    """Mọi thẻ trong thư mục (đọc một lần mỗi tiến trình); thư mục không có thì rỗng."""
    path = Path(directory)
    if not path.is_dir():
        return ()
    return tuple(load_cards_from(path.glob("*.yaml")))


def candidate_cards(cards: Iterable[FormulaCard], passages: list[Passage]) -> list[FormulaCard]:
    """Thẻ có một trường hợp thuộc Điều đang có trong ngữ cảnh, theo thứ tự đoạn trong ngữ cảnh."""
    order: dict[str, int] = {}
    for i, passage in enumerate(passages):
        order.setdefault(article_key(passage.passage_id), i)
    ranked = []
    for card in cards:
        positions = [order[k] for c in card.cases if (k := article_key(c.passage_id)) in order]
        if positions:
            ranked.append((min(positions), card.id, card))
    return [card for _, _, card in sorted(ranked, key=lambda r: (r[0], r[1]))]


def card_table(card: FormulaCard, facts: list[CalcFact]) -> CalcTable:
    """Bảng trường hợp dựng từ thẻ và dữ kiện mô hình trích; dữ kiện câu hỏi không nêu mà thẻ có
    giá trị mặc định thì thêm vào với quote rỗng."""
    given = {f.name for f in facts}
    defaults = [
        CalcFact(name=f.name, value=f.default, quote="")
        for f in card.facts
        if f.name not in given and f.default is not None
    ]
    return CalcTable(
        needs_calculation=True,
        asked=card.asked,
        unit=card.unit,
        facts=[*facts, *defaults],
        cases=[
            CalcCase(passage_id=c.passage_id, quotes=list(c.quotes), when=c.when, formula=c.formula)
            for c in card.cases
        ],
    )


def describe_cards(cards: list[FormulaCard]) -> str:
    """Khối mô tả thẻ cho prompt chọn thẻ và trích dữ kiện."""
    blocks = []
    for card in cards:
        lines = [
            f"[card_id={card.id}] {card.title} — Điều {card.article} {card.doc_num}",
            f"  Tính: {card.asked} ({card.unit})",
            "  Dữ kiện:",
        ]
        for fact in card.facts:
            kind = "có/không: 1 hoặc 0" if fact.kind == "flag" else "số"
            default = (
                f"; câu hỏi không nêu thì để trống (mặc định {format_vn(fact.default)})"
                if fact.default is not None
                else ""
            )
            lines.append(f"  - {fact.name} ({kind}): {fact.description}{default}")
        lines.append("  Trường hợp:")
        for i, case in enumerate(card.cases, 1):
            lines.append(f"  {i}. khi {case.when or 'luôn áp dụng'}: {case.formula}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def _names(expression: str) -> set[str] | None:
    from lawrag.agent.calc_table import _names as names  # dùng chung cache parse AST

    found = names(expression)
    return None if found is None else set(found)


def validate_card(card: FormulaCard, texts: dict[str, str]) -> list[str]:
    """Phép kiểm offline của một thẻ với nguyên văn đoạn (`passage_id` → chữ); rỗng là đạt."""
    from lawrag.agent.calc_check import rates_not_in_passage
    from lawrag.tools.calculate import CalculateInput

    problems: list[str] = []
    names = [f.name for f in card.facts]
    if len(set(names)) != len(names):
        problems.append("tên dữ kiện bị trùng")
    if not card.cases:
        problems.append("không có trường hợp nào")
    all_quotes = " ".join(q for c in card.cases for q in c.quotes)
    quote_numbers = [v for q in (c for case in card.cases for c in case.quotes) for v in _values(q)]
    for i, case in enumerate(card.cases, 1):
        label = f"{card.id} trường hợp {i}"
        text = _text_of(case.passage_id, texts)
        if text is None:
            problems.append(f"{label}: không có đoạn {case.passage_id} trong kho")
        extra = [_text_of(p, texts) for p in case.extra_passages]
        problems += [
            f"{label}: không có đoạn {p} trong kho"
            for p, t in zip(case.extra_passages, extra, strict=True)
            if t is None
        ]
        sources = [t for t in (text, *extra) if t is not None]
        if not case.quotes:
            problems.append(f"{label}: thiếu quote")
        for quote in case.quotes:
            if sources and not any(quote_in_text(quote, t) for t in sources):
                problems.append(f"{label}: quote không nằm nguyên văn trong đoạn: '{quote}'")
        if (
            text is not None
            and case.quotes
            and not any(quote_in_text(q, text) for q in case.quotes)
        ):
            problems.append(f"{label}: không quote nào nằm trong đoạn {case.passage_id}")
        for expr, part in ((case.when, "điều kiện"), (case.formula, "công thức")):
            try:
                normalize_expression(expr or "1")
            except UnsafeExpressionError as exc:
                problems.append(f"{label}: {part} lỗi: {exc}")
                continue
            found = _names(expr) if expr else set()
            if found is None:
                problems.append(f"{label}: {part} sai cú pháp")
                continue
            problems += [
                f"{label}: {part} dùng {n} chưa khai báo" for n in sorted(found - set(names))
            ]
        params = CalculateInput(
            expression=case.formula, variables=dict.fromkeys(names, 1.0), passage_id=case.passage_id
        )
        problems += [
            f"{label}: tỷ lệ {format_vn(rate)}% không có trong quote"
            for value, rate in rates_not_in_passage(params, all_quotes)
            if not (value != rate and any(abs(value - n) < 1e-9 for n in quote_numbers))
        ]
        problems += [
            f"{label}: điều kiện dùng số {format_vn(v)} không có trong quote"
            for v in dict.fromkeys(v for v, _ in expression_literals(case.when))
            if v not in (0, 1) and not any(abs(v - n) < 1e-9 for n in quote_numbers)
        ]
    return problems


def _values(quote: str) -> list[float]:
    from lawrag.agent.calc_table import _numeric_values

    return _numeric_values(quote)


def _text_of(passage_id: str, texts: dict[str, str]) -> str | None:
    if passage_id in texts:
        return texts[passage_id]
    children = [t for pid, t in texts.items() if pid.startswith(passage_id + ":")]
    return "\n".join(children) if children else None


def chunk_texts(chunks_path: Path) -> dict[str, str]:
    """`chunk_id` → chữ của mọi chunk trong `chunks.jsonl` (passage_id của tool chính là chunk_id)."""
    texts: dict[str, str] = {}
    with chunks_path.open(encoding="utf-8") as fh:
        for line in fh:
            chunk = json.loads(line)
            texts[chunk["chunk_id"]] = chunk["text"]
    return texts


def main(argv: list[str] | None = None) -> int:
    from lawrag.config import get_settings

    settings = get_settings()
    parser = argparse.ArgumentParser(description="Kiểm thẻ công thức với kho đã xử lý")
    parser.add_argument("command", choices=["check", "list"])
    parser.add_argument("--dir", default=settings.formula_cards_dir)
    parser.add_argument("--chunks", default=str(settings.data_dir / "processed" / "chunks.jsonl"))
    args = parser.parse_args(argv)
    cards = load_cards_from(Path(args.dir).glob("*.yaml"))
    if args.command == "list":
        for card in cards:
            reviewed = ", ".join(card.reviewed_by) or "chưa duyệt"
            print(f"{card.id}\t{card.doc_num} Điều {card.article}\t{card.title}\t{reviewed}")
        print(f"{len(cards)} thẻ, {len({c.doc_num for c in cards})} văn bản")
        return 0
    texts = chunk_texts(Path(args.chunks))
    failed = 0
    for card in cards:
        problems = validate_card(card, texts)
        if problems:
            failed += 1
            print("\n".join(f"LỖI {p}" for p in problems))
    print(f"{len(cards) - failed}/{len(cards)} thẻ đạt")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
