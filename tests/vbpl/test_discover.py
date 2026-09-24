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
    # Dừng giữa chừng thì không được báo "0" như thể đã đủ
    assert result.stopped
    assert "relevant documents referenced but not discovered: unknown" in logs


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


def test_guidance_and_basis_count_even_without_keywords(tmp_path):
    diagrams = {
        "LAW": {
            "documentNamesBySource": {
                # hướng dẫn luật lao động, tiêu đề không có từ khóa: lấy
                "9": [
                    item("TT11", "Thông tư ban hành Danh mục công việc nhẹ cho người dưới 15 tuổi"),
                    item("BTT", "Bộ luật Tố tụng dân sự"),
                    item("NQ", "Nghị quyết số 09/2022/NQ-HĐND về lệ phí"),
                    item("ND", LABOR),
                ],
                # lấy luật lao động làm căn cứ ban hành: lấy, trừ khi chính nó là luật
                "3": [
                    item("TTYT", "Thông tư ban hành danh mục bệnh cần chữa trị dài ngày"),
                    item("LHH", "Luật Hàng hải"),
                ],
            },
            "documentNamesByType": {},
        },
        # nghị định nhắc tên Bộ luật Lao động là văn bản lõi: hướng dẫn của nó được lấy
        "ND": {
            "documentNamesBySource": {"9": [item("TT3", "Thông tư ban hành biểu mẫu")]},
            "documentNamesByType": {},
        },
        # TT11 được mở rộng nhưng không phải văn bản lõi: hướng dẫn không từ khóa của nó thì không
        "TT11": {
            "documentNamesBySource": {"9": [item("TT2", "Thông tư sửa đổi danh mục")]},
            "documentNamesByType": {},
        },
        # văn bản vào bằng căn cứ ban hành chỉ được tải, không mở rộng
        "TTYT": {
            "documentNamesBySource": {"9": [item("KD", "Quy trình kiểm định thang máy")]},
            "documentNamesByType": {},
        },
        "TT3": EMPTY,
    }
    seeds = [{"doc_id": "LAW", "role": "seed", "title": "Bộ luật Lao động"}]
    result, _, _, logs = run(diagrams, seeds, tmp_path=tmp_path)
    assert set(result.docs) == {"LAW", "TT11", "TTYT", "ND", "TT3"}
    assert result.docs["TT11"]["relevance"] == "guidance"
    assert result.docs["TTYT"]["relevance"] == "basis" and not result.docs["TTYT"]["expand"]
    # văn bản hướng dẫn chỉ được thêm, không là đầu mối để đi tiếp (ADD, STOP)
    assert result.docs["TT11"]["expand"] is False
    assert result.docs["TT3"]["relevance"] == "guidance" and result.docs["TT3"]["from_id"] == "ND"
    assert "relevant documents referenced but not discovered: 0" in logs


def test_relations_count_only_on_core_documents(tmp_path):
    # Tiêu đề có "tiền lương" nhưng là chế độ công chức: hướng dẫn của nó không được lấy theo quan hệ
    diagrams = {
        "LAW": {
            "documentNamesBySource": {
                "9": [item("ND204", "Nghị định về chế độ tiền lương đối với cán bộ, công chức")]
            },
            "documentNamesByType": {},
        },
        "ND204": {
            "documentNamesBySource": {"9": [item("DT", "Thông tư hướng dẫn điều chỉnh dự toán")]},
            "documentNamesByType": {},
        },
    }
    seeds = [{"doc_id": "LAW", "role": "seed", "title": "Bộ luật Lao động"}]
    result, *_ = run(diagrams, seeds, tmp_path=tmp_path)
    assert set(result.docs) == {"LAW", "ND204"}


def test_leaf_found_relevant_later_is_upgraded_and_expanded(tmp_path):
    diagrams = {
        "LAW": {
            "documentNamesBySource": {
                "10": [item("X", "Nghị định sửa đổi nhiều nghị định")],
                "9": [item("ND", LABOR)],
            },
            "documentNamesByType": {},
        },
        # X gặp trước làm lá; diagram của ND ghi tên đầy đủ của X, có từ khóa lao động
        "ND": {
            "documentNamesByType": {"4": [item("X", "Nghị định sửa đổi về tiền lương")]},
            "documentNamesBySource": {},
        },
        "X": {
            "documentNamesBySource": {},
            "documentNamesByType": {"4": [item("Y", "Thông tư về tiền lương")]},
        },
        "Y": EMPTY,
    }
    result, *_ = run(diagrams, tmp_path=tmp_path)
    assert result.docs["X"]["relevance"] == "title" and result.docs["X"]["expand"]
    assert "Y" in result.docs
    # đi lại X để mở rộng nhưng không ghi trùng cạnh
    assert sum(1 for e in result.edges if e["seen_on"] == "X") == 1


