"""Kiểm tra chéo 5-fold trên kết quả của `run_baseline` (deviation #87).

Chia toàn bộ câu (mặc định `questions.jsonl` + `questions_batch3.jsonl`, bỏ biến thể viết tắt) thành
5 fold phân tầng theo (nhóm, loại câu: có căn cứ / không căn cứ / ngoài phạm vi), seed cố định, ghi
`data/testset/cv_folds.json` (có commit) để mọi lượt đo dùng đúng một cách chia. Với mỗi run và mỗi độ
đo của `compare_runs` (đúng tổng hợp, đúng căn cứ, số đúng, không bịa, từ chối đúng...), tính tỷ lệ trên
từng fold rồi báo trung bình ± độ lệch chuẩn (mẫu, ddof=1) của 5 fold, kèm tỷ lệ gộp và khoảng tin cậy
bootstrap 95% trên toàn bộ câu. Giữa run đầu và mỗi run sau: McNemar chính xác theo cặp câu.

Hệ thống không học tham số nào theo câu hỏi, nên mỗi fold là một tập held-out: con số 5-fold ở đây đo
độ ổn định của kết quả trên các tập câu khác nhau, không phải chọn mô hình. Câu chạy lỗi hay thiếu trong
run không được chấm (ghi số câu thiếu trong báo cáo).
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from lawrag.eval.citation_eval import RunRow, read_run_rows
from lawrag.eval.compare_runs import (
    ALPHA,
    BOOTSTRAP_SAMPLES,
    BOOTSTRAP_SEED,
    METRICS,
    Metric,
    paired_p_value,
    question_kind,
)
from lawrag.eval.testset import GROUP_NAMES, Question, read_questions

K = 5
SEED = 42
DEFAULT_QUESTIONS = ("data/testset/questions.jsonl", "data/testset/questions_batch3.jsonl")
# Batch 4 (#166, 47 câu cho đủ 75 câu mỗi nhóm) gộp vào mặc định khi đã sinh file
OPTIONAL_QUESTIONS = ("data/testset/questions_batch4.jsonl",)
DEFAULT_FOLDS = "data/testset/cv_folds.json"
GROUPS: tuple[str, ...] = ("all", "1", "2", "3", "4", "5")


def make_folds(questions: list[Question], *, k: int = K, seed: int = SEED) -> dict[str, int]:
    """id câu -> số fold (0..k-1), phân tầng theo (nhóm, loại câu).

    Trong mỗi tầng: xếp id, xáo bằng seed, chia vòng tròn; bộ đếm chạy tiếp qua các tầng để các fold
    lệch nhau tối đa một câu.
    """
    strata: dict[tuple[int, str], list[str]] = defaultdict(list)
    for q in questions:
        strata[(q.group, question_kind(q))].append(q.id)
    rng = random.Random(seed)
    folds: dict[str, int] = {}
    counter = 0
    for key in sorted(strata):
        ids = sorted(strata[key])
        rng.shuffle(ids)
        for qid in ids:
            folds[qid] = counter % k
            counter += 1
    return folds


def default_questions(optional: tuple[str, ...] = OPTIONAL_QUESTIONS) -> list[str]:
    """File câu hỏi mặc định: hai file chính và các file tùy chọn đã có trên đĩa."""
    return [*DEFAULT_QUESTIONS, *(p for p in optional if Path(p).exists())]


def load_or_make_folds(path: Path, questions: list[Question]) -> dict[str, int]:
    """Đọc file fold nếu có (phải phủ đúng tập câu), không thì tạo và ghi."""
    ids = {q.id for q in questions}
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        folds = {qid: int(f) for qid, f in data["folds"].items()}
        if set(folds) != ids:
            missing, extra = sorted(ids - set(folds)), sorted(set(folds) - ids)
            raise ValueError(
                f"{path} không khớp tập câu (thiếu {missing[:5]}, thừa {extra[:5]}); "
                "xóa file để chia lại"
            )
        return folds
    folds = make_folds(questions)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "k": K,
        "seed": SEED,
        "stratify": ["group", "kind"],
        "folds": dict(sorted(folds.items())),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return folds


def bootstrap_mean_ci(
    values: list[float], *, samples: int = BOOTSTRAP_SAMPLES, seed: int = BOOTSTRAP_SEED
) -> tuple[float, float]:
    """Khoảng tin cậy 95% (phân vị) của trung bình, lấy mẫu lại theo câu."""
    n = len(values)
    if n == 0:
        return (0.0, 0.0)
    rng = random.Random(seed)
    means = sorted(sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(samples))
    return (means[int(0.025 * samples)], means[int(0.975 * samples) - 1])


def _scores(
    rows: dict[str, RunRow], questions: dict[str, Question], metric: Metric, group: str
) -> dict[str, float]:
    """id câu -> điểm của độ đo trên các câu chạy được thuộc nhóm `group`."""
    out: dict[str, float] = {}
    for qid, q in questions.items():
        if question_kind(q) not in metric.kinds or (group != "all" and str(q.group) != group):
            continue
        row = rows.get(qid)
        if row is None:
            continue
        score = metric.score(row, q)
        if score is not None:
            out[qid] = score
    return out


def _ok_rows(rows: list[RunRow], questions: dict[str, Question]) -> dict[str, RunRow]:
    return {r.id: r for r in rows if r.id in questions and not r.error and r.outcome}


def summarize(
    runs: dict[str, list[RunRow]], questions: list[Question], folds: dict[str, int]
) -> dict[str, Any]:
    """Báo cáo JSON: mỗi run × độ đo × nhóm có tỷ lệ từng fold, trung bình ± std, tỷ lệ gộp, CI 95%;
    và McNemar giữa run đầu với từng run sau."""
    by_id = {q.id: q for q in questions}
    ok = {label: _ok_rows(rows, by_id) for label, rows in runs.items()}
    cells: list[dict[str, Any]] = []
    for label, rows in ok.items():
        for metric in METRICS:
            for group in GROUPS:
                scores = _scores(rows, by_id, metric, group)
                if not scores:
                    continue
                per_fold: list[float | None] = []
                for f in range(K):
                    vals = [s for qid, s in scores.items() if folds[qid] == f]
                    per_fold.append(sum(vals) / len(vals) if vals else None)
                present = [v for v in per_fold if v is not None]
                values = list(scores.values())
                low, high = bootstrap_mean_ci(values)
                cells.append(
                    {
                        "run": label,
                        "metric": metric.key,
                        "label": metric.label,
                        "group": group,
                        "n": len(values),
                        "folds": per_fold,
                        "mean": statistics.fmean(present),
                        "std": statistics.stdev(present) if len(present) > 1 else 0.0,
                        "pooled": sum(values) / len(values),
                        "ci95": [low, high],
                    }
                )
    labels = list(runs)
    pairs: list[dict[str, Any]] = []
    for other in labels[1:]:
        a, b = ok[labels[0]], ok[other]
        for metric in METRICS:
            if not metric.binary:
                continue
            for group in GROUPS:
                sa, sb = _scores(a, by_id, metric, group), _scores(b, by_id, metric, group)
                common = sorted(set(sa) & set(sb))
                if not common:
                    continue
                wins = [q for q in common if sa[q] > sb[q]]
                losses = [q for q in common if sa[q] < sb[q]]
                p = paired_p_value(len(wins), len(losses))
                pairs.append(
                    {
                        "a": labels[0],
                        "b": other,
                        "metric": metric.key,
                        "label": metric.label,
                        "group": group,
                        "n": len(common),
                        "a_rate": sum(sa[q] for q in common) / len(common),
                        "b_rate": sum(sb[q] for q in common) / len(common),
                        "wins": len(wins),
                        "losses": len(losses),
                        "p": p,
                        "significant": p < ALPHA,
                    }
                )
    fold_sizes = [sum(1 for f in folds.values() if f == i) for i in range(K)]
    return {
        "k": K,
        "questions": len(questions),
        "fold_sizes": fold_sizes,
        "missing": {label: sorted(set(by_id) - set(rows)) for label, rows in ok.items()},
        "cells": cells,
        "pairs": pairs,
    }


def _pct(v: float) -> str:
    return f"{100 * v:.1f}"


def render_markdown(report: dict[str, Any]) -> str:
    """Bảng Markdown: độ đo chính theo nhóm (mean ± std của 5 fold, CI 95% gộp), rồi McNemar."""
    lines = [
        f"# Kiểm tra chéo {report['k']}-fold ({report['questions']} câu)",
        "",
        f"Cỡ fold: {', '.join(map(str, report['fold_sizes']))}. Phân tầng theo (nhóm, loại câu), "
        f"seed {SEED}. Ô ghi `trung bình ± độ lệch chuẩn của {report['k']} fold (%)`, rồi tỷ lệ gộp "
        "và khoảng tin cậy bootstrap 95% trên toàn bộ câu. Câu thiếu hoặc lỗi không chấm.",
        "",
    ]
    for label, missing in report["missing"].items():
        if missing:
            shown = ", ".join(missing[:10]) + (" …" if len(missing) > 10 else "")
            lines.append(f"- `{label}` thiếu {len(missing)} câu: {shown}")
    lines.append("")
    group_label = {"all": "tất cả", **{str(g): f"{g}. {n}" for g, n in GROUP_NAMES.items()}}
    for metric in METRICS:
        rows = [c for c in report["cells"] if c["metric"] == metric.key]
        if not rows:
            continue
        lines += [
            f"## {metric.label}",
            "",
            "| Run | Nhóm | n | 5-fold | Gộp [CI 95%] |",
            "|---|---|---|---|---|",
        ]
        for c in rows:
            lo, hi = c["ci95"]
            lines.append(
                f"| {c['run']} | {group_label[c['group']]} | {c['n']} | "
                f"{_pct(c['mean'])} ± {_pct(c['std'])} | {_pct(c['pooled'])} [{_pct(lo)}–{_pct(hi)}] |"
            )
        lines.append("")
    if report["pairs"]:
        lines += [
            "## McNemar theo cặp câu",
            "",
            "| A | B | Độ đo | Nhóm | n | A % | B % | A thắng | A thua | p | Kết luận |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for p in report["pairs"]:
            verdict = (
                ("A hơn" if p["a_rate"] > p["b_rate"] else "B hơn")
                if p["significant"]
                else "không khác biệt có ý nghĩa"
            )
            lines.append(
                f"| {p['a']} | {p['b']} | {p['label']} | {group_label[p['group']]} | {p['n']} | "
                f"{_pct(p['a_rate'])} | {_pct(p['b_rate'])} | {p['wins']} | {p['losses']} | "
                f"{p['p']:.3f} | {verdict} |"
            )
        lines.append("")
    return "\n".join(lines)


def _parse_run(spec: str) -> tuple[str, list[Path]]:
    label, sep, files = spec.partition("=")
    if not sep or not label or not files:
        raise argparse.ArgumentTypeError(f"--run cần dạng NHÃN=file1.jsonl[,file2.jsonl]: {spec!r}")
    return label, [Path(f) for f in files.split(",")]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Kiểm tra chéo 5-fold phân tầng trên các file kết quả của run_baseline"
    )
    parser.add_argument(
        "--questions",
        nargs="+",
        default=default_questions(),
        help="các file câu hỏi gộp làm một tập (mặc định questions.jsonl + questions_batch3.jsonl, "
        "thêm questions_batch4.jsonl nếu có)",
    )
    parser.add_argument("--folds", default=DEFAULT_FOLDS, help="file chia fold, tạo nếu chưa có")
    parser.add_argument(
        "--run",
        action="append",
        type=_parse_run,
        default=[],
        help="NHÃN=file1.jsonl[,file2.jsonl] (lặp lại được; run đầu là A của McNemar)",
    )
    parser.add_argument("--out", help="file Markdown báo cáo (thêm file .json cùng tên)")
    args = parser.parse_args(argv)

    questions = [q for path in args.questions for q in read_questions(Path(path))]
    if len({q.id for q in questions}) != len(questions):
        print("các file câu hỏi có id trùng nhau", file=sys.stderr)
        return 2
    folds = load_or_make_folds(Path(args.folds), questions)
    if not args.run:
        sizes = [sum(1 for f in folds.values() if f == i) for i in range(K)]
        print(f"{len(questions)} câu, cỡ fold {sizes} -> {args.folds}")
        return 0
    runs: dict[str, list[RunRow]] = {}
    for label, paths in args.run:
        runs[label] = [row for path in paths for row in read_run_rows(path)]
    report = summarize(runs, questions, folds)
    markdown = render_markdown(report)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(markdown, encoding="utf-8")
        out.with_suffix(".json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
        print(f"-> {out}")
    else:
        print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
