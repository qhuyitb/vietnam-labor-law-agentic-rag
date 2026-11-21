"""Bảng đo tải gộp từ CSV của Locust (`make loadtest-report`)."""

from __future__ import annotations

from pathlib import Path

import pytest

from lawrag.eval.loadtest_report import main, read_stats, render

HEADER = (
    "Type,Name,Request Count,Failure Count,Median Response Time,Average Response Time,"
    "Min Response Time,Max Response Time,Average Content Size,Requests/s,Failures/s,"
    "50%,66%,75%,80%,90%,95%,98%,99%,99.9%,99.99%,100%"
)


def _write(path: Path, rows: list[str]) -> Path:
    path.write_text("\n".join([HEADER, *rows]) + "\n", encoding="utf-8")
    return path


def test_doc_dong_aggregated_va_so_user_tu_ten_file(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "20261125-invoke-u4_stats.csv",
        [
            "POST,/invoke,40,2,21000,23000,9000,61000,3000,0.2,0.01,21000,24000,26000,28000,35000,48000,55000,61000,61000,61000,61000",
            ",Aggregated,40,2,21000,23000,9000,61000,3000,0.2,0.01,21000,24000,26000,28000,35000,48000,55000,61000,61000,61000,61000",
        ],
    )
    s = read_stats(path)
    assert (s.label, s.users, s.requests, s.failures) == ("20261125-invoke", 4, 40, 2)
    assert (s.p50_ms, s.p95_ms, s.max_ms) == (21000, 48000, 61000)
    row = render([s]).splitlines()[-1]
    assert row == "| 20261125-invoke | 4 | 40 | 2 | 12.0 | 21.0 | 48.0 | 61.0 |"


def test_luot_chua_xong_request_nao_hien_gach_ngang(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "x-u1_stats.csv",
        [",Aggregated,0,0,0,0.0,0,0,0,0.0,0.0,N/A,N/A,N/A,N/A,N/A,N/A,N/A,N/A,N/A,N/A,N/A"],
    )
    assert render([read_stats(path)]).splitlines()[-1] == "| x | 1 | 0 | 0 | 0.0 | - | - | 0.0 |"


def test_ten_file_thieu_so_user_thi_bao_loi(tmp_path: Path) -> None:
    path = _write(tmp_path / "x_stats.csv", [])
    with pytest.raises(ValueError, match="-u<số user>"):
        read_stats(path)


def test_main_ghi_summary_xep_theo_so_user(tmp_path: Path) -> None:
    agg = ",Aggregated,10,0,1000,1000,500,2000,10,0.5,0.0,1000,1000,1000,1000,2000,2000,2000,2000,2000,2000,2000"
    _write(tmp_path / "a-u8_stats.csv", [agg])
    _write(tmp_path / "a-u2_stats.csv", [agg])
    assert main(["--dir", str(tmp_path)]) == 0
    rows = (tmp_path / "summary.md").read_text(encoding="utf-8").splitlines()[-2:]
    assert [r.split(" | ")[1] for r in rows] == ["2", "8"]


def test_main_khong_co_csv_thi_tra_1(tmp_path: Path) -> None:
    assert main(["--dir", str(tmp_path)]) == 1
