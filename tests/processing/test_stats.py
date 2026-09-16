"""Thống kê kho từ các file đã sinh; không đọc raw, không cần mô hình."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from tests.processing.test_pipeline import seed_raw

from lawrag.processing.pipeline import main as process_main
from lawrag.processing.stats import collect, main, render


@pytest.fixture
def processed(tmp_path: Path) -> tuple[Path, Path]:
    store = seed_raw(tmp_path)
    out = tmp_path / "processed"
    process_main(["--raw-dir", str(store.root), "--out-dir", str(out)])
    return out, store.root


def test_dem_dung_van_ban_dieu_va_chunk(processed) -> None:
    out, raw = processed
    stats = collect(out, raw)
    assert stats.documents == 2
    assert stats.articles >= 3 and stats.clauses >= 1
    assert stats.chunks == len(stats.chunk_lengths) > 0
    assert stats.fallback_parser_docs == 1  # legacy_doc.html đi đường regex
    assert stats.by_eff_effect["in_force"] == 2


def test_thieu_file_dan_xuat_thi_bang_khong_khong_dung(processed) -> None:
    out, _ = processed
    stats = collect(out)  # không có relations/definitions vì chưa chạy knowledge
    assert stats.relations == 0 and stats.definitions == 0 and stats.consolidated == 0


def test_render_ra_markdown_co_du_bang(processed) -> None:
    out, raw = processed
    text = render(collect(out, raw), today=date(2026, 9, 16))
    assert text.startswith("# Thống kê kho dữ liệu")
    assert "| Văn bản | 2 |" in text
    assert "## Độ dài chunk" in text and "| ≥ 3000 |" in text
    assert "2026-09-16" in text


def test_cli_ghi_file_va_bao_khi_chua_process(processed, tmp_path: Path, capsys) -> None:
    out, raw = processed
    target = tmp_path / "notes" / "corpus-stats.md"
    assert main(["--processed-dir", str(out), "--raw-dir", str(raw), "--out", str(target)]) == 0
    assert target.exists() and "văn bản: 2" in capsys.readouterr().out

    with pytest.raises(SystemExit, match="make process"):
        main(["--processed-dir", str(tmp_path / "nothing"), "--out", str(target)])
