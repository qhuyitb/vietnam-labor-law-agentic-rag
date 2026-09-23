from __future__ import annotations

import pytest
from tests.vbpl.fakes import FakeClient

from lawrag.storage.raw import RawStore
from lawrag.vbpl.discover import discover, write_outputs
from lawrag.vbpl.vocab import UnknownCodeError


def item(i: str, name: str = "") -> dict:
    """Hàng xóm trong diagram: gateway trả tiêu đề ở trường `name`."""
    return {"id": i, "name": name or f"Văn bản {i}"}


LABOR = "Nghị định quy định chi tiết Bộ luật Lao động"
EMPTY = {"documentNamesBySource": {}, "documentNamesByType": {}}


def run(diagrams: dict, seeds: list[dict] | None = None, tmp_path=None, **kw):
    client = FakeClient({}, diagrams)
    store = RawStore(tmp_path / "raw")
    seeds = seeds or [{"doc_id": "LAW", "role": "seed", "title": "Bộ luật Lao động"}]
    logs: list[str] = []
    result = discover(client, store, seeds, log=logs.append, **kw)
    return result, client, store, logs


def test_expands_relevant_neighbours_through_every_relation(tmp_path):
    diagrams = {
        # Luật gốc: hướng dẫn (9), căn cứ (3), dẫn chiếu chiều ra (4) đều mở rộng nếu tiêu đề lao động
        "LAW": {
            "documentNamesBySource": {
                "9": [item("ND1", LABOR)],
                "3": [item("X1", "Luật Hàng hải")],
            },
            "documentNamesByType": {"4": [item("ND2", "Nghị định về tiền lương")]},
        },
        # Nghị định: thông tư hướng dẫn nghị định (9 ở tầng dưới) cũng được lấy
        "ND1": {
            "documentNamesBySource": {
                "9": [item("TT1", "Thông tư hướng dẫn về an toàn, vệ sinh lao động")]
            },
            "documentNamesByType": {},
        },
        "ND2": EMPTY,
        "TT1": EMPTY,
    }
    result, *_ = run(diagrams, tmp_path=tmp_path)
    assert set(result.docs) == {"LAW", "ND1", "ND2", "TT1"}
    assert result.docs["TT1"]["depth"] == 2 and result.docs["TT1"]["via_code"] == 9
    assert result.docs["TT1"]["title"].startswith("Thông tư")
    # Cạnh không mở rộng qua vẫn được ghi lại
    assert any(e["code"] == 3 and e["source"] == "X1" for e in result.edges)


def test_amending_law_is_a_leaf_not_a_gateway(tmp_path):
    diagrams = {
        "LAW": {
            "documentNamesBySource": {"10": [item("LDN", "Luật Doanh nghiệp")]},
            "documentNamesByType": {},
        },
        # Luật Doanh nghiệp sửa luật gốc: được tải, nhưng không kéo theo các luật nó dẫn tới
        "LDN": {
            "documentNamesBySource": {},
            "documentNamesByType": {"12": [item("OLD", "Luật Doanh nghiệp 2014")]},
        },
    }
    result, *_ = run(diagrams, tmp_path=tmp_path)
    assert set(result.docs) == {"LAW", "LDN"}
    assert result.docs["LDN"]["expand"] is False and result.docs["LAW"]["expand"] is True


def test_local_consolidated_and_unrelated_neighbours_are_not_fetched(tmp_path):
    diagrams = {
        "LAW": {
            "documentNamesBySource": {
                "9": [
                    item("NQ", "Nghị quyết số 09/2022/NQ-HĐND về lệ phí giấy phép lao động"),
                    item("BTT", "Bộ luật Tố tụng dân sự"),
                ],
                "7": [item("HN", "Văn bản hợp nhất Bộ luật Lao động")],
            },
            "documentNamesByType": {},
        },
    }
    result, client, *_ = run(diagrams, tmp_path=tmp_path)
    assert set(result.docs) == {"LAW"}
    assert client.calls == [("diagram", "LAW")]


def test_listed_rows_are_starting_points_and_always_relevant(tmp_path):
    diagrams = {
        "LAW": {
            "documentNamesBySource": {"3": [item("G", "Tên không có từ khóa")]},
            "documentNamesByType": {},
        },
        "G": EMPTY,
        "ND": EMPTY,
    }
    seeds = [
        {"doc_id": "LAW", "role": "seed"},
        {"doc_id": "G", "role": "guidance"},
        {"doc_id": "ND", "role": "guidance"},
    ]
    result, *_ = run(diagrams, seeds, tmp_path=tmp_path)
    assert set(result.docs) == {"LAW", "G", "ND"}
    assert result.docs["ND"]["origin"] == "listed" and result.docs["LAW"]["origin"] == "seed"


def test_reaches_closure_and_reports_the_gap(tmp_path):
    chain = {
        "LAW": {"documentNamesBySource": {"9": [item("A", LABOR)]}, "documentNamesByType": {}},
        "A": {"documentNamesBySource": {"9": [item("B", LABOR)]}, "documentNamesByType": {}},
        "B": EMPTY,
    }
    result, _, store, logs = run(chain, tmp_path=tmp_path)
    assert set(result.docs) == {"LAW", "A", "B"}
    assert "relevant documents referenced but not discovered: 0" in logs

    # Chặn độ sâu thì khoảng hở hiện ra trong log, không bị giấu
    result, _, _, logs = run(chain, tmp_path=tmp_path, max_depth=1)
    assert set(result.docs) == {"LAW", "A"}
    assert "relevant documents referenced but not discovered: 1" in logs


def test_diagrams_are_cached_between_runs(tmp_path):
    diagrams = {
        "LAW": {"documentNamesBySource": {"9": [item("A", LABOR)]}, "documentNamesByType": {}},
        "A": EMPTY,
    }
    result, client, store, _ = run(diagrams, tmp_path=tmp_path)
    write_outputs(store, result)
    assert store.discovered.exists() and store.edges.exists()
    before = len(client.calls)
    discover(client, store, [{"doc_id": "LAW", "role": "seed"}], log=lambda *_: None)
    assert len(client.calls) == before


def test_discover_respects_the_breaker(tmp_path):
    diagrams = {
        "LAW": {
            "documentNamesBySource": {"9": [item("A", LABOR), item("B", LABOR)]},
            "documentNamesByType": {},
        },
        "A": EMPTY,
        "B": EMPTY,
    }
    result, _, _, logs = run(diagrams, tmp_path=tmp_path, max_docs=2)
    assert any("circuit breaker" in line for line in logs)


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
