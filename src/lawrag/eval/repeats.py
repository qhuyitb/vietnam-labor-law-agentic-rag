"""Đo lặp trên tập câu cân bằng: trung bình ± độ lệch chuẩn giữa các lượt chạy (deviation #96).

Tập câu lấy từ `data/testset/balanced_split.json` (mỗi nhóm bằng nhau, chọn ngẫu nhiên một lần bằng
seed cố định, không dựa vào kết quả chấm). Mỗi `--run NHÃN=file1.jsonl[,file2.jsonl]` là một lượt; lặp
lại cùng nhãn là các lượt của cùng cấu hình, xếp theo cùng thứ tự seed. Nhãn đầu tiên là mốc so sánh:
lượt thứ i của cấu hình khác so theo cặp câu với lượt thứ i của mốc (McNemar chính xác).

Độ lệch chuẩn giữa các lượt (mẫu, ddof=1) đo nhiễu của mô hình. Khoảng tin cậy bootstrap lấy lại mẫu
theo câu, trên điểm trung bình của từng câu qua các lượt, đo độ bất định do chọn câu hỏi. Câu thiếu
hoặc lỗi trong một lượt là lỗi dừng, không bỏ qua: các lượt phải cùng một tập câu mới so được. Cấu hình
chỉ chạy nhóm 5 thì được chấm và so trên nhóm 5.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

from lawrag.eval.citation_eval import RunRow, read_run_rows
from lawrag.eval.compare_runs import METRICS, Metric, paired_p_value, question_kind
from lawrag.eval.cv import GROUPS, bootstrap_mean_ci, default_questions
from lawrag.eval.testset import GROUP_NAMES, Question, read_questions

DEFAULT_SPLIT = "data/testset/balanced_split.json"
COMPOSITE = next(m for m in METRICS if m.key == "composite")

Scores = dict[str, float]


def run_scores(rows: list[RunRow], questions: dict[str, Question], metric: Metric) -> Scores:
    """id câu -> điểm của một lượt; lượt phải phủ đủ tập câu, hoặc đủ riêng nhóm 5."""
    ok = {r.id: r for r in rows if r.id in questions and not r.error and r.outcome}
    if set(ok) not in (set(questions), {i for i, q in questions.items() if q.group == 5}):
        missing = sorted(set(questions) - set(ok))
        raise ValueError(f"lượt chạy thiếu {len(missing)} câu: {', '.join(missing[:5])}")
    out: Scores = {}
    for qid, row in ok.items():
        if question_kind(questions[qid]) in metric.kinds:
            score = metric.score(row, questions[qid])
            if score is not None:
                out[qid] = score
    return out


def _cell(runs: list[Scores], ids: list[str]) -> str:
    """Ô của một cấu hình trên tập `ids`: một lượt thì chỉ tỷ lệ, nhiều lượt thì kèm ± std."""
    if not ids or any(i not in runs[0] for i in ids):
        return "–"
    means = [100 * statistics.fmean(run[i] for i in ids) for run in runs]
    text = f"{statistics.fmean(means):.1f}"
    return text if len(means) == 1 else f"{text} ± {statistics.stdev(means):.1f}"


def render(runs: dict[str, list[list[RunRow]]], questions: dict[str, Question]) -> str:
    """Báo cáo Markdown: đúng tổng hợp theo nhóm, các độ đo khác, từng lượt, so cặp với mốc."""
    scores = {
        m.key: {label: [run_scores(r, questions, m) for r in rs] for label, rs in runs.items()}
        for m in METRICS
    }
    composite = scores[COMPOSITE.key]
    by_group = {
        g: [i for i, q in questions.items() if g == "all" or str(q.group) == g] for g in GROUPS
    }
    heads = [
        f"{'Tất cả' if g == 'all' else f'{g}. {GROUP_NAMES[int(g)]}'} ({len(ids)})"
        for g, ids in by_group.items()
    ]
    lines = [
        "## Đúng tổng hợp (%)",
        "",
        "Trung bình ± độ lệch chuẩn giữa các lượt; cấu hình chạy một lượt thì chỉ có tỷ lệ. KTC 95% là "
        "bootstrap theo câu (10.000 lần) trên điểm trung bình của từng câu qua các lượt.",
        "",
        f"| Cấu hình | Số lượt | {' | '.join(heads)} | KTC 95% |",
        "|---|---:|" + "---:|" * (len(heads) + 1),
    ]
    for label, rs in composite.items():
        low, high = bootstrap_mean_ci([statistics.fmean(r[i] for r in rs) for i in rs[0]])
        cells = " | ".join(_cell(rs, ids) for ids in by_group.values())
        lines.append(f"| {label} | {len(rs)} | {cells} | {100 * low:.1f}–{100 * high:.1f} |")
    others = [m for m in METRICS if m is not COMPOSITE]
    lines += [
        "",
        "## Độ đo khác (%)",
        "",
        f"| Cấu hình | {' | '.join(m.label for m in others)} |",
        "|---|" + "---:|" * len(others),
    ]
    reference, ref_runs = next(iter(composite.items()))
    for label in runs:
        cells = [_cell(scores[m.key][label], list(scores[m.key][reference][0])) for m in others]
        lines.append(f"| {label} | {' | '.join(cells)} |")
    lines += [
        "",
        "## Từng lượt (đúng tổng hợp, số câu đúng)",
        "",
        "| Cấu hình | Các lượt |",
        "|---|---|",
    ]
    for label, rs in composite.items():
        counts = ", ".join(f"{sum(r.values()):.0f}/{len(r)}" for r in rs)
        lines.append(f"| {label} | {counts} |")
    lines += [
        "",
        f"## So theo cặp câu với {reference}",
        "",
        f"Lượt thứ i so với lượt thứ i của {reference}, trên các câu cả hai cùng chạy. Thắng là câu "
        f"{reference} đúng mà cấu hình kia sai. p là McNemar chính xác hai phía, chưa hiệu chỉnh cho "
        "nhiều phép so.",
        "",
        f"| Cấu hình | Lượt | {reference} thắng / thua / hòa | p |",
        "|---|---:|---:|---:|",
    ]
    for label, rs in list(composite.items())[1:]:
        for n, (a, b) in enumerate(zip(ref_runs, rs, strict=False), 1):
            wins = sum(a[i] > b[i] for i in b)
            losses = sum(a[i] < b[i] for i in b)
            p = paired_p_value(wins, losses)
            shown = "< 0,001" if p < 0.001 else f"{p:.3f}"
            lines.append(
                f"| {label} | {n} | {wins} / {losses} / {len(b) - wins - losses} | {shown} |"
            )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """CLI: `make eval-repeats ARGS="--run agent=... --run agent=... --run cs=..."`."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--questions", nargs="*", default=None, help="mặc định như eval-cv")
    parser.add_argument("--split-file", type=Path, default=Path(DEFAULT_SPLIT))
    parser.add_argument("--set", choices=["dev", "test", "all"], default="test", dest="subset")
    parser.add_argument("--run", action="append", required=True, help="NHÃN=file1.jsonl[,file2]")
    parser.add_argument("--out", type=Path, help="file Markdown; trống thì in ra màn hình")
    args = parser.parse_args(argv)

    questions = {
        q.id: q
        for path in args.questions or default_questions()
        for q in read_questions(Path(path))
    }
    if args.subset != "all":
        ids = json.loads(args.split_file.read_text(encoding="utf-8"))[args.subset]
        questions = {i: questions[i] for i in ids}
    runs: dict[str, list[list[RunRow]]] = {}
    for spec in args.run:
        label, _, files = spec.partition("=")
        rows = [r for f in files.split(",") for r in read_run_rows(Path(f))]
        runs.setdefault(label, []).append(rows)
    try:
        report = render(runs, questions)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    if args.out:
        args.out.write_text(report, encoding="utf-8")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
