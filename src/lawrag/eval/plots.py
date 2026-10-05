"""Vẽ biểu đồ kết quả đo truy xuất cho báo cáo: PNG nền sáng, đọc được khi in đen trắng.

Đọc một hoặc nhiều file kết quả của `retrieval_eval.py` (mỗi lần chạy có thể chỉ đo một vài cấu
hình), gộp theo cấu hình rồi vẽ hai hình:

    recall-by-group.png   Recall@5 theo nhóm câu hỏi, mỗi cấu hình một màu, số ghi trên cột
    recall-at-k.png       Recall@k (k = 1, 3, 5, 8) của từng cấu hình trên toàn bộ câu

Màu theo vai trò, cố định theo cấu hình chứ không theo thứ hạng: semantic xanh dương, no-rerank
cam, hybrid xanh ngọc (đã qua bộ kiểm phân biệt màu cho người mù màu; xanh ngọc tương phản dưới
3:1 trên nền sáng nên mọi cột đều ghi số và báo cáo kèm bảng số). Thời gian chạy không vẽ, vì ba
cấu hình chênh nhau hai bậc độ lớn; để ở bảng.

Cách chạy:
    make eval-plots
    python -m lawrag.eval.plots docs/results/retrieval/A.json docs/results/retrieval/B.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

LABELS = {"semantic": "Semantic", "no-rerank": "Hybrid (RRF)", "hybrid": "Hybrid + rerank"}
COLORS = {"semantic": "#2a78d6", "no-rerank": "#eb6834", "hybrid": "#1baf7a"}
SURFACE, INK, INK_2, MUTED, GRID, AXIS = (
    "#fcfcfb",
    "#0b0b0b",
    "#52514e",
    "#898781",
    "#e1e0d9",
    "#c3c2b7",
)
GROUP_LABELS = {
    "nhóm 1": "Nhóm 1\ntra cứu",
    "nhóm 2": "Nhóm 2\nnhiều bước",
    "nhóm 3": "Nhóm 3\nhiệu lực",
    "nhóm 5": "Nhóm 5\ntính toán",
    "tất cả": "Tất cả",
}


def load_metrics(paths: list[Path]) -> dict[str, dict[str, dict[str, float]]]:
    """Gộp `metrics` của nhiều file; cùng một cấu hình thì file sau thắng."""
    merged: dict[str, dict[str, dict[str, float]]] = {}
    for path in paths:
        merged.update(json.loads(path.read_text(encoding="utf-8"))["metrics"])
    return {m: merged[m] for m in LABELS if m in merged}


def _style(ax) -> None:
    ax.set_facecolor(SURFACE)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(colors=INK_2, length=0)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_ylim(0, 1.08)


def plot_recall_by_group(metrics, out: Path, k: int = 5) -> Path:
    parts = [p for p in GROUP_LABELS if any(p in rows for rows in metrics.values())]
    modes = list(metrics)
    width = 0.8 / len(modes)
    fig, ax = plt.subplots(figsize=(8, 4), facecolor=SURFACE)
    _style(ax)
    for i, mode in enumerate(modes):
        xs = [j + (i - (len(modes) - 1) / 2) * width for j in range(len(parts))]
        values = [metrics[mode].get(p, {}).get(f"recall@{k}", 0.0) for p in parts]
        bars = ax.bar(
            xs,
            values,
            width,
            color=COLORS[mode],
            label=LABELS[mode],
            edgecolor=SURFACE,
            linewidth=2,
        )
        ax.bar_label(bars, labels=[f"{v:.2f}" for v in values], padding=2, fontsize=8, color=INK_2)
    counts = [int(next(iter(metrics.values())).get(p, {}).get("n", 0)) for p in parts]
    ax.set_xticks(range(len(parts)))
    ax.set_xticklabels(
        [f"{GROUP_LABELS[p]}\n(n = {n})" for p, n in zip(parts, counts, strict=True)]
    )
    ax.set_ylabel(f"Recall@{k}", color=INK_2)
    ax.set_title(f"Recall@{k} theo nhóm câu hỏi", color=INK, loc="left", fontsize=12)
    ax.legend(
        frameon=False,
        ncols=len(modes),
        loc="lower right",
        bbox_to_anchor=(1, 1.0),
        labelcolor=INK_2,
    )
    fig.tight_layout()
    path = out / "recall-by-group.png"
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return path


def plot_recall_at_k(metrics, out: Path) -> Path:
    ks = (1, 3, 5, 8)
    fig, ax = plt.subplots(figsize=(6, 4), facecolor=SURFACE)
    _style(ax)
    for mode, rows in metrics.items():
        values = [rows["tất cả"][f"recall@{k}"] for k in ks]
        ax.plot(
            ks,
            values,
            color=COLORS[mode],
            linewidth=2,
            marker="o",
            markersize=7,
            label=LABELS[mode],
        )
        ax.annotate(
            f"{LABELS[mode]} {values[-1]:.2f}",
            (ks[-1], values[-1]),
            xytext=(6, 0),
            textcoords="offset points",
            va="center",
            fontsize=8,
            color=INK_2,
        )
    ax.set_xticks(ks)
    ax.set_xlim(0.5, 11)
    ax.set_xlabel("k (số chunk đầu được xét)", color=INK_2)
    ax.set_ylabel("Recall@k", color=INK_2)
    n = int(next(iter(metrics.values()))["tất cả"]["n"])
    ax.set_title(f"Recall@k trên toàn bộ {n} câu", color=INK, loc="left", fontsize=12)
    ax.legend(frameon=False, loc="lower right", labelcolor=INK_2)
    fig.tight_layout()
    path = out / "recall-at-k.png"
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("results", nargs="+", type=Path, help="file JSON của retrieval_eval")
    parser.add_argument("--out", type=Path, default=Path("docs/results/figures"))
    args = parser.parse_args(argv)

    metrics = load_metrics(args.results)
    if not metrics:
        raise SystemExit("không có cấu hình nào trong các file đã cho")
    args.out.mkdir(parents=True, exist_ok=True)
    for path in (plot_recall_by_group(metrics, args.out), plot_recall_at_k(metrics, args.out)):
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
