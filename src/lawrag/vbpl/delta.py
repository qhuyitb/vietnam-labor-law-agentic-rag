"""So sánh kho đã có với nguồn: văn bản nào mới, đổi, biến mất.

Lệnh này **không tải gì vào `data/raw`**. Nó chỉ đọc, so vân tay, in báo cáo và in sẵn lệnh cần
chạy. Quyết định crawl lại là của người làm, vì crawl lại kéo theo chạy lại parser, chunker và
embedding, không nên xảy ra như tác dụng phụ của một lệnh kiểm tra.

Hai chế độ:

- `--old <manifest cũ>`: so hai file manifest đã có, hoàn toàn offline. Dùng khi đã crawl sang
  một snapshot mới và muốn biết khác gì snapshot trước.
- mặc định (probe): đọc `manifest.jsonl` hiện có làm mốc, gọi lại gateway cho từng id, dựng
  manifest mới **trong bộ nhớ** rồi so. Dùng khi muốn biết nguồn đã đổi gì kể từ lần crawl trước
  mà chưa muốn tải lại.

Vì sao probe luôn gọi cả `/doc` lẫn `/history` cho mọi văn bản, kể cả văn bản đã hết hiệu lực:
một văn bản tự hết hiệu lực đúng ngày `effTo` đã ghi sẵn thì toàn văn và metadata đều không đổi,
chỉ có thêm một dòng lịch sử do job của nguồn sinh ra, nên bỏ `/history` là bỏ sót đúng loại thay
đổi mà lệnh này sinh ra để bắt. Chiều ngược lại cũng có thật: Bộ luật Lao động 45/2019 từng bị
ghi hết hiệu lực rồi được trả về còn hiệu lực ngày 2026-05-08, nên văn bản đã hết hiệu lực cũng
không được coi là bất biến.

Cách chạy:
    python -m lawrag.vbpl.delta                          # probe nguồn, cần mạng
    python -m lawrag.vbpl.delta --limit 20               # thử một lát cắt nhỏ trước
    python -m lawrag.vbpl.delta --old data/raw/manifest.2026-08-01.jsonl   # offline
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lawrag.config import get_settings
from lawrag.storage.raw import RawStore
from lawrag.vbpl.client import DocumentNotFoundError, GatewayClient, GatewayError
from lawrag.vbpl.crawler import manifest_row

JsonDict = dict[str, Any]

# Vân tay được so, theo thứ tự nặng dần về khối lượng việc phải làm lại khi nó đổi.
FINGERPRINTS = (
    ("content_hash", "nội dung"),
    ("meta_hash", "metadata"),
    ("history_hash", "lịch sử hiệu lực"),
)


@dataclass(frozen=True)
class Change:
    """Một khác biệt của một văn bản giữa hai lần chụp."""

    doc_id: str
    doc_num: str | None
    title: str | None
    changed: tuple[str, ...]  # nhãn tiếng Việt của các vân tay đã đổi

    @property
    def label(self) -> str:
        return ", ".join(self.changed)


@dataclass
class DeltaReport:
    new: list[Change] = field(default_factory=list)
    changed: list[Change] = field(default_factory=list)
    gone: list[Change] = field(default_factory=list)
    no_baseline: list[Change] = field(default_factory=list)
    unchanged: int = 0

    @property
    def needs_recrawl(self) -> list[str]:
        """Id cần tải lại: mọi văn bản mới hoặc đã đổi."""
        return [c.doc_id for c in self.new + self.changed]

    def counts(self) -> dict[str, int]:
        return {
            "new": len(self.new),
            "changed": len(self.changed),
            "gone": len(self.gone),
            "no_baseline": len(self.no_baseline),
            "unchanged": self.unchanged,
        }


def _index(rows: Iterable[JsonDict]) -> dict[str, JsonDict]:
    return {str(row["id"]): row for row in rows}


def _describe(row: JsonDict, changed: Iterable[str] = ()) -> Change:
    return Change(
        doc_id=str(row["id"]),
        doc_num=row.get("docNum"),
        title=row.get("title"),
        changed=tuple(changed),
    )


def latest_rows(rows: Iterable[JsonDict]) -> list[JsonDict]:
    """Mỗi id một dòng, lấy dòng cuối: manifest chỉ ghi thêm, mỗi lần tải lại (`crawl --refresh`,
    `make update-fetch`) thêm một dòng cho cùng id; probe trên dòng trùng là gọi gateway thừa."""
    return list(_index(rows).values())


def compare(old_rows: Iterable[JsonDict], new_rows: Iterable[JsonDict]) -> DeltaReport:
    """So hai manifest theo id. Hàm thuần, không gọi mạng, không đọc file."""
    old = _index(old_rows)
    new = _index(new_rows)
    report = DeltaReport()

    for doc_id, row in new.items():
        if doc_id not in old:
            report.new.append(_describe(row))
            continue
        before = old[doc_id]
        missing = [key for key, _ in FINGERPRINTS if not before.get(key)]
        if missing:
            # Manifest cũ crawl trước khi có vân tay. Không thể kết luận đổi hay không.
            report.no_baseline.append(_describe(row))
            continue
        changed = [name for key, name in FINGERPRINTS if before.get(key) != row.get(key)]
        if changed:
            report.changed.append(_describe(row, changed))
        else:
            report.unchanged += 1

    for doc_id, row in old.items():
        if doc_id not in new:
            report.gone.append(_describe(row, ("biến mất khỏi nguồn",)))

    return report


def probe(
    client: GatewayClient,
    baseline: list[JsonDict],
    *,
    snapshot_date: str,
    limit: int = 0,
    log=print,
) -> tuple[list[JsonDict], list[str]]:
    """Dựng manifest mới trong bộ nhớ từ gateway. Trả về (rows, id biến mất).

    Không ghi gì xuống đĩa. Id trả 4xx được coi là biến mất khỏi nguồn.
    """
    rows: list[JsonDict] = []
    gone: list[str] = []
    todo = baseline[:limit] if limit else baseline

    for i, before in enumerate(todo, start=1):
        doc_id = str(before["id"])
        try:
            doc = client.get_document(doc_id)
            history = client.get_history(doc_id)
        except DocumentNotFoundError:
            gone.append(doc_id)
            log(f"  [{doc_id}] không còn trên nguồn (4xx)")
            continue
        except GatewayError as exc:
            # Lỗi tạm thời: bỏ qua văn bản này, giữ nguyên mốc cũ, không kết luận gì về nó.
            log(f"  [{doc_id}] lỗi tạm thời, bỏ qua lần này: {exc}")
            rows.append(before)
            continue
        rows.append(manifest_row(doc_id, doc, snapshot_date, history))
        if i % 50 == 0:
            log(f"  đã dò {i}/{len(todo)}")

    return rows, gone


def format_report(report: DeltaReport, *, python_cmd: str = "python") -> str:
    """Báo cáo dạng text, kèm lệnh cần chạy. Không tự chạy lệnh nào."""
    lines: list[str] = []
    counts = report.counts()
    lines.append(
        "Delta: {new} mới, {changed} đổi, {gone} biến mất, {no_baseline} chưa có mốc so, "
        "{unchanged} không đổi".format(**counts)
    )

    for title, items in (
        ("Văn bản mới", report.new),
        ("Văn bản đã đổi", report.changed),
        ("Biến mất khỏi nguồn", report.gone),
        ("Chưa có vân tay trong manifest cũ", report.no_baseline),
    ):
        if not items:
            continue
        lines.append("")
        lines.append(f"## {title} ({len(items)})")
        for c in items:
            suffix = f" — {c.label}" if c.changed else ""
            lines.append(f"  {c.doc_id}\t{c.doc_num or '?'}\t{c.title or '?'}{suffix}")

    lines.append("")
    lines.append("## Lệnh cần chạy")
    if report.needs_recrawl:
        ids = " ".join(report.needs_recrawl)
        lines.append(f"  {python_cmd} -m lawrag.vbpl.crawler --refresh --ids {ids}")
        lines.append(f"  {python_cmd} -m lawrag.processing.pipeline")
        lines.append(f"  {python_cmd} -m lawrag.processing.knowledge")
    else:
        lines.append("  không có gì phải tải lại")
    if report.no_baseline:
        lines.append(
            "  manifest cũ thiếu vân tay: crawl lại một lượt để lập mốc, lần delta sau mới so được"
        )
    if report.gone:
        lines.append(
            "  văn bản biến mất: kiểm tra tay trên vbpl.vn trước khi bỏ khỏi kho, "
            "raw cũ vẫn giữ nguyên"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--raw-dir", type=Path, default=settings.raw_dir)
    parser.add_argument(
        "--old", type=Path, help="manifest cũ để so offline; bỏ trống thì dò nguồn qua gateway"
    )
    parser.add_argument("--limit", type=int, default=0, help="chỉ dò N văn bản đầu, để thử")
    parser.add_argument("--out", type=Path, help="ghi báo cáo ra file, mặc định chỉ in ra màn hình")
    args = parser.parse_args(argv)

    store = RawStore(args.raw_dir)
    current = latest_rows(store.read_jsonl(store.manifest))
    if not current:
        raise SystemExit(f"{store.manifest} trống; chạy python -m lawrag.vbpl.crawler trước")

    if args.old:
        old_rows = list(store.read_jsonl(args.old))
        if not old_rows:
            raise SystemExit(f"{args.old} trống, không có gì để so")
        report = compare(old_rows, current)
    else:
        probed, _gone = probe(
            GatewayClient(), current, snapshot_date=settings.snapshot_date, limit=args.limit
        )
        # Chỉ so phần đã dò: văn bản ngoài --limit chưa được kiểm, không được báo là biến mất.
        baseline = current[: args.limit] if args.limit else current
        report = compare(baseline, probed)

    text = format_report(report, python_cmd=sys.executable)
    print(text)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
        print(f"\nĐã ghi {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