def test_expansion_follows_the_role_not_the_listed_status(tmp_path):
    # "listed" không phải vai trò: dòng role=guidance của document_list.csv chỉ được thêm
    diagrams = {
        "LAW": EMPTY,
        "ND145": {
            "documentNamesBySource": {"9": [item("TT", "Thông tư hướng dẫn về tiền lương")]},
            "documentNamesByType": {},
        },
    }
    seeds = [
        {"doc_id": "LAW", "role": "seed", "title": "Bộ luật Lao động"},
        {"doc_id": "ND145", "role": "guidance", "title": "Nghị định 145/2020"},
    ]
    result, client, *_ = run(diagrams, seeds, tmp_path=tmp_path)
    assert result.docs["LAW"]["expand"] and not result.docs["ND145"]["expand"]
    assert "TT" not in result.docs
    # văn bản dừng vẫn được gọi diagram, cạnh của nó vẫn được ghi cho kiểm tra hiệu lực
    assert ("diagram", "ND145") in client.calls
    assert any(e["seen_on"] == "ND145" for e in result.edges)


def test_transient_diagram_failure_makes_the_gap_unknown(tmp_path):
    diagrams = {
        "LAW": {"documentNamesBySource": {"9": [item("A", LABOR)]}, "documentNamesByType": {}},
        "A": {"documentNamesBySource": {"9": [item("B", LABOR)]}, "documentNamesByType": {}},
    }
    client = FakeClient({}, diagrams)
    client.flaky.add("A")
    store = RawStore(tmp_path / "raw")
    logs: list[str] = []
    result = discover(client, store, [{"doc_id": "LAW", "role": "seed"}], log=logs.append)
    assert result.failed == ["A"]
    assert "relevant documents referenced but not discovered: unknown" in logs
    assert store.failed_ids() == set()  # lỗi tạm thời, không ghi là vĩnh viễn


def test_catalog_documents_are_extra_starting_points(tmp_path):
    # NĐ 105/2026 hướng dẫn Luật Công đoàn: có trong danh mục nguồn nhưng đồ thị không nối tới
    diagrams = {
        "LAW": EMPTY,
        "ND105": {
            "documentNamesBySource": {"10": [item("ND200", "Nghị định sửa đổi Nghị định 105")]},
            "documentNamesByType": {},
        },
        "ND200": EMPTY,
    }
    catalog = [
        {"doc_id": "ND105", "title": "Nghị định về tài chính công đoàn", "doc_num": "105/2026"},
        {"doc_id": "LAW", "title": "Bộ luật Lao động", "doc_num": "45/2019/QH14"},
    ]
    result, *_ = run(diagrams, tmp_path=tmp_path, catalog=catalog)
    assert result.docs["ND105"]["origin"] == "catalog" and result.docs["ND105"]["depth"] == 0
    assert result.docs["LAW"]["origin"] == "seed"  # dòng document_list.csv thắng dòng danh mục
    assert result.docs["ND200"]["relevance"] == "leaf"  # mở rộng từ gốc danh mục như thường


def test_label_is_the_strongest_relation_not_the_first_one_met(tmp_path):
    # TT 26/2016/TT-BYT vừa là căn cứ (mã 3) vừa là hướng dẫn (mã 9) của Luật ATVSLĐ
    diagrams = {
        "LAW": {
            "documentNamesBySource": {
                "3": [item("TT26", "Thông tư ban hành quy chuẩn về vi khí hậu")],
                "9": [item("TT26", "Thông tư ban hành quy chuẩn về vi khí hậu")],
            },
            "documentNamesByType": {},
        },
        "TT26": EMPTY,
    }
    seeds = [{"doc_id": "LAW", "role": "seed", "title": "Luật An toàn, vệ sinh lao động"}]
    result, *_ = run(diagrams, seeds, tmp_path=tmp_path)
    row = result.docs["TT26"]
    assert row["relevance"] == "guidance" and row["via_code"] == 9
    assert row["expand"] is False  # nâng nhãn không làm văn bản thành đầu mối
