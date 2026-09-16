"""Thống kê kho: số văn bản, số Điều, số Khoản, số chunk, phân bố độ dài -> docs/notes/corpus-stats.md.

Đọc các file mà `make process` và `make knowledge` đã sinh (không đọc lại raw, không cần mô hình),
in bảng Markdown ra file để dán vào báo cáo. Con số ở đây là **số đo trên snapshot hiện tại**, chạy
lại sau mỗi lần crawl để cập nhật; file đầu ra ghi rõ ngày snapshot và ngày chạy.

    make stats
    .venv/bin/python -m lawrag.processing.stats [--processed-dir ...] [--out docs/notes/corpus-stats.md]
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from statistics import median

from lawrag.config import get_settings
from lawrag.schemas import Chunk
from lawrag.storage.raw import RawStore

# Khoảng độ dài chunk (ký tự). Ngưỡng 3000 là MAX_ARTICLE_CHARS của chunker, nên cột cuối là
# những Điều đã bị tách xuống Khoản mà Khoản vẫn dài.
LENGTH_BINS = ((0, 500), (500, 1000), (1000, 2000), (2000, 3000), (3000, None))


@dataclass
class CorpusStats:
    snapshot_date: str | None = None
    documents: int = 0
    by_doc_type: Counter = field(default_factory=Counter)
    by_eff_effect: Counter = field(default_factory=Counter)
    consolidated: int = 0
    fallback_parser_docs: int = 0
    validity_conflict_docs: int = 0
    docs_with_warnings: int = 0
    articles: int = 0
    clauses: int = 0
    chunks: int = 0
    article_chunks: int = 0
    clause_chunks: int = 0
    chunks_with_own_status: int = 0
    chunk_lengths: list[int] = field(default_factory=list)
    relations: int = 0
    article_status_events: int = 0
    definitions: int = 0

    @property
    def length_summary(self) -> dict[str, int]:
        if not self.chunk_lengths:
            return {}
        lengths = sorted(self.chunk_lengths)
        p90 = lengths[min(len(lengths) - 1, int(len(lengths) * 0.9))]
        return {
            "min": lengths[0],
            "median": int(median(lengths)),
            "p90": p90,
            "max": lengths[-1],
            "mean": int(sum(lengths) / len(lengths)),
        }

    @property
    def length_histogram(self) -> list[tuple[str, int]]:
        rows = []
        for lo, hi in LENGTH_BINS:
            n = sum(1 for x in self.chunk_lengths if x >= lo and (hi is None or x < hi))
            label = f"{lo}–{hi}" if hi is not None else f"≥ {lo}"
            rows.append((label, n))
        return rows


def collect(processed_dir: Path, raw_dir: Path | None = None) -> CorpusStats:
    """Gom số liệu từ các file đã sinh. Thiếu file nào thì phần đó bằng 0, không dừng."""
    stats = CorpusStats()

    for row in RawStore.read_jsonl(processed_dir / "parser_report.jsonl"):
        stats.documents += 1
        stats.articles += int(row.get("articles") or 0)
        stats.clauses += int(row.get("clauses") or 0)
        stats.fallback_parser_docs += bool(row.get("used_fallback"))
        stats.validity_conflict_docs += bool(row.get("validity_conflict"))
        stats.docs_with_warnings += bool(row.get("warnings"))

    seen_docs: dict[str, tuple[str | None, str | None, bool]] = {}
    chunks_path = processed_dir / "chunks.jsonl"
    if chunks_path.exists():
        with chunks_path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                chunk = Chunk.model_validate_json(line)
                stats.chunks += 1
                stats.chunk_lengths.append(len(chunk.text))
                if chunk.level == "article":
                    stats.article_chunks += 1
                else:
                    stats.clause_chunks += 1
                if chunk.metadata.article_eff_effect:
                    stats.chunks_with_own_status += 1
                meta = chunk.metadata
                seen_docs.setdefault(chunk.doc_id, (meta.doc_type, meta.eff_effect, False))
                if stats.snapshot_date is None and meta.snapshot_date:
                    stats.snapshot_date = meta.snapshot_date.isoformat()

    for doc_type, effect, _ in seen_docs.values():
        stats.by_doc_type[doc_type or "(không rõ)"] += 1
        stats.by_eff_effect[effect or "(không rõ)"] += 1

    # Văn bản hợp nhất chỉ manifest biết; raw_dir để None thì bỏ qua cột này.
    if raw_dir is not None:
        for row in RawStore.read_jsonl(RawStore(raw_dir).manifest):
            if row.get("isConsolidatedDocument"):
                stats.consolidated += 1
            if stats.snapshot_date is None and row.get("snapshot_date"):
                stats.snapshot_date = str(row["snapshot_date"])

    stats.relations = sum(1 for _ in RawStore.read_jsonl(processed_dir / "relations.jsonl"))
    stats.article_status_events = sum(
        1 for _ in RawStore.read_jsonl(processed_dir / "article_status.jsonl")
    )
    stats.definitions = sum(1 for _ in RawStore.read_jsonl(processed_dir / "definitions.jsonl"))
    return stats


def render(stats: CorpusStats, *, today: date | None = None) -> str:
    """Bảng Markdown để dán thẳng vào báo cáo."""
    today = today or date.today()
    lines = [
        "# Thống kê kho dữ liệu",
        "",
        f"Snapshot: **{stats.snapshot_date or 'không rõ'}** · chạy `make stats` ngày {today.isoformat()}.",
        "Sinh tự động, không sửa tay; chạy lại sau mỗi lần `make process`.",
        "",
        "## Tổng quan",
        "",
        "| Chỉ số | Giá trị |",
        "|---|---|",
        f"| Văn bản | {stats.documents} |",
        f"| Văn bản hợp nhất | {stats.consolidated} |",
        f"| Điều | {stats.articles} |",
        f"| Khoản | {stats.clauses} |",
        f"| Chunk | {stats.chunks} (Điều: {stats.article_chunks}, Khoản: {stats.clause_chunks}) |",
        f"| Chunk có hiệu lực riêng ở cấp Điều/Khoản | {stats.chunks_with_own_status} |",
        f"| Cạnh quan hệ văn bản | {stats.relations} |",
        f"| Sự kiện hiệu lực cấp Điều | {stats.article_status_events} |",
        f"| Thuật ngữ | {stats.definitions} |",
        f"| Văn bản đi parser dự phòng (HTML cũ) | {stats.fallback_parser_docs} |",
        f"| Văn bản parser có cảnh báo | {stats.docs_with_warnings} |",
        f"| Văn bản có mâu thuẫn hiệu lực | {stats.validity_conflict_docs} |",
        "",
        "## Theo loại văn bản",
        "",
        "| Loại | Số văn bản |",
        "|---|---|",
        *(f"| {k} | {v} |" for k, v in stats.by_doc_type.most_common()),
        "",
        "## Theo hiệu lực (cấp văn bản)",
        "",
        "| Hiệu lực | Số văn bản |",
        "|---|---|",
        *(f"| {k} | {v} |" for k, v in stats.by_eff_effect.most_common()),
        "",
        "## Độ dài chunk (ký tự của `text`, chưa tính chuỗi ngữ cảnh)",
        "",
    ]
    summary = stats.length_summary
    if summary:
        lines += [
            "| min | trung vị | trung bình | p90 | max |",
            "|---|---|---|---|---|",
            f"| {summary['min']} | {summary['median']} | {summary['mean']} | {summary['p90']} | {summary['max']} |",
            "",
            "| Khoảng | Số chunk |",
            "|---|---|",
            *(f"| {label} | {n} |" for label, n in stats.length_histogram),
        ]
    else:
        lines.append("_Chưa có chunk nào._")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--processed-dir", type=Path, default=settings.data_dir / "processed")
    parser.add_argument("--raw-dir", type=Path, default=settings.raw_dir)
    parser.add_argument("--out", type=Path, default=Path("docs/notes/corpus-stats.md"))
    args = parser.parse_args(argv)

    if not (args.processed_dir / "parser_report.jsonl").exists():
        raise SystemExit(
            f"không thấy parser_report.jsonl trong {args.processed_dir}; chạy `make process`"
        )

    stats = collect(args.processed_dir, args.raw_dir if args.raw_dir.exists() else None)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(stats), encoding="utf-8")
    print(
        f"văn bản: {stats.documents}, Điều: {stats.articles}, chunk: {stats.chunks} -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
