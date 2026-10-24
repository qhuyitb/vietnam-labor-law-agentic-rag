"""Thống kê kho dữ liệu: văn bản, Điều, chunk, độ dài, metadata máy sinh và hiệu lực.

Đọc `data/processed/chunks.jsonl` (kho đã xử lý), `data/processed/scope.jsonl` và danh sách file
trong `data/raw/docs` (để đếm văn bản đã tải), rồi ghi bảng vào `docs/notes/corpus-stats.md`. Chỉ
đọc, không gọi mạng, không ghi vào `data/`. Kết quả tất định: cùng dữ liệu vào thì file ra giống hệt.

Token chỉ là ước lượng 3 ký tự một token (cùng quy ước với `agent.deps.approx_tokens`; không
import từ `agent/` vì `processing/` không phụ thuộc vào nó). Con số đủ để biết chunk dài cỡ nào,
không dùng để cắt hay tính ngân sách.

Cách chạy:
    make corpus-stats
    python -m lawrag.processing.stats --out docs/notes/corpus-stats.md
"""

from __future__ import annotations

import argparse
import hashlib
import math
import sys
from collections import Counter
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Any

from lawrag.config import get_settings
from lawrag.schemas import Chunk
from lawrag.storage.raw import RawStore

CHARS_PER_TOKEN = 3
UNKNOWN = "(không rõ)"
# Văn bản có toàn văn luôn dài hơn nhiều: trong kho thật, văn bản có chunk ngắn nhất 471 ký tự chữ,
# còn văn bản không có chunk dài nhất 94 (chỉ là khung HTML rỗng, toàn văn nằm trong file đính kèm).
MIN_FULLTEXT_CHARS = 200
REASON_NO_FULLTEXT = "nguồn không có toàn văn"
REASON_PARSER = "parser không tách được"
LEVEL_NAMES = {"article": "Điều", "clause": "Khoản", "appendix": "phụ lục"}


def approx_tokens(text: str) -> int:
    """Ước lượng thô số token của một đoạn tiếng Việt."""
    return max(1, len(text) // CHARS_PER_TOKEN)


def percentile(values: list[int], pct: int) -> int:
    """Phân vị kiểu nearest-rank (pct trong 0..100); danh sách rỗng trả 0."""
    if not values:
        return 0
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100 * len(ordered)))
    return ordered[rank - 1]


def length_summary(values: list[int]) -> dict[str, int]:
    """Nhỏ nhất, trung vị, p90, p99 và lớn nhất của một danh sách độ dài."""
    return {
        "min": min(values) if values else 0,
        "median": percentile(values, 50),
        "p90": percentile(values, 90),
        "p99": percentile(values, 99),
        "max": max(values) if values else 0,
    }


def decade_label(issue_date: date | None) -> str:
    """Thập kỷ ban hành, ví dụ `1990–1999`; không có ngày ban hành thì `(không rõ)`."""
    if issue_date is None:
        return UNKNOWN
    start = issue_date.year // 10 * 10
    return f"{start}–{start + 9}"


def missing_reason(info: dict[str, Any] | None) -> str:
    """Vì sao văn bản được giữ mà không ra chunk: nguồn không có toàn văn hay parser bỏ sót."""
    chars = (info or {}).get("text_chars")
    if chars is None:
        return UNKNOWN
    return REASON_NO_FULLTEXT if chars < MIN_FULLTEXT_CHARS else REASON_PARSER


