"""Phiếu gán nhãn tay và độ đồng thuận giữa Jev và người (deviation #79).

Hai người gán nhãn độc lập trên hai bản sao của cùng một phiếu; báo cáo so Jev với người thứ nhất
và so hai người với nhau. Cùng bộ nhãn dùng để chọn lời câu hỏi tiếng Anh hay tiếng Việt: chấm
cùng các câu đó bằng `--lang en` và `--lang vi` rồi đưa cả hai file điểm vào `agree`.
Các ngưỡng (faithfulness == 1,0; relevancy ≥ 0,5) được cố định trước khi xem nhãn.

Cách dùng:
    make judge-sheet ARGS="--file <run.jsonl> --out data/testset/judge_labels.csv"
    # hai người gán nhãn judge_labels.csv và judge_labels_2.csv, rồi chấm riêng 30 câu đó:
    make eval-answers ARGS="score --file <run.jsonl> --ids data/testset/judge_labels.csv --repeats 3 \\
        --out-dir docs/results/judge/labelled --lang en"      # và lại với --lang vi
    make judge-agree ARGS="--labels data/testset/judge_labels.csv --labels2 data/testset/judge_labels_2.csv \\
        --scores docs/results/judge/labelled/<run>.jev-en.jsonl \\
        --scores docs/results/judge/labelled/<run>.jev-vi.jsonl"
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from collections import defaultdict
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

import numpy as np

from lawrag.config import get_settings
from lawrag.eval.answer_eval import metric_value, read_scored
from lawrag.eval.judge_items import JudgeItem, build_items

JUDGED_GROUPS = (1, 2, 3, 5)
EXCERPT_CHARS = 300
FAITH_THRESHOLD = 1.0
RELEVANCY_THRESHOLD = 0.5
SHEET_COLUMNS = (
    "id",
    "group",
    "question",
    "answer",
    "reference_answer",
    "passages_excerpt",
    "human_correctness",
    "human_faithful",
    "human_relevant",
    "labeller",
    "note",
)


def sample_items(items: list[JudgeItem], n: int = 30, seed: int = 42) -> list[JudgeItem]:
    """Mẫu phân tầng theo nhóm 1, 2, 3, 5, sắp theo id, tất định theo `seed` và danh sách item.

    Hạn mức chia đều; nhóm có ít câu hơn hạn mức thì lấy hết, phần thiếu chia lại cho các
    nhóm còn câu.
    """
    by_group: dict[int, list[JudgeItem]] = {
        g: sorted((i for i in items if i.group == g), key=lambda i: i.id) for g in JUDGED_GROUPS
    }
    by_group = {g: v for g, v in by_group.items() if v}
    if not by_group:
        return []
    quota = {g: 0 for g in by_group}
    left = min(n, sum(len(v) for v in by_group.values()))
    while left > 0:
        open_groups = [g for g in by_group if quota[g] < len(by_group[g])]
        for g in open_groups:
            if left == 0:
                break
            quota[g] += 1
            left -= 1
    rng = np.random.default_rng(seed)
    picked: list[JudgeItem] = []
    for g in sorted(by_group):
        order = rng.permutation(len(by_group[g]))[: quota[g]]
        picked.extend(by_group[g][int(i)] for i in order)
    return sorted(picked, key=lambda i: i.id)


def passages_excerpt(item: JudgeItem) -> str:
    """Dòng đầu mỗi đoạn và 300 ký tự đầu của nội dung, cách nhau một dòng trống."""
    parts = []
    for passage in item.passages:
        header, _, text = passage.partition("\n")
        parts.append(f"{header}\n{text[:EXCERPT_CHARS]}")
    return "\n\n".join(parts)


def write_sheet(items: list[JudgeItem], out: Path) -> None:
    """Ghi phiếu CSV (UTF-8 có BOM để Excel đọc đúng tiếng Việt), cột nhãn để trống."""
    if out.exists():
        raise FileExistsError(f"{out} đã có, không ghi đè (sợ mất nhãn đã gán)")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=SHEET_COLUMNS)
        writer.writeheader()
        for item in items:
            writer.writerow(
                {
                    "id": item.id,
                    "group": item.group,
                    "question": item.question,
                    "answer": item.answer,
                    "reference_answer": item.reference_answer,
                    "passages_excerpt": passages_excerpt(item),
                }
            )


# --- thống kê (chỉ numpy) ---------------------------------------------------------------


def weighted_kappa(a: Sequence[int], b: Sequence[int], *, k: int) -> float:
    """Kappa trọng số tuyến tính cho nhãn 0..k-1. NaN khi kỳ vọng ngẫu nhiên không có bất đồng."""
    obs = np.zeros((k, k))
    for x, y in zip(a, b, strict=True):
        obs[x, y] += 1
    obs /= obs.sum()
    expected = np.outer(obs.sum(axis=1), obs.sum(axis=0))
    idx = np.arange(k)
    weights = np.abs(idx[:, None] - idx[None, :]) / (k - 1)
    denom = float((weights * expected).sum())
    if denom == 0:
        return math.nan
    return 1.0 - float((weights * obs).sum()) / denom


def cohen_kappa(a: Sequence[int], b: Sequence[int]) -> float:
    """Kappa Cohen cho nhãn 0/1. NaN khi cả hai bên đều một nhãn duy nhất."""
    return weighted_kappa(a, b, k=2)


def _ranks(values: Sequence[float]) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    order = np.argsort(arr, kind="stable")
    ranks = np.empty(len(arr))
    i = 0
    while i < len(arr):
        j = i
        while j + 1 < len(arr) and arr[order[j + 1]] == arr[order[i]]:
            j += 1
        ranks[order[i : j + 1]] = (i + j) / 2 + 1  # hạng trung bình cho giá trị bằng nhau
        i = j + 1
    return ranks


def spearman(a: Sequence[float], b: Sequence[float]) -> float:
    """Tương quan hạng Spearman (hạng trung bình). NaN khi một bên là hằng số."""
    ra, rb = _ranks(a) - _ranks(a).mean(), _ranks(b) - _ranks(b).mean()
    denom = math.sqrt(float((ra**2).sum()) * float((rb**2).sum()))
    return math.nan if denom == 0 else float((ra * rb).sum()) / denom


def bootstrap_ci(
    fn: Callable[[list, list], float],
    a: Sequence,
    b: Sequence,
    *,
    n: int = 1000,
    seed: int = 42,
) -> tuple[float, float]:
    """Khoảng tin cậy 95% (phân vị 2,5 và 97,5) bằng cách lấy lại mẫu các cặp chỉ số.

    Lần lấy mẫu mà thống kê không xác định (NaN, ví dụ cả mẫu một nhãn) bị bỏ; không còn
    lần nào hợp lệ thì trả (NaN, NaN).
    """
    rng = np.random.default_rng(seed)
    a_arr, b_arr = list(a), list(b)
    stats = []
    for _ in range(n):
        idx = rng.integers(0, len(a_arr), size=len(a_arr))
        value = fn([a_arr[i] for i in idx], [b_arr[i] for i in idx])
        if not math.isnan(value):
            stats.append(value)
    if not stats:
        return math.nan, math.nan
    lo, hi = np.percentile(stats, [2.5, 97.5])
    return float(lo), float(hi)


def accuracy(a: Sequence[int], b: Sequence[int]) -> float:
    return float(np.mean([x == y for x, y in zip(a, b, strict=True)]))


def false_accept_rate(human: Sequence[int], jev: Sequence[int]) -> tuple[float | None, int]:
    """(tỉ lệ Jev nói có trong số câu người nói không, số câu người nói không).

    None khi người không đánh dấu câu nào là 0.
    """
    negatives = [j for h, j in zip(human, jev, strict=True) if h == 0]
    if not negatives:
        return None, 0
    return sum(negatives) / len(negatives), len(negatives)


# --- đọc nhãn và dựng báo cáo ------------------------------------------------------------


def _parse(value: str, allowed: range, column: str, qid: str) -> int | None:
    value = (value or "").strip()
    if not value:
        return None
    if not value.isdigit() or int(value) not in allowed:
        raise ValueError(f"{qid}: {column}={value!r} ngoài {allowed.start}..{allowed.stop - 1}")
    return int(value)


def read_labels(path: Path) -> dict[str, dict[str, int | None]]:
    """id -> {correctness, faithful, relevant}; ô trống là None, giá trị lạ thì báo lỗi."""
    labels: dict[str, dict[str, int | None]] = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            qid = row["id"]
            labels[qid] = {
                "correctness": _parse(
                    row.get("human_correctness", ""), range(5), "correctness", qid
                ),
                "faithful": _parse(row.get("human_faithful", ""), range(2), "faithful", qid),
                "relevant": _parse(row.get("human_relevant", ""), range(2), "relevant", qid),
            }
    return labels


def _num(x: float | None, digits: int = 2) -> str:
    if x is None or math.isnan(x):
        return "n/a"
    return f"{x:.{digits}f}".replace(".", ",")


def _ci(fn: Callable[[list, list], float], a: list, b: list) -> str:
    lo, hi = bootstrap_ci(fn, a, b)
    return f"[{_num(lo)}; {_num(hi)}]"


def _pairs(
    labels: dict[str, dict[str, int | None]],
    scored: dict[str, dict],
    human_key: str,
    score_key: str,
) -> tuple[list[int], list[float], int, int]:
    """(nhãn người, điểm Jev, số câu chưa nhãn, số câu Jev lỗi/thiếu điểm)."""
    human: list[int] = []
    jev: list[float] = []
    unlabelled = missing = 0
    for qid in sorted(labels):
        h = labels[qid][human_key]
        if h is None:
            unlabelled += 1
            continue
        # Cùng quy tắc với summarise/compare: dòng chỉ lỗi "unparsed" mà chỉ số có thì vẫn dùng
        value = metric_value(scored.get(qid), score_key)
        if value is None:
            missing += 1
            continue
        human.append(h)
        jev.append(value)
    return human, jev, unlabelled, missing


def _header(n: int, unlabelled: int, missing: int) -> str:
    return f"n = {n} (chưa gán nhãn: {unlabelled}, Jev lỗi hoặc thiếu điểm: {missing})"


def _binary_section(
    title: str,
    human: list[int],
    jev_score: list[float],
    predicate: Callable[[float], bool],
    counts: tuple[int, int],
) -> list[str]:
    jev = [int(predicate(s)) for s in jev_score]
    lines = [f"### {title}", "", _header(len(human), *counts), ""]
    if not human:
        return lines + ["Không có câu nào để so.", ""]
    far, n_neg = false_accept_rate(human, jev)
    far_text = (
        "không có câu"
        if far is None
        else f"{_num(far * 100, 1)}% ({sum(j for h, j in zip(human, jev, strict=True) if h == 0)}/{n_neg})"
    )
    lines += [
        f"- Kappa Cohen: {_num(cohen_kappa(human, jev))} {_ci(cohen_kappa, human, jev)}",
        f"- Độ chính xác: {_num(accuracy(human, jev))} {_ci(accuracy, human, jev)}",
        f"- Tỉ lệ chấp nhận sai (người nói không, Jev nói có): {far_text}",
        "",
    ]
    return lines


def agreement_report(
    labels: dict[str, dict[str, int | None]],
    labels2: dict[str, dict[str, int | None]] | None,
    score_files: dict[str, dict[str, dict]],
) -> str:
    out = [
        "# Độ đồng thuận Jev và người gán nhãn",
        "",
        "Ngưỡng cố định trước khi xem nhãn: faithfulness == 1,0 là có; relevancy >= 0,5 là có; "
        "độ đúng của Jev lấy mức có xác suất cao nhất (argmax) của `correctness_level`. "
        "Khoảng trong ngoặc vuông là CI 95% bootstrap (1000 lần, seed 42). "
        "Nhãn người dùng để so là bản `--labels`.",
        "",
    ]
    for name, scored in score_files.items():
        out += [f"## {name}", "", "### Độ đúng (người 0–4)", ""]
        h, j, un, miss = _pairs(labels, scored, "correctness", "correctness_level")
        out += [_header(len(h), un, miss), ""]
        if h:
            wk = lambda x, y: weighted_kappa(x, y, k=5)  # noqa: E731
            out += [
                f"- Level argmax, kappa trọng số tuyến tính: {_num(wk(h, j))} {_ci(wk, h, j)}",
                f"- Level argmax, Spearman: {_num(spearman(h, j))} {_ci(spearman, h, j)}",
            ]
        h, j, un, miss = _pairs(labels, scored, "correctness", "answer_correctness")
        out += ["", "Answer Correctness (F1):", "", _header(len(h), un, miss), ""]
        if h:
            out += [f"- Spearman: {_num(spearman(h, j))} {_ci(spearman, h, j)}"]
        out.append("")
        h, j, un, miss = _pairs(labels, scored, "faithful", "faithfulness")
        out += _binary_section(
            "Faithfulness (== 1,0) so với human_faithful",
            h,
            j,
            lambda s: s >= FAITH_THRESHOLD,
            (un, miss),
        )
        h, j, un, miss = _pairs(labels, scored, "relevant", "answer_relevancy")
        out += _binary_section(
            "Relevancy (>= 0,5) so với human_relevant",
            h,
            j,
            lambda s: s >= RELEVANCY_THRESHOLD,
            (un, miss),
        )
    if labels2 is not None:
        out += ["## Người–người", ""]
        for title, key, k in (
            ("Độ đúng (kappa trọng số tuyến tính)", "correctness", 5),
            ("Faithful (kappa Cohen)", "faithful", 2),
            ("Relevant (kappa Cohen)", "relevant", 2),
        ):
            both = [
                (labels[q][key], labels2[q][key])
                for q in sorted(labels)
                if q in labels2 and labels[q][key] is not None and labels2[q][key] is not None
            ]
            x, y = [p[0] for p in both], [p[1] for p in both]
            value = weighted_kappa(x, y, k=k) if x else math.nan
            ci = _ci(partial(weighted_kappa, k=k), x, y) if x else ""
            out.append(f"- {title}: {_num(value)} {ci} (n = {len(x)})")
        out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p_sheet = sub.add_parser("sheet", help="sinh phiếu gán nhãn tay, không ghi đè file có sẵn")
    p_sheet.add_argument("--file", type=Path, required=True, help="JSONL của lần chạy")
    p_sheet.add_argument(
        "--questions",
        type=Path,
        nargs="+",
        default=[settings.data_dir / "testset" / "questions.jsonl"],
        help="một hoặc nhiều file câu hỏi (run gộp nhiều file thì truyền đủ)",
    )
    p_sheet.add_argument(
        "--chunks", type=Path, default=settings.data_dir / "processed" / "chunks.jsonl"
    )
    p_sheet.add_argument("--split", choices=("dev", "test", "all"), default="all")
    p_sheet.add_argument(
        "--out", type=Path, default=settings.data_dir / "testset" / "judge_labels.csv"
    )
    p_sheet.add_argument("--n", type=int, default=30, help="số câu trong phiếu (mặc định 30)")
    p_sheet.add_argument("--seed", type=int, default=42)
    p_agree = sub.add_parser("agree", help="so Jev với nhãn người, ghi báo cáo .md")
    p_agree.add_argument("--labels", type=Path, required=True, help="phiếu của người thứ nhất")
    p_agree.add_argument(
        "--labels2", type=Path, help="phiếu của người thứ hai (tính kappa người–người)"
    )
    p_agree.add_argument(
        "--scores",
        type=Path,
        action="append",
        required=True,
        help="JSONL điểm Jev, lặp lại cho en/vi",
    )
    p_agree.add_argument("--out", type=Path, default=Path("docs/results/judge/agreement.md"))
    args = parser.parse_args(argv)

    if args.command == "sheet":
        for path in (args.file, *args.questions, args.chunks):
            if not path.is_file():
                parser.error(f"không thấy file: {path}")
        items, _ = build_items(
            args.file,
            args.questions,
            args.chunks,
            split=args.split,
            context_chars=settings.judge_context_chars,
        )
        picked = sample_items(items, n=args.n, seed=args.seed)
        try:
            write_sheet(picked, args.out)
        except FileExistsError as exc:
            parser.error(str(exc))
        by_group: dict[int, int] = defaultdict(int)
        for item in picked:
            by_group[item.group] += 1
        print(f"Đã ghi {args.out}: {len(picked)} câu, theo nhóm {dict(sorted(by_group.items()))}")
        return 0

    for path in (args.labels, args.labels2, *args.scores):
        if path is not None and not path.is_file():
            parser.error(f"không thấy file: {path}")
    try:
        labels = read_labels(args.labels)
        labels2 = read_labels(args.labels2) if args.labels2 else None
    except ValueError as exc:
        parser.error(str(exc))
    score_files = {p.stem: read_scored(p) for p in args.scores}
    text = agreement_report(labels, labels2, score_files)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print(text)
    print(f"Đã ghi {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
