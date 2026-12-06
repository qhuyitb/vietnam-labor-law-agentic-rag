"""Test đối chiếu độ phủ: lật danh mục giả, so với discovered.jsonl."""

from __future__ import annotations

from tests.vbpl.fakes import FakeClient

from lawrag.storage.raw import RawStore
from lawrag.vbpl.coverage import (
    catalog_dir,
    catalog_seeds,
    coverage_gap,
    fetch_catalog,
    gap_path,
    is_candidate,
    main,
    read_catalog,
    updates_dir,
)


def item(
    i: str,
    title: str,
    *,
    agency: str = "Chính phủ",
    doc_type: str = "Nghị định",
    group: str = "VBQPPL",
) -> dict:
    return {
        "id": i,
        "docNum": f"{i}/2020/NĐ-CP",
        "title": title,
        "agencyName": agency,
        "docType": {"name": doc_type, "parentCode": group},
        "effStatus": {"code": "CHL"},
        "issueDate": f"2020-01-{int(i) % 28 + 1:02d}T00:00:00",
    }


CATALOG = [
    item("1", "Nghị định quy định chi tiết Bộ luật Lao động"),
    item("2", "Nghị định quy định về tuổi nghỉ hưu"),
    item("3", "Nghị định về quản lý khu công nghiệp"),
    item("4", "Nghị quyết về hỗ trợ người lao động", agency="HĐND Tỉnh Hà Tĩnh"),
    item("5", "Văn bản hợp nhất Bộ luật Lao động", doc_type="Văn bản hợp nhất", group="VBHN"),
    item("6", "Thông tư hướng dẫn về tiền lương", doc_type="Thông tư"),
    item("7", "Nghị định về vị trí việc làm và cơ cấu ngạch công chức"),
    item("8", "Công văn về chế độ bảo hiểm xã hội", doc_type="Công văn", group=""),
]


def test_candidates_use_the_same_domain_definition_as_discover():
    got = {c["id"] for c in CATALOG if is_candidate(c)}
    # địa phương, hợp nhất, không phải văn bản quy phạm, ngoài lĩnh vực, cụm khớp tình cờ đều loại
    assert got == {"1", "2", "6"}


def test_fetch_catalog_pages_everything_and_resumes(tmp_path):
    client = FakeClient({})
    client.catalog = CATALOG
    store = RawStore(tmp_path / "raw")
    assert fetch_catalog(client, store, page_size=3, log=lambda *_: None) == 8
    assert len(list(catalog_dir(store).glob("page-*.json"))) == 3
    catalog, total = read_catalog(store)
    assert set(catalog) == {c["id"] for c in CATALOG} and total == 8
    assert [r["doc_id"] for r in catalog_seeds(store)] == ["1", "2", "6"]

    # chạy lại: chỉ gọi trang 1 để lấy total, các trang đã có không tải lại
    before = len(client.calls)
    fetch_catalog(client, store, page_size=3, log=lambda *_: None)
    assert len(client.calls) == before + 1


def test_first_run_on_a_fresh_machine_fetches_the_catalog_before_discover(tmp_path):
    client = FakeClient({})
    client.catalog = CATALOG
    raw = tmp_path / "raw"
    assert main(["--raw-dir", str(raw)], client=client) == 0
    store = RawStore(raw)
    assert set(read_catalog(store)[0]) == {c["id"] for c in CATALOG}
    assert not gap_path(store).exists()  # chưa có discovered.jsonl thì chưa so độ phủ


def test_gap_lists_missing_candidates_with_their_links_into_the_corpus():
    catalog = {c["id"]: c for c in CATALOG}
    discovered = [{"id": "1"}]
    edges = [{"source": "6", "target": "1", "code": 9}]
    gap = {r["id"]: r for r in coverage_gap(catalog, discovered, edges)}
    assert set(gap) == {"2", "6"}
    assert gap["6"]["linked_from"] == ["1"]  # có cạnh mà vẫn thiếu: phải soi luật discover
    assert gap["2"]["linked_from"] == []  # không có cạnh nào: lỗ của đồ thị nguồn


def test_read_catalog_includes_update_files_newer_than_the_pages(tmp_path):
    store = RawStore(tmp_path / "raw")
    old = dict(item("1", "Nghị định cũ"), publicDate="2026-09-01T00:00:00")
    store.write_json(catalog_dir(store) / "page-0001.json", {"page": 1, "total": 1, "items": [old]})
    renamed = dict(old, title="Nghị định quy định chi tiết Bộ luật Lao động")
    new = dict(item("9", "Nghị định về tiền lương"), publicDate="2026-11-01T00:00:00")
    store.write_json(
        updates_dir(store) / "20261101T000000.json",
        {"checkpoint": "2026-11-01T00:00:00", "items": [renamed, new]},
    )
    stale = dict(item("8", "Nghị định về bảo hiểm xã hội"), publicDate="2026-08-01T00:00:00")
    store.write_json(
        updates_dir(store) / "20260801T000000.json",
        {"checkpoint": "2026-08-01T00:00:00", "items": [stale]},
    )
    catalog, total = read_catalog(store)
    assert catalog["1"]["title"] == renamed["title"] and "9" in catalog
    # file cập nhật cũ hơn danh mục (danh mục vừa tải lại) thì bỏ qua
    assert "8" not in catalog and total == 1
