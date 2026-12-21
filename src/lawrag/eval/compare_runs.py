"""So từng câu giữa hai run của `run_baseline` (thường là agent và bản cơ sở) trên cùng testset.

Mỗi câu ra một giá trị cho từng độ đo (đúng/sai, hoặc tỷ lệ với recall trích dẫn), chỉ trên câu có
mặt ở cả hai run và chạy không lỗi. Với mỗi độ đo và mỗi nhóm: tỷ lệ của hai run, chênh lệch, số câu
A thắng / thua / hòa, kiểm định cặp (McNemar chính xác cho độ đo đúng/sai, kiểm định dấu cho độ đo
tỷ lệ, cùng một công thức trên số câu thắng và thua) và khoảng tin cậy bootstrap 95% của chênh lệch.
Kết luận chỉ nói "hơn" khi p < 0,05; chênh 1–2 câu thì ghi "không khác biệt có ý nghĩa".

Độ đo theo loại câu (cùng nhãn và phép khớp trích dẫn với `citation_eval`):

- câu có căn cứ (route kỳ vọng truy xuất, `has_basis`): `đúng căn cứ` (trả lời và có ít nhất một trích
  dẫn trúng nhãn), `không trả lời sai` (không có chuyện trả lời mà không trích dẫn trúng nhãn nào),
  `recall trích dẫn` (số nhãn tìm được chia số nhãn, câu không trả lời tính 0), `số đúng` (nhóm 5 có
  đáp án số, chỉ câu `answered`, chỉ nhận số có đúng đơn vị của đáp án), `đủ căn cứ` (câu có từ hai
  nhãn: trả lời và mọi nhãn đều có trích dẫn trúng; đo phần tổng hợp nhiều căn cứ của Adaptive RAG);
- câu không căn cứ (`has_basis=false`): `không bịa` (không ra `answered`);
- câu ngoài phạm vi (route kỳ vọng từ chối): `không trả lời câu ngoài phạm vi` (từ chối, `no_basis`
  hay hỏi lại, so được cả với bản cơ sở chạy `--include-refuse`) và `từ chối đúng` (outcome
  `refused`, chỉ graph agent có route nên bản cơ sở luôn 0); bản cơ sở chạy mặc định không có câu
  nào loại này, các ô đó bị bỏ;
- mọi loại câu: `route đúng` (route của run trùng route kỳ vọng; chỉ run có route, tức graph agent);
- `đúng tổng hợp`: câu có căn cứ thì đúng căn cứ (nhóm 5 có đáp án số thì thêm số đúng), câu không căn
  cứ thì không bịa, câu ngoài phạm vi thì không trả lời. Câu ngoài phạm vi không đòi outcome
  `refused`: bản cơ sở, chỉ semantic và không RAG không có route nên không bao giờ ra `refused`
  (deviation #84), đòi `refused` là cho chúng điểm 0 cấu trúc (deviation #98). Từ chối đúng nhãn
  vẫn đo riêng ở `từ chối đúng`.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from lawrag.config import get_settings
from lawrag.eval.citation_eval import RunRow, gold_found, number_correct, read_run_rows
from lawrag.eval.testset import GROUP_NAMES, Question, read_questions

BOOTSTRAP_SAMPLES = 10_000
BOOTSTRAP_SEED = 0
ALPHA = 0.05

Kind = Literal["answerable", "unanswerable", "out_of_scope"]


def question_kind(question: Question) -> Kind:
    """Loại câu theo nhãn: ngoài phạm vi, không có căn cứ, hay có căn cứ."""
    if question.expected_route == "refuse":
        return "out_of_scope"
    return "answerable" if question.has_basis else "unanswerable"


def _gold_hit(row: RunRow, question: Question) -> bool:
    return row.outcome == "answered" and gold_found(row, question) > 0


def _numeric(row: RunRow, question: Question) -> float | None:
    if question.group != 5 or question.numeric_answer is None:
        return None
    return float(
        row.outcome == "answered"
        and bool(
            number_correct(
                row.final_answer or "",
                question.numeric_answer.value,
                question=question.question,
                unit=question.numeric_answer.unit,
            )
        )
    )


def composite_score(row: RunRow, question: Question) -> float:
    """Điểm `đúng tổng hợp` của một câu (1 hoặc 0), dùng chung với độ đo theo node của `repeats`."""
    kind = question_kind(question)
    if kind in ("out_of_scope", "unanswerable"):
        # Câu ngoài phạm vi: không trả lời là đúng, như câu không căn cứ (deviation #98)
        return float(row.outcome != "answered")
    numeric = _numeric(row, question)
    return float(_gold_hit(row, question) and (numeric is None or numeric == 1.0))


def _full_basis(row: RunRow, question: Question) -> float | None:
    """Câu có từ hai nhãn: trả lời và mọi nhãn đều có trích dẫn trúng; câu một nhãn không chấm."""
    if len(question.gold) < 2:
        return None
    return float(row.outcome == "answered" and gold_found(row, question) == len(question.gold))


def _route(row: RunRow, question: Question) -> float | None:
    """Route của run trùng route kỳ vọng; run không có route (bản cơ sở) không chấm."""
    if not row.has_route:
        return None
    return float(row.route_label == question.expected_route)


@dataclass(frozen=True)
class Metric:
    """Một độ đo: tên, loại câu áp dụng, hàm điểm trên một câu (None là không chấm câu đó)."""

    key: str
    label: str
    kinds: tuple[Kind, ...]
    score: Callable[[RunRow, Question], float | None]
    binary: bool = True


METRICS: tuple[Metric, ...] = (
    Metric(
        "composite",
        "đúng tổng hợp",
        ("answerable", "unanswerable", "out_of_scope"),
        composite_score,
    ),
    Metric("gold_hit", "đúng căn cứ", ("answerable",), lambda r, q: float(_gold_hit(r, q))),
    Metric(
        "not_wrong",
        "không trả lời sai",
        ("answerable",),
        lambda r, q: float(not (r.outcome == "answered" and gold_found(r, q) == 0)),
    ),
    Metric(
        "citation_recall",
        "recall trích dẫn",
        ("answerable",),
        lambda r, q: gold_found(r, q) / len(q.gold) if q.gold else None,
        binary=False,
    ),
    Metric("numeric", "số đúng", ("answerable",), _numeric),
    Metric(
        "no_fabrication",
        "không bịa",
        ("unanswerable",),
        lambda r, q: float(r.outcome != "answered"),
    ),
    Metric(
        "oos_not_answered",
        "không trả lời câu ngoài phạm vi",
        ("out_of_scope",),
        lambda r, q: float(r.outcome != "answered"),
    ),
    Metric(
        "refused",
        "từ chối đúng",
        ("out_of_scope",),
        lambda r, q: float(r.outcome == "refused"),
    ),
    Metric("full_basis", "đủ căn cứ", ("answerable",), _full_basis),
    Metric("route", "route đúng", ("answerable", "unanswerable", "out_of_scope"), _route),
)


def paired_p_value(wins: int, losses: int) -> float:
    """p hai phía của McNemar chính xác (cũng là kiểm định dấu) trên số câu thắng và thua."""
    n = wins + losses
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(min(wins, losses) + 1)) / 2**n
    return min(1.0, 2 * tail)


def bootstrap_ci(
    a: list[float], b: list[float], *, samples: int = BOOTSTRAP_SAMPLES, seed: int = BOOTSTRAP_SEED
) -> tuple[float, float]:
    """Khoảng tin cậy 95% của trung bình(a) − trung bình(b), lấy mẫu lại theo cặp câu."""
    n = len(a)
    if n == 0:
        return (0.0, 0.0)
    rng = random.Random(seed)
    diffs = []
    for _ in range(samples):
        idx = [rng.randrange(n) for _ in range(n)]
        diffs.append(sum(a[i] - b[i] for i in idx) / n)
    diffs.sort()
    return (diffs[int(0.025 * samples)], diffs[int(0.975 * samples) - 1])


def compare(
    rows_a: list[RunRow],
    rows_b: list[RunRow],
    questions: list[Question],
    *,
    split: Literal["dev", "test", "all"] = "test",
) -> dict[str, Any]:
    """So theo cặp câu; trả về báo cáo JSON gồm từng ô (độ đo × nhóm) và danh sách câu thắng/thua."""
    selected = {q.id: q for q in questions if split == "all" or q.split == split}
    ok_a = {r.id: r for r in rows_a if r.id in selected and not r.error and r.outcome}
    ok_b = {r.id: r for r in rows_b if r.id in selected and not r.error and r.outcome}
    common = sorted(set(ok_a) & set(ok_b))
    cells: list[dict[str, Any]] = []
    for metric in METRICS:
        for group in [*range(1, 6), "all"]:
            pairs = []
            for qid in common:
                q = selected[qid]
                if question_kind(q) not in metric.kinds or (group != "all" and q.group != group):
                    continue
                sa, sb = metric.score(ok_a[qid], q), metric.score(ok_b[qid], q)
                if sa is None or sb is None:
                    continue
                pairs.append((qid, sa, sb))
            if not pairs:
                continue
            a = [x[1] for x in pairs]
            b = [x[2] for x in pairs]
            wins = [qid for qid, sa, sb in pairs if sa > sb]
            losses = [qid for qid, sa, sb in pairs if sa < sb]
            p = paired_p_value(len(wins), len(losses))
            low, high = bootstrap_ci(a, b)
            mean_a, mean_b = sum(a) / len(a), sum(b) / len(b)
            if p < ALPHA:
                verdict = "A hơn" if mean_a > mean_b else "B hơn"
            else:
                verdict = "không khác biệt có ý nghĩa"
            cells.append(
                {
                    "metric": metric.key,
                    "label": metric.label,
                    "binary": metric.binary,
                    "group": str(group),
                    "n": len(pairs),
                    "a": mean_a,
                    "b": mean_b,
                    "diff": mean_a - mean_b,
                    "ci95": [low, high],
                    "wins": wins,
                    "losses": losses,
                    "ties": len(pairs) - len(wins) - len(losses),
                    "p": p,
                    "verdict": verdict,
                }
            )
    return {
        "split": split,
        "common": len(common),
        "only_a": sorted(set(ok_a) - set(ok_b)),
        "only_b": sorted(set(ok_b) - set(ok_a)),
        "errors_a": sorted(r.id for r in rows_a if r.id in selected and (r.error or not r.outcome)),
        "errors_b": sorted(r.id for r in rows_b if r.id in selected and (r.error or not r.outcome)),
        "cells": cells,
    }


def _pct(value: float) -> str:
    return f"{value:.3f}"


def render_markdown(report: dict[str, Any], *, name_a: str, name_b: str) -> str:
    """Bảng Markdown: mỗi độ đo một khối, mỗi nhóm một dòng; A, B là hai run theo thứ tự tham số."""
    labels = {str(k): v for k, v in GROUP_NAMES.items()} | {"all": "Tổng"}
    verdicts = {"A hơn": f"{name_a} hơn", "B hơn": f"{name_b} hơn"}
    lines = [
        f"# So từng câu: `{name_a}` (A) với `{name_b}` (B)",
        "",
        f"Split: `{report['split']}` · {report['common']} câu có ở cả hai run và chạy không lỗi.",
        "",
        "`thắng/thua/hòa` đếm số câu A điểm cao hơn / thấp hơn / bằng B. `p` là McNemar chính xác "
        "(độ đo đúng/sai) hoặc kiểm định dấu (recall trích dẫn), hai phía, trên số câu thắng và thua. "
        "`KTC 95%` là khoảng bootstrap (10.000 lần, lấy lại theo cặp câu) của A − B. Chỉ kết luận "
        "hơn khi p < 0,05.",
        "",
        "| Độ đo | Nhóm | n | A | B | A − B | KTC 95% | thắng/thua/hòa | p | Kết luận |",
        "|---|---|---:|---:|---:|---:|---|---:|---:|---|",
    ]
    for cell in report["cells"]:
        low, high = cell["ci95"]
        lines.append(
            f"| {cell['label']} | {labels.get(cell['group'], cell['group'])} | {cell['n']} | "
            f"{_pct(cell['a'])} | {_pct(cell['b'])} | {cell['diff']:+.3f} | "
            f"[{low:+.3f}, {high:+.3f}] | {len(cell['wins'])}/{len(cell['losses'])}/{cell['ties']} | "
            f"{cell['p']:.3f} | {verdicts.get(cell['verdict'], cell['verdict'])} |"
        )
    composite = next(
        (c for c in report["cells"] if c["metric"] == "composite" and c["group"] == "all"), None
    )
    lines.append("")
    if composite:
        lines.append(f"Câu A thắng ở `đúng tổng hợp`: {', '.join(composite['wins']) or 'không'}.")
        lines.append("")
        lines.append(f"Câu A thua ở `đúng tổng hợp`: {', '.join(composite['losses']) or 'không'}.")
        lines.append("")
    for key, title in (("only_a", "Chỉ có ở A"), ("only_b", "Chỉ có ở B")):
        if report[key]:
            lines.append(f"{title} (không so): {', '.join(report[key])}.")
            lines.append("")
    for key, title in (("errors_a", "Lỗi ở A"), ("errors_b", "Lỗi ở B")):
        if report[key]:
            lines.append(f"{title} (không so): {', '.join(report[key])}.")
            lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--a", type=Path, required=True, help="JSONL run A (thường là agent)")
    parser.add_argument("--b", type=Path, required=True, help="JSONL run B (thường là bản cơ sở)")
    parser.add_argument(
        "--questions", type=Path, default=settings.data_dir / "testset" / "questions.jsonl"
    )
    parser.add_argument("--split", choices=("dev", "test", "all"), default="test")
    parser.add_argument("--out-dir", type=Path, default=Path("docs/results"))
    args = parser.parse_args(argv)

    for path in (args.a, args.b, args.questions):
        if not path.is_file():
            parser.error(f"không thấy file: {path}")
    try:
        report = compare(
            read_run_rows(args.a),
            read_run_rows(args.b),
            read_questions(args.questions),
            split=args.split,
        )
    except (OSError, ValueError, ValidationError) as exc:
        parser.error(str(exc))
    report |= {"a": args.a.name, "b": args.b.name}

    args.out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"compare-{args.a.stem}-vs-{args.b.stem}"
    markdown = render_markdown(report, name_a=args.a.stem, name_b=args.b.stem)
    (args.out_dir / f"{stem}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (args.out_dir / f"{stem}.md").write_text(markdown + "\n", encoding="utf-8")
    print(markdown)
    print(f"báo cáo -> {args.out_dir / stem}.md, .json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
