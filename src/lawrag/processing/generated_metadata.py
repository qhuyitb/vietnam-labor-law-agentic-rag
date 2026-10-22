"""Đọc và kiểm tra metadata do máy sinh cho các Điều đã phân tích.

Cache tách khỏi văn bản nguồn. Hash nguyên văn ngăn dùng lại metadata cũ khi Điều thay đổi.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def source_hash(text: str) -> str:
    """Tạo SHA-256 ổn định từ nguyên văn một Điều."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_generated_metadata(path: Path) -> dict[str, dict[str, Any]]:
    """Trả các dòng cache mới nhất theo article_id; báo số dòng nếu JSON bị lỗi."""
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
    """Trả metadata chỉ khi hash khớp và cả tiêu đề lẫn tóm tắt đều có nội dung."""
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
