"""Phạm vi thẻ công thức theo quy tắc: Điều nào trong kho phải có thẻ (deviation #86).

Thẻ công thức không chọn theo bộ câu hỏi (rule sampling bias, Witt và cộng sự 2024) mà theo kho, hai tầng:

- Tầng 1 (phải có thẻ hoặc lý do bỏ): sáu luật chuyên ngành lao động còn hiệu lực (`CORE_LAWS`, đúng các
  lĩnh vực của đề cương) và mọi văn bản còn hiệu lực lấy chúng làm căn cứ ban hành hoặc quy định chi tiết
  chúng (cạnh mã 3 hoặc 9; cạnh mã 9 của nguồn thiếu nhiều, NĐ 145/2020 chỉ có mã 3), trừ văn bản chỉ áp
  dụng cho đối tượng đặc thù (quân đội, quốc phòng, công an, cán bộ, công chức, viên chức, nhà giáo).
- Tầng 2: phần còn lại của kho, đi bảng tự chép (#78), không có thẻ.

Trong tầng 1, Điều có dấu hiệu phép tính (`SIGNAL`) là ứng viên. Người phân loại gán nhãn cho từng ứng
viên trong `data/formula_cards/coverage.csv`: A quy tắc tính cụ thể, tự đủ nghĩa (phải có thẻ); B chỉ là
ngưỡng điều kiện; C tùy nghi hoặc nêu nguyên tắc; D dẫn chiếu, nhắc lại Điều khác; E tỷ lệ không dùng để
tính quyền lợi, nghĩa vụ của người lao động hay người sử dụng lao động (biểu quyết, cơ cấu quỹ, xử phạt).
Chạy lại lệnh giữ nguyên nhãn đã gán. Độ phủ báo cáo = số ứng viên nhãn A có thẻ / số ứng viên nhãn A.

`make formula-scope` ghi file và in độ phủ.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel

from lawrag.agent.formula_cards import FormulaCard, article_key

# Sáu luật chuyên ngành lao động (lĩnh vực của đề cương): lao động, bảo hiểm xã hội, việc làm và bảo
# hiểm thất nghiệp, an toàn vệ sinh lao động, công đoàn, người lao động đi làm việc ở nước ngoài
CORE_LAWS = (
    "45/2019/QH14",
    "41/2024/QH15",
    "74/2025/QH15",
    "84/2015/QH13",
    "50/2024/QH15",
    "69/2020/QH14",
)
# Cạnh nối văn bản về luật: 3 căn cứ ban hành, 9 quy định chi tiết, hướng dẫn thi hành
SCOPE_REFERENCE_TYPES = (3, 9)
LIVE_EFFECTS = ("in_force", "expired_partial")
SIGNAL = re.compile(
    r"\d+(,\d+)?\s*%|phần trăm|tháng tiền lương|tháng lương|nhân với|mức hưởng|được tính bằng"
    r"|bằng tổng|cứ mỗi|cứ đủ|tính theo công thức",
    re.IGNORECASE,
)
SPECIAL_SUBJECT = re.compile(
    r"quân đội|quân nhân|quốc phòng|công an|cơ yếu|cán bộ|công chức|viên chức|nhà giáo"
    r"|lực lượng vũ trang|sĩ quan",
    re.IGNORECASE,
)
LABELS = ("A", "B", "C", "D", "E")
FIELDS = (
    "tier",
    "doc_id",
    "doc_num",
    "article",
    "signals",
    "card_ids",
    "label",
    "reason",
    "doc_title",
)


class ScopeRow(BaseModel):
    """Một Điều ứng viên: văn bản, Điều, dấu hiệu tìm thấy, thẻ đang có, nhãn và lý do do người gán."""

    tier: int
    doc_id: str
    doc_num: str
    article: str
    signals: str
    card_ids: str = ""
    label: str = ""
    reason: str = ""
    doc_title: str = ""


def _live(meta: dict) -> bool:
    return (
        meta.get("eff_effect") in LIVE_EFFECTS
        and not meta.get("superseded_by_doc_id")
        and not meta.get("repealed_by_doc_id")
        and meta.get("article_eff_effect") != "expired_total"
    )


def tier1_docs(metas: dict[str, dict], relations: Iterable[dict]) -> set[str]:
    """doc_id tầng 1: luật trong `CORE_LAWS` còn hiệu lực và văn bản còn hiệu lực nối về chúng bằng cạnh
    mã 3/9 (chiều văn bản → luật), trừ văn bản cho đối tượng đặc thù (theo tên văn bản)."""
    by_num = {m["doc_num"]: d for d, m in metas.items()}
    core = {by_num[n] for n in CORE_LAWS if n in by_num and _live(metas[by_num[n]])}
    linked = {
        r["source_doc_id"]
        for r in relations
        if r["reference_type"] in SCOPE_REFERENCE_TYPES
        and r["target_doc_id"] in core
        and r["source_doc_id"] in metas
        and _live(metas[r["source_doc_id"]])
    }
    general = {d for d in linked if not SPECIAL_SUBJECT.search(metas[d].get("doc_title") or "")}
    return core | general


def scan(
    chunks: Iterable[dict], relations: Iterable[dict], carded: dict[tuple[str, str], list[str]]
) -> list[ScopeRow]:
    """Ứng viên của tầng 1: mỗi (văn bản, Điều) còn hiệu lực có chữ khớp `SIGNAL`, kèm thẻ đang có.
    `carded` là (doc_id, Điều) → id thẻ. Thứ tự: luật lõi trước, rồi theo số hiệu và số Điều."""
    metas: dict[str, dict] = {}
    signals: dict[tuple[str, str], set[str]] = defaultdict(set)
    for chunk in chunks:
        meta = chunk["metadata"]
        metas.setdefault(meta["doc_id"], meta)
        if not _live(meta):
            continue
        found = {m.group(0).lower() for m in SIGNAL.finditer(chunk["text"])}
        if found:
            signals[(meta["doc_id"], str(meta.get("article_number")))] |= found
    scope = tier1_docs(metas, relations)
    rows = []
    for (doc_id, article), found in signals.items():
        if doc_id not in scope:
            continue
        meta = metas[doc_id]
        rows.append(
            ScopeRow(
                tier=1,
                doc_id=doc_id,
                doc_num=meta["doc_num"],
                article=article,
                signals="; ".join(sorted(found)),
                card_ids=" ".join(carded.get((doc_id, article), [])),
                doc_title=meta.get("doc_title") or "",
            )
        )
    core = set(CORE_LAWS)
    rows.sort(key=lambda r: (r.doc_num not in core, r.doc_num, _article_order(r.article)))
    return rows


def _article_order(article: str) -> tuple[int, str]:
    digits = re.match(r"\d+", article)
    return (int(digits.group(0)) if digits else 10**6, article)


def carded_articles(cards: Iterable[FormulaCard]) -> dict[tuple[str, str], list[str]]:
    """(doc_id, Điều) → id thẻ, lấy theo passage_id của từng trường hợp (thẻ NĐ có thể trỏ Điều của luật)."""
    carded: dict[tuple[str, str], list[str]] = defaultdict(list)
    for card in cards:
        for case in card.cases:
            doc_id, article = article_key(case.passage_id).split(":")
            if card.id not in carded[(doc_id, article)]:
                carded[(doc_id, article)].append(card.id)
    return dict(carded)


def merge_labels(rows: list[ScopeRow], previous: Iterable[dict]) -> list[ScopeRow]:
    """Giữ nhãn và lý do đã gán ở file cũ cho cùng (doc_id, Điều); dòng mới để trống."""
    old = {(p["doc_id"], p["article"]): p for p in previous}
    out = []
    for row in rows:
        p = old.get((row.doc_id, row.article))
        out.append(
            row.model_copy(update={"label": p["label"], "reason": p["reason"]}) if p else row
        )
    return out


def coverage(rows: list[ScopeRow]) -> dict[str, int]:
    """Số ứng viên, số đã gán nhãn, số theo nhãn, số nhãn A có thẻ."""
    stats = {"candidates": len(rows), "labelled": sum(1 for r in rows if r.label)}
    for label in LABELS:
        stats[label] = sum(1 for r in rows if r.label == label)
    stats["A_with_card"] = sum(1 for r in rows if r.label == "A" and r.card_ids)
    stats["with_card"] = sum(1 for r in rows if r.card_ids)
    return stats


def main(argv: list[str] | None = None) -> int:
    from lawrag.agent.formula_cards import load_cards_from
    from lawrag.config import get_settings

    settings = get_settings()
    processed = settings.data_dir / "processed"
    parser = argparse.ArgumentParser(description="Phạm vi thẻ công thức (tầng 1) và độ phủ")
    parser.add_argument("--chunks", default=str(processed / "chunks.jsonl"))
    parser.add_argument("--relations", default=str(processed / "relations.jsonl"))
    parser.add_argument("--cards", default=settings.formula_cards_dir)
    parser.add_argument("--out", default=str(Path(settings.formula_cards_dir) / "coverage.csv"))
    args = parser.parse_args(argv)

    carded = carded_articles(load_cards_from(Path(args.cards).glob("*.yaml")))
    with open(args.chunks, encoding="utf-8") as fh:
        chunks = [json.loads(line) for line in fh]
    with open(args.relations, encoding="utf-8") as fh:
        relations = [json.loads(line) for line in fh]
    rows = scan(chunks, relations, carded)
    out = Path(args.out)
    if out.exists():
        with out.open(encoding="utf-8") as fh:
            previous = list(csv.DictReader(fh))
        bad = [p for p in previous if p["label"] and p["label"] not in LABELS]
        if bad:
            print(f"nhãn lạ ở {len(bad)} dòng, chỉ dùng {', '.join(LABELS)}", file=sys.stderr)
            return 1
        rows = merge_labels(rows, previous)
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(FIELDS))
        writer.writeheader()
        writer.writerows(r.model_dump(include=set(FIELDS)) for r in rows)
    s = coverage(rows)
    docs = len({r.doc_id for r in rows})
    print(f"tầng 1: {s['candidates']} Điều ứng viên trong {docs} văn bản -> {out}")
    print(
        f"đã gán nhãn {s['labelled']}/{s['candidates']}: "
        + ", ".join(f"{k} {s[k]}" for k in LABELS)
    )
    print(f"ứng viên có thẻ: {s['with_card']}; độ phủ nhãn A: {s['A_with_card']}/{s['A']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
