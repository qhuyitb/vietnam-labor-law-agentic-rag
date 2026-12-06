"""Test chế độ cập nhật tăng dần: lật danh mục theo publicDate, tìm văn bản bị tác động, tải lại."""

from __future__ import annotations

import pytest
from tests.vbpl.fakes import FakeClient, doc_payload

from lawrag.storage.raw import RawStore
from lawrag.vbpl.coverage import catalog_dir, catalog_seeds
from lawrag.vbpl.updates import (
    checkpoint,
    list_since,
    main,
    plan_update,
    seen,
    updates_dir,
)
from lawrag.vbpl.vocab import UnknownCodeError

QUIET = {"log": lambda *_: None}


def item(
    i: str,
    title: str,
    public: str,
    *,
    agency: str = "Chính phủ",
    group: str = "VBQPPL",
) -> dict:
    return {
        "id": i,
        "docNum": f"{i}/2026/NĐ-CP",
        "title": title,
        "agencyName": agency,
        "docType": {"name": "Nghị định", "parentCode": group},
        "effStatus": {"code": "CHL"},
        "issueDate": "2026-10-01T00:00:00",
        "publicDate": public,
    }


def diagram(out: dict[int, list[str]]) -> dict:
    """Diagram giả: chỉ chiều ra (documentNamesByType), mã -> id đích."""
    return {
        "documentNamesByType": {
            str(code): [{"id": t, "name": f"Doc {t}"} for t in targets]
            for code, targets in out.items()
        },
        "documentNamesBySource": {},
    }


# A, B có trong kho. N1 là văn bản lao động mới sửa A (mã 10), N2 là nghị định ngoài lĩnh vực
# lấy B làm căn cứ (mã 3), L1 là văn bản địa phương, A được đăng lại, OLD đăng trước mốc.
WINDOW = [
    item("N1", "Nghị định sửa đổi Nghị định về tiền lương", "2026-11-20T10:00:00.5"),
    item("N2", "Nghị định về quản lý khu công nghiệp", "2026-11-10T09:00:00"),
    item("L1", "Quyết định về hỗ trợ người lao động", "2026-11-05T00:00:00", agency="UBND Tỉnh X"),
    item("A", "Nghị định về tiền lương", "2026-10-15T00:00:00"),
    item("OLD", "Nghị định về bảo hiểm xã hội", "2026-09-01T00:00:00"),
]


def make_store(tmp_path, *, with_catalog: bool = True) -> RawStore:
    store = RawStore(tmp_path / "raw")
    store.ensure()
    store.write_jsonl(store.manifest, [{"id": "A"}, {"id": "B"}])
    store.write_jsonl(store.discovered, [{"id": "A"}, {"id": "B"}])
    if with_catalog:
        page = [item("A", "Nghị định về tiền lương", "2026-09-27T00:00:00")]
        store.write_json(
            catalog_dir(store) / "page-0001.json", {"page": 1, "total": 1, "items": page}
        )
    return store


def make_client() -> FakeClient:
    client = FakeClient(
        {"A": doc_payload("A"), "B": doc_payload("B")},
        diagrams={
            "N1": diagram({10: ["A"], 3: ["X"]}),
            "N2": diagram({3: ["B"], 7: ["A"]}),
            "A": diagram({}),
            "B": diagram({}),
        },
    )
    client.catalog = list(WINDOW)
    return client


def run(store: RawStore, client: FakeClient, *args: str) -> int:
    return main(["--raw-dir", str(store.root), "--max-pages", "5", *args], client=client)


def calls(client: FakeClient, kind: str) -> list[str]:
    return [doc_id for k, doc_id in client.calls if k == kind]


def test_lists_back_to_checkpoint_by_public_date():
    client = make_client()
    got = list_since(client, "2026-10-01", max_pages=5, page_size=2, **QUIET)
    assert [i["id"] for i in got] == ["N1", "N2", "L1", "A"]
    assert calls(client, "list") == ["1", "2", "3"]  # trang 3 có OLD trước mốc thì dừng


def test_stops_at_max_pages():
    client = make_client()
    with pytest.raises(SystemExit, match="full_check"):
        list_since(client, "2026-01-01", max_pages=2, page_size=2, **QUIET)


def test_plan_finds_new_candidates_republished_and_affected():
    client = make_client()
    items = list_since(client, "2026-10-01", max_pages=5, **QUIET)
    plan = plan_update(client, items, corpus={"A", "B"}, skip=set(), **QUIET)
    assert plan.new_candidates == ["N1"]
    assert plan.republished == ["A"]
    assert plan.affected == {"A": {10}, "B": {3}}  # mã 7 (hợp nhất) bỏ qua, X ngoài kho bỏ qua
    assert plan.refresh_docs == {"A"}  # B chỉ bị lấy làm căn cứ: không đổi hiệu lực
    assert plan.refresh_diagrams == {"A", "B"}
    assert "L1" not in calls(client, "diagram")


def test_republished_corpus_document_is_refreshed_even_if_not_normative():
    client = make_client()
    client.catalog = [item("B", "Công văn về tiền lương", "2026-11-01T00:00:00", group="")]
    items = list_since(client, "2026-10-01", max_pages=5, **QUIET)
    plan = plan_update(client, items, corpus={"A", "B"}, skip=set(), **QUIET)
    assert plan.republished == ["B"]


