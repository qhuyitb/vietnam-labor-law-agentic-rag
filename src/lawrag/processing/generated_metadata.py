"""Read and validate machine generated metadata for parsed Articles.

The cache is deliberately separate from raw source documents. Source hashes prevent generated
text from being reused after an Article changes upstream.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def source_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_generated_metadata(path: Path) -> dict[str, dict[str, Any]]:
    """Return latest cache rows keyed by article_id; malformed lines fail with line context."""
    rows: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return rows
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if row.get("article_id") and row.get("source_sha256"):
                    rows[str(row["article_id"])] = row
            except (json.JSONDecodeError, AttributeError) as exc:
                raise ValueError(
                    f"{path}:{line_number}: cache metadata không hợp lệ: {exc}"
                ) from exc
    return rows


def matching_metadata(
    rows: dict[str, dict[str, Any]], article_id: str, text: str
) -> dict[str, str] | None:
    row = rows.get(article_id)
    if not row or row.get("source_sha256") != source_hash(text):
        return None
    title, summary = row.get("generated_title"), row.get("generated_summary")
    if (
        not isinstance(title, str)
        or not title.strip()
        or not isinstance(summary, str)
        or not summary.strip()
    ):
        return None
    return {"generated_title": title.strip(), "generated_summary": summary.strip()}
