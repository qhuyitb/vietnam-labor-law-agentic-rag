"""Đo lặp trên tập câu cân bằng: trung bình ± độ lệch chuẩn giữa các lượt chạy (deviation #97).

Tập câu lấy từ `data/testset/balanced_split.json` (mỗi nhóm bằng nhau, chọn ngẫu nhiên một lần bằng
seed cố định, không dựa vào kết quả chấm). Mỗi `--run NHÃN=file1.jsonl[,file2.jsonl]` là một lượt; lặp
lại cùng nhãn là các lượt của cùng cấu hình, xếp theo cùng thứ tự seed. Nhãn đầu tiên là mốc so sánh:
lượt thứ i của cấu hình khác so theo cặp câu với lượt thứ i của mốc (McNemar chính xác).

Độ lệch chuẩn giữa các lượt (mẫu, ddof=1) đo nhiễu của mô hình. Khoảng tin cậy bootstrap lấy lại mẫu
theo câu, trên điểm trung bình của từng câu qua các lượt, đo độ bất định do chọn câu hỏi. Câu thiếu
hoặc lỗi trong một lượt là lỗi dừng, không bỏ qua: các lượt phải cùng một tập câu mới so được. Cấu hình
chỉ chạy nhóm 5 thì được chấm và so trên nhóm 5. Tập câu khác (ví dụ `multihop_split.json`) chọn bằng
`--split-file`.

Bảng theo node đặt agent tích hợp đủ cạnh từng ablation và RAG truyền thống: `đủ căn cứ` và `route
đúng` cho Adaptive RAG, `CRAG cứu được` (câu vòng đầu chấm chưa đúng, truy xuất lại rồi cuối cùng
đúng), `Self-RAG sinh lại → đúng`. Ba độ đo sau đọc vết `grade_log`, `critique`, `critique_rounds`
mà `run_baseline` đã ghi; cấu hình không có node đó thì ô là `–`.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

from lawrag.eval.citation_eval import RunRow, _gold_key, number_review_needed, read_run_rows
from lawrag.eval.compare_runs import (
    METRICS,
    Metric,
    composite_score,
    paired_p_value,
    question_kind,
)
from lawrag.eval.cv import GROUPS, bootstrap_mean_ci, default_questions
from lawrag.eval.testset import GROUP_NAMES, Question, read_questions

DEFAULT_SPLIT = "data/testset/balanced_split.json"
COMPOSITE = next(m for m in METRICS if m.key == "composite")
FULL_BASIS = next(m for m in METRICS if m.key == "full_basis")
ROUTE = next(m for m in METRICS if m.key == "route")
# Nhóm có câu nhiều nhãn (nhiều bước, hiệu lực, tính toán): báo `đủ căn cứ` riêng từng nhóm
FULL_BASIS_GROUPS = ("2", "3", "5")
# Cờ cấu hình agent trong `config` của dòng run -> tên thành phần; thiếu khóa là đang bật
AGENT_PARTS = (
    ("adaptive_enabled", "Adaptive"),
    ("crag_enabled", "CRAG"),
    ("self_critique_enabled", "Self-RAG"),
    ("multihop_enabled", "multi-hop"),
    ("calculate_enabled", "calculate"),
    ("formula_cards_enabled", "thẻ công thức"),
)
SHOWN_PARTS = ("Adaptive", "CRAG", "Self-RAG", "calculate")
NON_AGENT = {
    "baseline": "RAG truyền thống: hybrid + rerank, một lần",
    "semantic": "RAG truyền thống: chỉ semantic, một lần",
    "no-rag": "LLM không RAG",
}

Scores = dict[str, float]
# (tử, mẫu) của một độ đo theo node trên một lượt; None là lượt không có vết của node đó
Count = tuple[int, int] | None


def run_scores(rows: list[RunRow], questions: dict[str, Question], metric: Metric) -> Scores:
    """id câu -> điểm của một lượt; lượt phải phủ đủ tập câu, hoặc đủ riêng nhóm 5."""
    ok = {r.id: r for r in rows if r.id in questions and not r.error and r.outcome}
    if set(ok) not in (set(questions), {i for i, q in questions.items() if q.group == 5}):
        missing = sorted(set(questions) - set(ok))
        raise ValueError(f"lượt chạy thiếu {len(missing)} câu: {', '.join(missing[:5])}")
    # Câu được viết lại mà giữ id: run cũ mang nhãn cũ, chấm theo nhãn mới sẽ sai mà không ai biết
    stale = sorted(
        qid
        for qid, row in ok.items()
        if sorted(_gold_key(g) for g in row.gold)
        != sorted(_gold_key(g) for g in questions[qid].gold)
        or row.numeric_answer != questions[qid].numeric_answer
    )
    if stale:
        raise ValueError(
            f"{len(stale)} câu có nhãn trong run khác testset hiện tại, phải chạy lại: "
            f"{', '.join(stale[:5])}"
        )
    out: Scores = {}
    for qid, row in ok.items():
        if question_kind(questions[qid]) in metric.kinds:
            score = metric.score(row, questions[qid])
            if score is not None:
                out[qid] = score
    return out


def _ok_rows(rows: list[RunRow], questions: dict[str, Question]) -> list[tuple[RunRow, Question]]:
    return [(r, questions[r.id]) for r in rows if r.id in questions and not r.error and r.outcome]


def crag_counts(rows: list[RunRow], questions: dict[str, Question]) -> tuple[int, int, int] | None:
    """CRAG trên một lượt: (số câu vòng đầu `grade_context` chưa "correct", trong đó số câu có truy
    xuất lại, trong đó số câu cuối cùng đúng tổng hợp). None nếu lượt không có `grade_log`."""
    ok = _ok_rows(rows, questions)
    if not any(r.grade_log for r, _ in ok):
        return None
    weak = [
        (r, q) for r, q in ok if r.grade_log and r.grade_log[0].get("retrieval_eval") != "correct"
    ]
    again = [(r, q) for r, q in weak if len(r.grade_log) >= 2]
    return len(weak), len(again), sum(int(composite_score(r, q)) for r, q in again)


def selfrag_counts(rows: list[RunRow], questions: dict[str, Question]) -> Count:
    """Self-RAG trên một lượt: (số câu cuối cùng đúng tổng hợp, số câu self_critique bắt sinh lại).
    None nếu lượt không chạy self_critique (không có `critique`)."""
    ok = _ok_rows(rows, questions)
    if not any(r.critique is not None or r.critique_rounds for r, _ in ok):
        return None
    regen = [(r, q) for r, q in ok if r.critique_rounds > 0]
    return sum(int(composite_score(r, q)) for r, q in regen), len(regen)


def components(rows: list[RunRow]) -> str:
    """Thành phần của cấu hình đọc từ `config` của dòng run: agent đủ hay bỏ gì, hay RAG truyền thống."""
    config = next((r.config for r in rows if isinstance(r.config, dict)), None) or {}
    graph = config.get("graph")
    if graph != "agent":
        return NON_AGENT.get(str(graph), "–")
    off = [name for key, name in AGENT_PARTS if config.get(key, True) is False]
    if not off:
        return "Agent: " + " + ".join(SHOWN_PARTS)
    return "Agent bỏ " + ", ".join(off)


def _count_cell(counts: list[Count]) -> str:
    """Ô tỷ lệ tử/mẫu: một lượt `x (k/n)`, nhiều lượt `trung bình ± std (Σk/Σn)`."""
    present = [c for c in counts if c is not None]
    if not present:
        return "–"
    hit, total = sum(k for k, _ in present), sum(n for _, n in present)
    rates = [100 * k / n for k, n in present if n]
    if not rates:
        return "0 câu"
    text = f"{statistics.fmean(rates):.1f}"
    if len(rates) > 1:
        text += f" ± {statistics.stdev(rates):.1f}"
    return f"{text} ({hit}/{total})"


def _cell(runs: list[Scores], ids: list[str]) -> str:
    """Ô của một cấu hình trên tập `ids`: một lượt thì chỉ tỷ lệ, nhiều lượt thì kèm ± std."""
    if not ids or any(i not in runs[0] for i in ids):
        return "–"
    means = [100 * statistics.fmean(run[i] for i in ids) for run in runs]
    text = f"{statistics.fmean(means):.1f}"
    return text if len(means) == 1 else f"{text} ± {statistics.stdev(means):.1f}"


def _node_section(
    runs: dict[str, list[list[RunRow]]],
    questions: dict[str, Question],
    scores: dict[str, dict[str, list[Scores]]],
    reference: str,
) -> list[str]:
    """Bảng theo node: mỗi cấu hình một dòng, cột là phần việc của Adaptive RAG, CRAG, Self-RAG."""
    full_ids = list(scores[FULL_BASIS.key][reference][0])
    route_ids = list(scores[ROUTE.key][reference][0])
    group_ids = {
        g: [i for i in full_ids if str(questions[i].group) == g] for g in FULL_BASIS_GROUPS
    }
    all_ids = list(scores[COMPOSITE.key][reference][0])
    heads = [f"đủ căn cứ nhóm {g} ({len(ids)})" for g, ids in group_ids.items()]
    lines = [
        "",
        "## Theo node: Adaptive RAG, CRAG, Self-RAG (%)",
        "",
        "Agent tích hợp cả ba hướng; mỗi dòng ablation bỏ một thành phần; RAG truyền thống truy xuất "
        "một lần rồi sinh, không có node nào trong ba hướng. `đủ căn cứ` (Adaptive RAG: tách câu "
        "con, tổng hợp nhiều căn cứ) chấm câu có từ hai nhãn: trả lời và mọi nhãn đều có trích dẫn "
        "trúng. `route đúng` (Adaptive RAG: phân loại câu hỏi) chỉ có ở cấu hình có route. "
        "`CRAG cứu được`: trong các câu vòng đầu `grade_context` chấm chưa đúng (incorrect hay "
        "ambiguous) và có truy xuất lại, tỷ lệ câu cuối cùng đúng tổng hợp. `Self-RAG sinh lại → "
        "đúng`: trong các câu self_critique bắt sinh lại, tỷ lệ câu cuối cùng đúng tổng hợp. Ngoặc là "
        "tử/mẫu cộng qua các lượt; `–` là cấu hình không có node đó (hoặc run cũ không ghi vết).",
        "",
        f"| Cấu hình | Thành phần | đúng tổng hợp | {' | '.join(heads)} "
        f"| đủ căn cứ, mọi câu nhiều nhãn ({len(full_ids)}) | route đúng | CRAG cứu được "
        "| Self-RAG sinh lại → đúng |",
        "|---|---|" + "---:|" * (len(heads) + 5),
    ]
    triggered: list[str] = []
    for label, rs in runs.items():
        full = scores[FULL_BASIS.key][label]
        crag = [crag_counts(r, questions) for r in rs]
        cells = [
            _cell(scores[COMPOSITE.key][label], all_ids),
            *(_cell(full, ids) for ids in group_ids.values()),
            _cell(full, full_ids),
            _cell(scores[ROUTE.key][label], route_ids),
            _count_cell([None if c is None else (c[2], c[1]) for c in crag]),
            _count_cell([selfrag_counts(r, questions) for r in rs]),
        ]
        lines.append(f"| {label} | {components(rs[0])} | {' | '.join(cells)} |")
        present = [c for c in crag if c is not None]
        if present:
            triggered.append(
                f"{label} {sum(c[0] for c in present)} câu vòng đầu chưa đúng, "
                f"{sum(c[1] for c in present)} câu truy xuất lại"
            )
    if triggered:
        lines += ["", "CRAG cộng qua các lượt: " + "; ".join(triggered) + "."]
    review = {
        label: sorted(
            {
                r.id
                for rows in rs
                for r in rows
                if r.id in questions and number_review_needed(r, questions[r.id])
            }
        )
        for label, rs in runs.items()
    }
    flagged = [f"{label}: {', '.join(ids)}" for label, ids in review.items() if ids]
    lines += [
        "",
        "Số đúng nhưng câu trả lời nêu từ hai giá trị cùng đơn vị đáp án, cần xem tay: "
        + ("; ".join(flagged) if flagged else "không")
        + ".",
    ]
    return lines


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
        "bootstrap theo câu (10.000 lần) trên điểm trung bình của từng câu qua các lượt. Câu ngoài "
        "phạm vi và câu không căn cứ tính đúng khi không trả lời (từ chối, không đủ căn cứ hay hỏi "
        "lại), cùng một luật cho mọi cấu hình (deviation #98); số đúng chỉ nhận số có đơn vị đáp án.",
        "",
        f"| Cấu hình | Thành phần | Số lượt | {' | '.join(heads)} | KTC 95% |",
        "|---|---|---:|" + "---:|" * (len(heads) + 1),
    ]
    for label, rs in composite.items():
        low, high = bootstrap_mean_ci([statistics.fmean(r[i] for r in rs) for i in rs[0]])
        cells = " | ".join(_cell(rs, ids) for ids in by_group.values())
        lines.append(
            f"| {label} | {components(runs[label][0])} | {len(rs)} | {cells} "
            f"| {100 * low:.1f}–{100 * high:.1f} |"
        )
    reference, ref_runs = next(iter(composite.items()))
    lines += _node_section(runs, questions, scores, reference)
    others = [m for m in METRICS if m not in (COMPOSITE, FULL_BASIS, ROUTE)]
    lines += [
        "",
        "## Độ đo khác (%)",
        "",
        f"| Cấu hình | {' | '.join(m.label for m in others)} |",
        "|---|" + "---:|" * len(others),
    ]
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