def collect(
    chunks: Iterable[Chunk],
    *,
    raw_docs: int,
    scope_rows: list[dict[str, Any]],
    doc_info: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Gom mọi số liệu thành một dict thuần (đưa thẳng vào JSON được).

    `doc_info` (doc_id -> `doc_num`, `year`, `effect`, `text_chars`, `attachment`) chỉ dùng để mô tả
    các văn bản được giữ mà không có chunk."""
    docs: dict[str, Chunk] = {}
    levels: Counter[str] = Counter()
    articles: set[tuple[str, str]] = set()
    articles_generated: set[tuple[str, str]] = set()
    text_chars: list[int] = []
    embedding_chars: list[int] = []
    text_tokens: list[int] = []
    embedding_tokens: list[int] = []
    chunk_effect: Counter[str] = Counter()
    article_effect: Counter[str] = Counter()
    generated = conflicts = superseded = total = 0

    for chunk in chunks:
        total += 1
        meta = chunk.metadata
        docs.setdefault(chunk.doc_id, chunk)
        levels[chunk.level] += 1
        article_key = (chunk.doc_id, meta.article_number or "")
        if chunk.level != "appendix" and meta.article_number:
            articles.add(article_key)
            if meta.generated_title:
                articles_generated.add(article_key)
        generated += bool(meta.generated_title)
        embedding_text = chunk.embedding_text
        text_chars.append(len(chunk.text))
        embedding_chars.append(len(embedding_text))
        text_tokens.append(approx_tokens(chunk.text))
        embedding_tokens.append(approx_tokens(embedding_text))
        chunk_effect[meta.eff_effect or UNKNOWN] += 1
        article_effect[meta.article_eff_effect or "theo văn bản"] += 1
        conflicts += meta.validity_conflict
        superseded += bool(meta.superseded_by_doc_id)

    doc_types = Counter(c.metadata.doc_type or UNKNOWN for c in docs.values())
    doc_decades = Counter(decade_label(c.metadata.issue_date) for c in docs.values())
    doc_effect = Counter(c.metadata.eff_effect or UNKNOWN for c in docs.values())
    dropped_rules = Counter(
        str(row.get("rule") or UNKNOWN) for row in scope_rows if not row.get("keep")
    )
    snapshots = sorted(
        {str(c.metadata.snapshot_date) for c in docs.values() if c.metadata.snapshot_date}
    )
    kept_ids = {str(row["doc_id"]) for row in scope_rows if row.get("keep")}
    kept = len(kept_ids)
    doc_info = doc_info or {}
    without_chunks = [
        {
            "doc_id": doc_id,
            **doc_info.get(doc_id, {}),
            "reason": missing_reason(doc_info.get(doc_id)),
        }
        for doc_id in sorted(kept_ids - set(docs))
    ]
    return {
        "snapshot_dates": snapshots,
        "funnel": {
            "raw_files": raw_docs,
            "scope_decided": len(scope_rows),
            "scope_kept": kept,
            "docs_with_chunks": len(docs),
            "kept_without_chunks": len(without_chunks),
        },
        "without_chunks": without_chunks,
        "scope_dropped_by_rule": dict(dropped_rules.most_common()),
        "docs_by_type": dict(doc_types.most_common()),
        "docs_by_decade": dict(sorted(doc_decades.items())),
        "chunks": {"total": total, "by_level": dict(levels), "articles": len(articles)},
        "length": {
            "text_chars": length_summary(text_chars),
            "text_tokens": length_summary(text_tokens),
            "embedding_chars": length_summary(embedding_chars),
            "embedding_tokens": length_summary(embedding_tokens),
        },
        "generated_title": {
            "chunks": generated,
            "chunks_total": total,
            "articles": len(articles_generated),
            "articles_total": len(articles),
        },
        "validity": {
            "docs_by_effect": dict(doc_effect.most_common()),
            "chunks_by_effect": dict(chunk_effect.most_common()),
            "chunks_by_article_effect": dict(article_effect.most_common()),
            "chunks_with_conflict": conflicts,
            "chunks_superseded": superseded,
        },
    }


def _int(value: int) -> str:
    """Số nguyên kiểu Việt: 32731 thành 32.731."""
    return f"{value:,}".replace(",", ".")


def _pct(part: int, whole: int) -> str:
    return "—" if not whole else f"{100 * part / whole:.1f}%".replace(".", ",")


def _count_table(title_col: str, counts: dict[str, int], total: int) -> list[str]:
    lines = [f"| {title_col} | Số lượng | Tỷ lệ |", "|---|---:|---:|"]
    lines += [f"| {name} | {_int(n)} | {_pct(n, total)} |" for name, n in counts.items()]
    return lines


def _without_chunks_section(stats: dict[str, Any]) -> list[str]:
    rows = stats["without_chunks"]
    if not rows:
        return []
    reasons = Counter(row["reason"] for row in rows)
    lines = [
        "Văn bản giữ lại mà không có chunk, theo lý do (đo bằng số ký tự chữ của `documentContent`, "
        f"ngưỡng {MIN_FULLTEXT_CHARS}):",
        "",
    ]
    lines += _count_table("Lý do", dict(reasons.most_common()), len(rows)) + [""]
    if REASON_NO_FULLTEXT in reasons:
        lines += [
            f'"{REASON_NO_FULLTEXT}": nguồn chỉ đăng khung HTML rỗng; toàn văn, nếu có, '
            "nằm trong file đính kèm nên pipeline không có chữ để tách (không phải lỗi parser).",
            "",
        ]
    lines += [
        "| Số hiệu | Năm | Hiệu lực | Số ký tự chữ | File đính kèm | Lý do |",
        "|---|---:|---|---:|---|---|",
    ]
    for row in sorted(rows, key=lambda r: (str(r.get("year") or ""), str(r.get("doc_num") or ""))):
        attachment = row.get("attachment") or "không"
        lines.append(
            f"| {row.get('doc_num') or row['doc_id']} | {row.get('year') or '—'} "
            f"| {row.get('effect') or UNKNOWN} | {_int(row.get('text_chars') or 0)} "
            f"| {attachment} | {row['reason']} |"
        )
    return lines + [""]


def render_markdown(stats: dict[str, Any]) -> str:
    """Bảng Markdown của `docs/notes/corpus-stats.md`."""
    funnel, chunks, length = stats["funnel"], stats["chunks"], stats["length"]
    docs = funnel["docs_with_chunks"]
    snapshot = ", ".join(stats["snapshot_dates"]) or UNKNOWN
    lines = [
        "# Thống kê kho dữ liệu",
        "",
        "Sinh bởi `make corpus-stats` từ `data/processed/chunks.jsonl`, `data/processed/scope.jsonl` và "
        f"`data/raw/docs`. Snapshot: {snapshot}. Không sửa tay: chạy lại lệnh sau mỗi lần `make process`.",
        "",
        f"Phiên bản dữ liệu: `chunks.jsonl` sha256 `{stats.get('chunks_sha256') or UNKNOWN}`, "
        f"index `{stats.get('index_tag') or UNKNOWN}`.",
        "",
        "## Phễu văn bản",
        "",
        "| Bước | Số văn bản |",
        "|---|---:|",
        f"| Đã tải về (`data/raw/docs`) | {_int(funnel['raw_files'])} |",
        f"| Có quyết định phạm vi (`scope.jsonl`) | {_int(funnel['scope_decided'])} |",
        f"| Giữ lại theo phạm vi | {_int(funnel['scope_kept'])} |",
        f"| **Có chunk trong kho** | **{_int(docs)}** |",
        f"| Giữ lại nhưng không có chunk | {_int(funnel['kept_without_chunks'])} |",
        "",
    ]
    lines += _without_chunks_section(stats)
    if stats["scope_dropped_by_rule"]:
        lines += ["Văn bản bị loại theo luật phạm vi:", ""]
        dropped = funnel["scope_decided"] - funnel["scope_kept"]
        lines += _count_table("Luật", stats["scope_dropped_by_rule"], dropped) + [""]
    lines += ["## Văn bản theo loại", ""]
    lines += _count_table("Loại", stats["docs_by_type"], docs) + [
        "",
        "## Văn bản theo thập kỷ ban hành",
        "",
    ]
    lines += _count_table("Thập kỷ", stats["docs_by_decade"], docs) + [""]
    total = chunks["total"]
    lines += [
        "## Điều và chunk",
        "",
        f"- Số Điều (khác nhau theo văn bản và số Điều, không tính phụ lục): **{_int(chunks['articles'])}**",
        f"- Số chunk: **{_int(total)}**",
        "",
    ]
    by_level = {LEVEL_NAMES.get(k, k): v for k, v in chunks["by_level"].items()}
    lines += _count_table("Cấp chunk", by_level, total) + [""]
    lines += [
        "## Độ dài chunk",
        "",
        "`text` là nguyên văn; `embedding_text` là chuỗi thật sự đem đi embedding (ngữ cảnh + nguyên văn). "
        f"Token là ước lượng {CHARS_PER_TOKEN} ký tự một token.",
        "",
        "| Đại lượng | Nhỏ nhất | Trung vị | p90 | p99 | Lớn nhất |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for key, name in (
        ("text_chars", "`text`, ký tự"),
        ("text_tokens", "`text`, token ước lượng"),
        ("embedding_chars", "`embedding_text`, ký tự"),
        ("embedding_tokens", "`embedding_text`, token ước lượng"),
    ):
        s = length[key]
        values = " | ".join(_int(s[k]) for k in ("min", "median", "p90", "p99", "max"))
        lines.append(f"| {name} | {values} |")
    gen = stats["generated_title"]
    lines += [
        "",
        "## Tiêu đề do máy sinh",
        "",
        "Chỉ cho Điều mà parser báo không có tiêu đề; dùng cho embedding, không dùng làm trích dẫn.",
        "",
        "| Đối tượng | Có `generated_title` | Tổng | Tỷ lệ |",
        "|---|---:|---:|---:|",
        f"| Chunk | {_int(gen['chunks'])} | {_int(gen['chunks_total'])} | {_pct(gen['chunks'], gen['chunks_total'])} |",
        f"| Điều | {_int(gen['articles'])} | {_int(gen['articles_total'])} | {_pct(gen['articles'], gen['articles_total'])} |",
        "",
        "## Hiệu lực",
        "",
        "Văn bản theo `eff_effect` cấp văn bản:",
        "",
    ]
    validity = stats["validity"]
    lines += _count_table("Hiệu lực", validity["docs_by_effect"], docs) + [
        "",
        "Chunk theo `eff_effect`:",
        "",
    ]
    lines += _count_table("Hiệu lực", validity["chunks_by_effect"], total) + [
        "",
        'Chunk theo hiệu lực cấp Điều (`article_eff_effect`; "theo văn bản" là không có hiệu lực riêng):',
        "",
    ]
    lines += _count_table("Cấp Điều", validity["chunks_by_article_effect"], total) + [
        "",
        f"- Chunk có cờ mâu thuẫn hiệu lực (`validity_conflict`): {_int(validity['chunks_with_conflict'])} "
        f"({_pct(validity['chunks_with_conflict'], total)}); nguồn có lỗi hiệu lực, xem `validity_conflicts.txt`.",
        f"- Chunk thuộc văn bản đã bị thay thế (`superseded_by_doc_id`): {_int(validity['chunks_superseded'])} "
        f"({_pct(validity['chunks_superseded'], total)}).",
    ]
    return "\n".join(lines) + "\n"


def _doc_info(store: RawStore, doc_ids: set[str]) -> dict[str, dict[str, Any]]:
    """Mô tả từ manifest và file thô, chỉ cho `doc_ids` (đọc file thô của các văn bản này thôi)."""
    if not store.manifest.is_file():
        return {}
    info: dict[str, dict[str, Any]] = {}
    for row in RawStore.read_jsonl(store.manifest):
        doc_id = str(row.get("id"))
        if doc_id not in doc_ids:
            continue
        doc = RawStore.read_json(store.docs / f"{doc_id}.json") or {}
        attachment = doc.get("documentContentFileName") or doc.get("documentContentFileDocName")
        info[doc_id] = {
            "doc_num": row.get("docNum"),
            "year": str(row.get("issueDate") or "")[:4] or None,
            "effect": row.get("effStatusEffect"),
            "text_chars": row.get("text_chars"),
            "attachment": attachment,
        }
    return info


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    processed = settings.data_dir / "processed"
    parser.add_argument("--chunks", type=Path, default=processed / "chunks.jsonl")
    parser.add_argument("--scope", type=Path, default=processed / "scope.jsonl")
    parser.add_argument("--raw-dir", type=Path, default=settings.raw_dir)
    parser.add_argument("--out", type=Path, default=Path("docs/notes/corpus-stats.md"))
    parser.add_argument(
        "--index-tag", default="", help="tag index Qdrant đang dùng, ví dụ index-2026-10-01-v8"
    )
    args = parser.parse_args(argv)

    if not args.chunks.is_file():
        raise SystemExit(f"không thấy {args.chunks}; chạy make process trước")
    store = RawStore(args.raw_dir)
    raw_docs = sum(1 for _ in store.docs.glob("*.json")) if store.docs.is_dir() else 0
    chunks = (Chunk.model_validate(row) for row in RawStore.read_jsonl(args.chunks))
    scope_rows = list(RawStore.read_jsonl(args.scope))
    kept_ids = {str(row["doc_id"]) for row in scope_rows if row.get("keep")}
    stats = collect(
        chunks, raw_docs=raw_docs, scope_rows=scope_rows, doc_info=_doc_info(store, kept_ids)
    )
    stats["chunks_sha256"] = hashlib.sha256(args.chunks.read_bytes()).hexdigest()[:12]
    stats["index_tag"] = args.index_tag
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_markdown(stats), encoding="utf-8")
    funnel = stats["funnel"]
    print(
        f"{funnel['docs_with_chunks']} văn bản, {stats['chunks']['articles']} Điều, "
        f"{stats['chunks']['total']} chunk -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
