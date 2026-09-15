"""Vân tay phải im lặng trước đổi vặt và lên tiếng trước đổi thật."""

from __future__ import annotations

from tests.vbpl.fakes import doc_payload

from lawrag.vbpl.crawler import manifest_row
from lawrag.vbpl.fingerprint import content_hash, history_hash, history_rows, meta_hash


def _history(*contents: str) -> dict:
    return {
        "id": "1",
        "history": [
            {"content": c, "createdDate": f"2026-0{i + 1}-01", "createdBy": "Job"}
            for i, c in enumerate(contents)
        ],
    }


def test_view_count_and_edit_stamps_do_not_change_any_hash():
    before = doc_payload("1")
    after = doc_payload("1")
    after.update(
        {
            "viewCount": 9999,
            "showViewCount": True,
            "updatedDate": "2026-09-15T10:00:00",
            "updatedBy": "Admin",
            "aiResults": {"x": 1},
            "hasAIProcessed": True,
            "reviewStatus": 2,
            "reviewed": True,
            "status": 7,
        }
    )
    assert content_hash(before) == content_hash(after)
    assert meta_hash(before) == meta_hash(after)


def test_whitespace_only_edit_does_not_change_content_hash():
    before = doc_payload("1")
    after = doc_payload("1")
    html = after["documentContent"]["content"]
    after["documentContent"]["content"] = html.replace("><", ">\n\n   <") + "   \n"
    assert content_hash(before) == content_hash(after)


def test_real_text_edit_changes_content_hash_only():
    before = doc_payload("1")
    after = doc_payload("1")
    after["documentContent"]["content"] = after["documentContent"]["content"].replace(
        "Điều 1. X", "Điều 1. Y"
    )
    assert content_hash(before) != content_hash(after)
    assert meta_hash(before) == meta_hash(after)


def test_eff_status_change_moves_meta_hash_but_not_content_hash():
    before = doc_payload("1", status="CHL")
    after = doc_payload("1", status="HHL")
    assert meta_hash(before) != meta_hash(after)
    assert content_hash(before) == content_hash(after)


def test_reference_order_from_source_does_not_change_meta_hash():
    before = doc_payload("1")
    after = doc_payload("1")
    before["references"] = [{"referenceType": 10, "id": "a"}, {"referenceType": 1, "id": "b"}]
    after["references"] = [{"referenceType": 1, "id": "b"}, {"referenceType": 10, "id": "a"}]
    assert meta_hash(before) == meta_hash(after)


def test_new_reference_changes_meta_hash():
    before = doc_payload("1", refs=1)
    after = doc_payload("1", refs=2)
    assert meta_hash(before) != meta_hash(after)


def test_self_expiry_shows_up_only_in_history_hash():
    """Cái bẫy của delta: hết hiệu lực theo ngày đã ghi sẵn không đụng tới nội dung hay metadata."""
    doc = doc_payload("1")
    before = manifest_row("1", doc, "2026-09-14", _history("DATE_BH"))
    after = manifest_row("1", doc, "2026-09-15", _history("DATE_BH", "DATE_HHL"))
    assert before["content_hash"] == after["content_hash"]
    assert before["meta_hash"] == after["meta_hash"]
    assert before["history_hash"] != after["history_hash"]
    assert after["history_rows"] == 2


def test_history_hash_tolerates_missing_payload():
    assert history_hash(None) == history_hash({})
    assert history_rows(None) == []
