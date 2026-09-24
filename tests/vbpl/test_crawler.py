from __future__ import annotations

from tests.vbpl.fakes import FakeClient, doc_payload

from lawrag.storage.raw import RawStore
from lawrag.vbpl.crawler import crawl, manifest_row


def test_crawl_writes_files_manifest_and_is_resumable(tmp_path):
    client = FakeClient({"1": doc_payload("1", articles=4, status="HHL1P3"), "2": doc_payload("2")})
    store = RawStore(tmp_path / "raw")

    stats = crawl(client, store, ["1", "2", "404"], snapshot_date="2026-09-14", log=lambda *_: None)

    assert stats == {"fetched": 2, "skipped": 0, "gone": 1, "failed": 0, "empty_body": 0}
    assert (store.docs / "1.json").exists() and (store.history / "1.json").exists()
    rows = list(store.read_jsonl(store.manifest))
    assert [r["id"] for r in rows] == ["1", "2"]
    assert rows[0]["prov_article_count"] == 4
    assert rows[0]["effStatusCode"] == "HHL1P3" and rows[0]["effStatusEffect"] == "expired_partial"
    # Ba vân tay phải có mặt ngay từ snapshot đầu, nếu không thì delta không có mốc để so.
    assert all(rows[0][k] for k in ("content_hash", "meta_hash", "history_hash"))
    assert rows[0]["history_rows"] == 1
    assert rows[0]["content_hash"] != rows[1]["content_hash"]
    assert store.failed_ids() == {"404"}

    # second run: everything skipped, no new gateway calls
    before = len(client.calls)
    stats2 = crawl(
        client, store, ["1", "2", "404"], snapshot_date="2026-09-14", log=lambda *_: None
    )
    assert stats2["fetched"] == 0 and stats2["skipped"] == 3
    assert len(client.calls) == before


def test_crawl_counts_transient_failures_and_empty_bodies(tmp_path):
    empty = doc_payload("3")
    # khung HTML rỗng mà gateway trả cho văn bản chưa có toàn văn
    empty["documentContent"] = {
        "content": '<!DOCTYPE html>\n<html>\n<head>\n<meta charset="UTF-8">\n</head>\n'
        "<body>\n</body>\n</html>"
    }
    client = FakeClient({"3": empty, "4": doc_payload("4")})
    client.flaky.add("4")
    store = RawStore(tmp_path / "raw")
    stats = crawl(client, store, ["3", "4"], snapshot_date="2026-09-14", log=lambda *_: None)
    assert stats["fetched"] == 1 and stats["empty_body"] == 1 and stats["failed"] == 1
    assert store.failed_ids() == set()  # 5xx is transient, not recorded as permanent


def test_manifest_row_unknown_status_is_flagged():
    doc = doc_payload("9", status="ZZZ")
    assert manifest_row("9", doc, "2026-09-14")["effStatusEffect"] == "UNKNOWN_CODE"
