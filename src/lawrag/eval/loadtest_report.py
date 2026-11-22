"""Gộp kết quả Locust thành một bảng: p50/p95 độ trễ và throughput theo số người hỏi đồng thời.

`make loadtest` ghi `docs/results/loadtest/<nhãn>-u<số user>_stats.csv` (định dạng `--csv` của
Locust). Lệnh này đọc mọi file `*_stats.csv` trong thư mục, lấy dòng `Aggregated`, số user đọc từ
đuôi `-u<N>` của tên file, rồi ghi `summary.md` cùng thư mục.

    python -m lawrag.eval.loadtest_report [--dir docs/results/loadtest]
"""

from __future__ import annotations

import argparse
import csv
import re
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DIR = Path("docs/results/loadtest")
STATS_SUFFIX = "_stats.csv"
USERS_RE = re.compile(r"-u(\d+)$")


@dataclass(frozen=True)
class RunStats:
    """Một lượt chạy Locust (một file `_stats.csv`)."""

    label: str
    users: int
    requests: int
    failures: int
    rps: float
    p50_ms: float | None
    p95_ms: float | None
    max_ms: float


def _ms(value: str) -> float | None:
    """Phân vị của Locust; `N/A` khi lượt chạy chưa có request nào xong."""
    return None if value == "N/A" else float(value)


def _s(ms: float | None) -> str:
    return "-" if ms is None else f"{ms / 1000:.1f}"


def read_stats(path: Path) -> RunStats:
    """Đọc dòng `Aggregated` của một file `_stats.csv`."""
    label = path.name.removesuffix(STATS_SUFFIX)
    m = USERS_RE.search(label)
    if not m:
        raise ValueError(f"{path.name}: tên file phải kết thúc bằng -u<số user>{STATS_SUFFIX}")
    with path.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["Name"] == "Aggregated"]
    if not rows:
        raise ValueError(f"{path.name}: không có dòng Aggregated")
    r = rows[0]
    return RunStats(
        label=label.removesuffix(m.group(0)),
        users=int(m.group(1)),
        requests=int(r["Request Count"]),
        failures=int(r["Failure Count"]),
        rps=float(r["Requests/s"]),
        p50_ms=_ms(r["50%"]),
        p95_ms=_ms(r["95%"]),
        max_ms=float(r["Max Response Time"]),
    )


def render(runs: list[RunStats]) -> str:
    """Bảng Markdown, xếp theo nhãn rồi số user."""
    lines = [
        "# Đo tải API bằng Locust",
        "",
        "Sinh bởi `python -m lawrag.eval.loadtest_report`. Độ trễ tính bằng giây, throughput là số",
        "câu hỏi xong mỗi phút (gồm cả câu lỗi). Cách chạy ở `docs/huong-dan-chay.md`.",
        "",
        "| Nhãn | User | Câu | Lỗi | Câu/phút | p50 (s) | p95 (s) | Max (s) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in sorted(runs, key=lambda r: (r.label, r.users)):
        lines.append(
            f"| {r.label} | {r.users} | {r.requests} | {r.failures} | {r.rps * 60:.1f} "
            f"| {_s(r.p50_ms)} | {_s(r.p95_ms)} | {_s(r.max_ms)} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gộp kết quả Locust thành bảng Markdown")
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    args = parser.parse_args(argv)
    paths = sorted(args.dir.glob(f"*{STATS_SUFFIX}"))
    if not paths:
        print(f"không có file *{STATS_SUFFIX} trong {args.dir}; chạy make loadtest trước")
        return 1
    out = args.dir / "summary.md"
    out.write_text(render([read_stats(p) for p in paths]), encoding="utf-8")
    print(f"{len(paths)} lượt chạy -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
