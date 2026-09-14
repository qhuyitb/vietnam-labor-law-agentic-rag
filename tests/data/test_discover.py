from __future__ import annotations

import pytest
from tests.data.fakes import FakeClient

from lawrag.data.discover import discover, write_outputs
from lawrag.data.storage import RawStore
from lawrag.data.vocab import UnknownCodeError


def item(i: str, title: str = "") -> dict:
    return {"id": i, "title": title or f"Doc {i}"}


def test_discover_follows_guidance_only_from_seed_and_validity_everywhere(tmp_path):
    diagrams = {
        # Luật gốc: chiều vào mã 9 (hướng dẫn) -> D1; mã 10 (bị sửa đổi) -> L2; mã 3 bỏ qua
        "LAW": {
            "documentNamesBySource": {"9": [item("D1")], "10": [item("L2")], "3": [item("X1")]},
            "documentNamesByType": {},
        },
        # D1 là nghị định: KHÔNG đi theo mã 9 chiều vào; mã 12 chiều vào (bị thay thế) -> D1b;
        # mã 12 chiều ra (D1 thay thế nghị định cũ D0) -> D0
        "D1": {
            "documentNamesBySource": {"9": [item("C1")], "12": [item("D1b")]},
            "documentNamesByType": {"12": [item("D0")], "3": [item("X2")]},
        },
        "L2": {"documentNamesBySource": {}, "documentNamesByType": {}},
        "D1b": {"documentNamesBySource": {}, "documentNamesByType": {}},
        "D0": {"documentNamesBySource": {}, "documentNamesByType": {}},
    }
    client = FakeClient({}, diagrams)
    store = RawStore(tmp_path / "raw")
    seeds = [{"doc_id": "LAW", "role": "seed", "title": "Law", "doc_num": "1/2019/QH14"}]

    result = discover(client, store, seeds, max_depth=3, max_docs=100, log=lambda *_: None)

    assert set(result.docs) == {"LAW", "D1", "L2", "D1b", "D0"}
    assert "C1" not in result.docs and "X1" not in result.docs and "X2" not in result.docs
    assert result.docs["D1"]["via_code"] == 9 and result.docs["D1"]["from_id"] == "LAW"
    assert result.docs["D0"]["via_code"] == 12 and result.docs["D0"]["depth"] == 2
    # Cạnh trích dẫn mở vẫn được ghi lại, chỉ là không mở rộng qua
    assert any(e["code"] == 3 and e["source"] == "X1" for e in result.edges)
    # Diagram đã cache xuống đĩa, lần chạy sau dùng lại, không gọi gateway thêm
    write_outputs(store, result)
    assert store.discovered.exists() and store.edges.exists()
    before = len(client.calls)
    discover(client, store, seeds, max_depth=3, max_docs=100, log=lambda *_: None)
    assert len(client.calls) == before


def test_discover_respects_depth_and_breaker(tmp_path):
    diagrams = {
        "A": {"documentNamesBySource": {"10": [item("B")]}, "documentNamesByType": {}},
        "B": {"documentNamesBySource": {"10": [item("C")]}, "documentNamesByType": {}},
        "C": {"documentNamesBySource": {"10": [item("D")]}, "documentNamesByType": {}},
    }
    client = FakeClient({}, diagrams)
    store = RawStore(tmp_path / "raw")
    seeds = [{"doc_id": "A", "role": "seed"}]
    result = discover(client, store, seeds, max_depth=1, max_docs=100, log=lambda *_: None)
    assert set(result.docs) == {"A", "B"}


def test_unknown_reference_code_stops_the_run(tmp_path):
    diagrams = {"A": {"documentNamesBySource": {"13": [item("B")]}, "documentNamesByType": {}}}
    client = FakeClient({}, diagrams)
    store = RawStore(tmp_path / "raw")
    with pytest.raises(UnknownCodeError):
        discover(client, store, [{"doc_id": "A", "role": "seed"}], log=lambda *_: None)


def test_gone_document_is_recorded_not_fatal(tmp_path):
    client = FakeClient({}, {})  # no diagrams at all -> 4xx
    store = RawStore(tmp_path / "raw")
    result = discover(client, store, [{"doc_id": "A", "role": "seed"}], log=lambda *_: None)
    assert set(result.docs) == {"A"}
    assert store.failed_ids() == {"A"}
