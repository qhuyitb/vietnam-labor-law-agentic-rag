"""Delta phải phân loại đúng và tuyệt đối không tải gì xuống data/raw."""

from __future__ import annotations

from tests.vbpl.fakes import FakeClient, doc_payload, history_payload

from lawrag.storage.raw import RawStore
from lawrag.vbpl.crawler import manifest_row
from lawrag.vbpl.delta import compare, format_report, latest_rows, probe

SNAP = "2026-09-15"


def row(doc_id: str, **kwargs) -> dict:
    """Dòng manifest như crawler sinh ra, dựng từ đúng payload mà FakeClient sẽ trả lại."""
    return manifest_row(doc_id, doc_payload(doc_id, **kwargs), SNAP, history_payload(doc_id))


def test_compare_sorts_documents_into_new_changed_gone_and_unchanged():
    old = [row("1"), row("2"), row("3")]
    changed = row("2")
    changed["content_hash"] = "khac"
    new = [row("1"), changed, row("4")]

    report = compare(old, new)

    assert [c.doc_id for c in report.new] == ["4"]
    assert [c.doc_id for c in report.changed] == ["2"]
    assert [c.doc_id for c in report.gone] == ["3"]
    assert report.unchanged == 1
    assert report.needs_recrawl == ["4", "2"]


def test_compare_names_which_fingerprint_moved():
    old = [row("1")]
    new_row = row("1")
    new_row["meta_hash"] = "khac"
    new_row["history_hash"] = "khac"

    report = compare(old, [new_row])

    assert report.changed[0].changed == ("metadata", "lịch sử hiệu lực")


def test_manifest_without_fingerprints_is_reported_as_missing_baseline():
    old_row = row("1")
    for key in ("content_hash", "meta_hash", "history_hash"):
        del old_row[key]

    report = compare([old_row], [row("1")])

    assert [c.doc_id for c in report.no_baseline] == ["1"]
    assert report.changed == [] and report.unchanged == 0


def test_report_prints_commands_and_never_claims_to_have_downloaded():
    old = [row("1"), row("2")]
    new = [row("1"), row("3")]
    text = format_report(compare(old, new), python_cmd="py")

    assert "--refresh --ids 3" in text
    assert "py -m lawrag.processing.pipeline" in text
    assert "2" in text  # văn bản biến mất được liệt kê
    assert "không có gì phải tải lại" not in text


def test_report_says_nothing_to_do_when_store_matches_source():
    text = format_report(compare([row("1")], [row("1")]))
    assert "không có gì phải tải lại" in text


def test_probe_reads_the_gateway_without_writing_anything(tmp_path):
    store = RawStore(tmp_path / "raw")
    store.ensure()
    baseline = [row("1"), row("2")]
    # Nguồn đã sửa nội dung văn bản 1, còn văn bản 2 thì biến mất.
    edited = doc_payload("1")
    edited["documentContent"]["content"] = "<p class='prov-article'><b>Điều 1. Đã sửa</b></p>"
    client = FakeClient({"1": edited})

    probed, gone = probe(client, baseline, snapshot_date=SNAP, log=lambda *_: None)
    report = compare(baseline, probed)

    assert gone == ["2"]
    assert [c.doc_id for c in report.changed] == ["1"]
    assert report.changed[0].changed == ("nội dung",)
    assert [c.doc_id for c in report.gone] == ["2"]
    assert list(store.docs.iterdir()) == []
    assert not store.manifest.exists()


def test_probe_always_asks_for_history_even_when_nothing_else_moved():
    """Cái bẫy: tự hết hiệu lực không đổi nội dung, chỉ thấy được qua /history."""
    baseline = [row("1")]
    client = FakeClient(
        {"1": doc_payload("1")},
        histories={"1": history_payload("1", "DATE_BH", "DATE_HHL")},
    )

    probed, _ = probe(client, baseline, snapshot_date=SNAP, log=lambda *_: None)
    report = compare(baseline, probed)

    assert ("history", "1") in client.calls
    assert report.changed[0].changed == ("lịch sử hiệu lực",)


def test_probe_keeps_the_old_row_when_the_gateway_hiccups():
    baseline = [row("1")]
    client = FakeClient({"1": doc_payload("1")})
    client.flaky.add("1")

    probed, gone = probe(client, baseline, snapshot_date=SNAP, log=lambda *_: None)

    assert gone == []
    assert compare(baseline, probed).unchanged == 1


def test_probe_limit_does_not_mark_unvisited_documents_as_gone():
    baseline = [row("1"), row("2")]
    client = FakeClient({"1": doc_payload("1"), "2": doc_payload("2")})

    probed, _ = probe(client, baseline, snapshot_date=SNAP, limit=1, log=lambda *_: None)
    report = compare(baseline[:1], probed)

    assert report.gone == []
    assert report.unchanged == 1


def test_latest_rows_keeps_one_row_per_id_the_last_one():
    rows = [{"id": "1", "v": 1}, {"id": "2", "v": 1}, {"id": "1", "v": 2}]
    assert latest_rows(rows) == [{"id": "1", "v": 2}, {"id": "2", "v": 1}]