def test_unknown_reference_code_stops():
    client = make_client()
    client.diagrams["N1"] = diagram({99: ["A"]})
    items = list_since(client, "2026-10-01", max_pages=5, **QUIET)
    with pytest.raises(UnknownCodeError):
        plan_update(client, items, corpus={"A", "B"}, skip=set(), **QUIET)


def test_unknown_reference_code_outside_the_corpus_is_only_reported():
    client = make_client()
    client.diagrams["N2"] = diagram({3: ["B"], 17: ["X"]})  # N2 ngoài lĩnh vực, không thành seed
    items = list_since(client, "2026-10-01", max_pages=5, **QUIET)
    plan = plan_update(client, items, corpus={"A", "B"}, skip=set(), **QUIET)
    assert plan.unknown_codes == {"17": ["N2"]}
    assert plan.affected["B"] == {3}


def test_apply_refreshes_and_records_processed(tmp_path):
    store = make_store(tmp_path)
    client = make_client()
    assert run(store, client) == 0
    assert len(list(updates_dir(store).glob("*.json"))) == 1
    assert (store.diagrams / "N1.json").exists() and (store.diagrams / "B.json").exists()
    assert [r["id"] for r in store.read_jsonl(store.manifest)] == ["A", "B", "A"]
    # văn bản lao động mới thành điểm xuất phát của discover qua danh mục
    assert "N1" in {r["doc_id"] for r in catalog_seeds(store)}
    assert ("N1", "2026-11-20T10:00:00.5") in seen(store)
    assert checkpoint(store) == "2026-11-20T10:00:00.5"


def test_second_run_skips_processed_items(tmp_path):
    store = make_store(tmp_path)
    client = make_client()
    assert run(store, client) == 0
    client.calls.clear()
    assert run(store, client) == 0
    assert calls(client, "doc") == [] and calls(client, "diagram") == []


def test_transient_failure_is_retried_next_run(tmp_path):
    store = make_store(tmp_path)
    client = make_client()
    client.flaky = {"N2"}
    assert run(store, client) == 1
    assert not any(doc_id == "N2" for doc_id, _ in seen(store))
    # mốc không vượt qua item lỗi, nên lần sau vẫn lật tới nó dù khoảng chồng ngắn
    assert checkpoint(store) == "2026-11-10T09:00:00"
    client.flaky = set()
    client.calls.clear()
    assert run(store, client, "--overlap-days", "0") == 0
    assert calls(client, "diagram") == ["N2", "B"]


def test_failed_refresh_of_an_affected_document_keeps_its_source_unprocessed(tmp_path):
    store = make_store(tmp_path)
    client = make_client()
    client.diagrams.pop("B")
    client.flaky = {"B"}
    assert run(store, client) == 1
    processed = {doc_id for doc_id, _ in seen(store)}
    assert "N2" not in processed and "N1" in processed


def test_no_checkpoint_without_catalog_or_since(tmp_path):
    store = make_store(tmp_path, with_catalog=False)
    with pytest.raises(SystemExit, match="make coverage"):
        run(store, make_client())
    assert run(store, make_client(), "--since", "2026-10-01") == 0


def test_dry_run_writes_nothing(tmp_path):
    store = make_store(tmp_path)
    client = make_client()
    before = sorted(p.relative_to(store.root) for p in store.root.rglob("*"))
    assert run(store, client, "--dry-run") == 0
    assert sorted(p.relative_to(store.root) for p in store.root.rglob("*")) == before
    assert calls(client, "doc") == []


def test_full_refreshes_every_corpus_document(tmp_path):
    store = make_store(tmp_path)
    client = make_client()
    assert run(store, client, "--full") == 0
    assert sorted(set(calls(client, "doc"))) == ["A", "B"]
    assert {"A", "B"} <= set(calls(client, "diagram"))


def test_unknown_code_anywhere_on_a_new_labor_document_stops_before_discover():
    client = make_client()
    client.diagrams["N1"] = dict(diagram({10: ["A"]}), documentNamesBySource={"18": [{"id": "Q"}]})
    items = list_since(client, "2026-10-01", max_pages=5, **QUIET)
    with pytest.raises(UnknownCodeError, match="N1"):
        plan_update(client, items, corpus={"A", "B"}, skip=set(), **QUIET)


def test_refresh_retries_documents_listed_in_failed_ids(tmp_path):
    store = make_store(tmp_path)
    store.record_failure("A", "diagram", "HTTP 400")
    client = make_client()
    assert run(store, client) == 0
    assert "A" in calls(client, "doc")


def test_document_failing_three_runs_is_given_up(tmp_path):
    store = make_store(tmp_path)
    client = make_client()
    client.flaky = {"N2"}
    assert run(store, client) == 1
    assert run(store, client) == 1
    # lần thứ ba vẫn lỗi: bỏ cuộc, mốc đi tiếp, lệnh trả 0 để pipeline chạy tiếp
    assert run(store, client) == 0
    assert ("N2", "2026-11-10T09:00:00") in seen(store)
    assert checkpoint(store) == "2026-11-20T10:00:00.5"
