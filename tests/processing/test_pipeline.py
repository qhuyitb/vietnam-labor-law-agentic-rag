"""Test lệnh xử lý offline: đọc data/raw, ghi chunks.jsonl và báo cáo parser."""

from __future__ import annotations

import json
from pathlib import Path

from lawrag.processing.pipeline import main
from lawrag.storage.raw import RawStore

FIXTURES = Path(__file__).parent / "fixtures"


def seed_raw(tmp_path: Path) -> RawStore:
    store = RawStore(tmp_path / "raw")
    store.ensure()
    for doc_id, fixture in (("139264", "modern_law.html"), ("9999", "legacy_doc.html")):
        store.write_json(
            store.docs / f"{doc_id}.json",
            {
                "id": doc_id,
                "docNum": f"{doc_id}/2019/QH14",
                "title": "Văn bản thử",
                "effStatus": {"code": "CHL"},
                "documentContent": {"content": (FIXTURES / fixture).read_text(encoding="utf-8")},
            },
        )
    return store


def test_process_writes_chunks_and_reports(tmp_path, capsys):
    store = seed_raw(tmp_path)
    out = tmp_path / "processed"
    assert main(["--raw-dir", str(store.root), "--out-dir", str(out)]) == 0

    chunks = [
        json.loads(line) for line in (out / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert {c["doc_id"] for c in chunks} == {"139264", "9999"}
    assert chunks[0]["metadata"]["eff_status_code"] == "CHL"

    reports = {r["doc_id"]: r for r in RawStore.read_jsonl(out / "parser_report.jsonl")}
    assert reports["139264"]["articles"] == 3 and reports["139264"]["used_fallback"] is False
    assert reports["9999"]["used_fallback"] is True

    issues = (out / "parser_issues.txt").read_text(encoding="utf-8")
    assert "9999" in issues and "nhảy cóc" in issues  # Điều 1 -> Điều 3
    assert "dùng parser dự phòng (HTML cũ): 1" in capsys.readouterr().out


def test_process_can_limit_to_given_ids(tmp_path):
    store = seed_raw(tmp_path)
    out = tmp_path / "processed"
    main(["--raw-dir", str(store.root), "--out-dir", str(out), "--doc-ids", "139264"])
    chunks = [
        json.loads(line) for line in (out / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert {c["doc_id"] for c in chunks} == {"139264"}
