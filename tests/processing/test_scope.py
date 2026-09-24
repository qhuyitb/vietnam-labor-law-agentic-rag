"""Test luật lọc phạm vi kho: loại văn bản địa phương và văn bản trôi sang lĩnh vực khác."""

from __future__ import annotations

from lawrag.processing.scope import (
    decide_scope,
    is_local,
    load_excluded_ids,
    load_listed_ids,
    scope_for_store,
)
from lawrag.storage.raw import RawStore


def doc(doc_num: str, agency: str = "Chính phủ", doc_type: str = "Nghị định") -> dict:
    return {"docNum": doc_num, "agencyName": agency, "docType": {"name": doc_type}}


def route(doc_id: str, depth: int, via_code: int | None = None, from_id: str | None = None):
    return {"id": doc_id, "depth": depth, "via_code": via_code, "from_id": from_id}


# Đồ thị thu nhỏ theo ca thật: BLLĐ -> nghị định hướng dẫn -> bản cũ của nó (giữ);
# BLLĐ -> Luật Doanh nghiệp sửa BLLĐ (giữ) -> luật bị nó thay thế (loại)
DOCS = {
    "blld": doc("45/2019/QH14", "Quốc hội", "Bộ luật"),
    "nd152": doc("152/2020/NĐ-CP"),
    "nd11": doc("11/2016/NĐ-CP"),
    "ldn": doc("59/2020/QH14", "Quốc hội", "Luật"),
    "ldn_old": doc("68/2014/QH13", "Quốc hội", "Luật"),
    "tt_tinh": doc("10/2024/QĐ-UBND", "UBND Tỉnh Quảng Ninh", "Quyết định"),
    "btttds": doc("92/2015/QH13", "Quốc hội", "Bộ luật"),
    "deep": doc("200/2026/NĐ-CP"),
}
ROUTES = [
    route("blld", 0),
    route("nd152", 1, 9, "blld"),
    route("nd11", 2, 12, "nd152"),
    route("ldn", 1, 10, "blld"),
    route("ldn_old", 2, 12, "ldn"),
    route("tt_tinh", 1, 9, "blld"),
    route("btttds", 1, 9, "blld"),
    route("deep", 3, 10, "ldn_old"),
]


def reasons(**kw) -> dict[str, str | None]:
    return {k: v.reason for k, v in decide_scope(DOCS, ROUTES, **kw).items()}


def test_keeps_seed_guidance_and_old_versions_of_guidance():
    got = reasons()
    assert got["blld"] is None and got["nd152"] is None and got["nd11"] is None
    # Luật sửa đổi luật gốc vẫn giữ, vì filter_validity cần nó
    assert got["ldn"] is None


def test_drops_what_comes_out_of_an_amending_law():
    assert reasons()["ldn_old"] == "parent_not_guidance"


def test_drops_local_documents_and_laws_marked_as_guidance():
    got = reasons()
    assert got["tt_tinh"] == "local"
    assert got["btttds"] == "law_as_guidance"


def test_depth_limit_is_configurable():
    assert reasons()["deep"] == "too_deep"
    # Nới depth thì văn bản vẫn bị loại, lần này vì cha của nó đã bị loại
    assert reasons(max_depth=3)["deep"] == "parent_not_guidance"


def test_manual_exclusion_wins_and_is_inherited():
    got = reasons(excluded_ids={"nd152"})
    assert got["nd152"] == "excluded_manual"
    assert got["nd11"] == "parent_out"


def test_document_without_route_is_dropped_unless_a_keep_rule_applies():
    docs = {
        "old": {**doc("95/2015/QH13", "Quốc hội", "Luật"), "title": "Bộ luật Hàng hải"},
        "labor": {**doc("1/2020/NĐ-CP"), "title": "Nghị định về tiền lương"},
        "listed": doc("2/2020/NĐ-CP"),
    }
    got = decide_scope(docs, [], listed_ids={"listed"})
    assert got["old"].reason == "not_discovered"
    assert got["labor"].rule == "labor_title" and got["listed"].rule == "listed"


def test_local_agency_does_not_catch_central_bodies():
    assert is_local({"agencyName": "HĐND Tỉnh Hà Tĩnh"})
    assert is_local({"agencyName": "CT UBND Tỉnh Đồng Tháp"})
    assert is_local({"agencyName": "", "docNum": "05/2024/NQ-HĐND"})
    assert not is_local({"agencyName": "Uỷ ban Thường vụ Quốc hội"})
    assert not is_local({"agencyName": "Viện trưởng Viện kiểm sát nhân dân tối cao"})


def test_excluded_ids_file_ignores_comments_and_blanks(tmp_path):
    path = tmp_path / "excluded_ids.txt"
    path.write_text("# loại tay\n123  # trùng nội dung\n\n456\n", encoding="utf-8")
    assert load_excluded_ids(path) == {"123", "456"}
    assert load_excluded_ids(tmp_path / "missing.txt") == set()


def test_scope_for_store_reads_raw_and_discovered(tmp_path):
    store = RawStore(tmp_path / "raw")
    store.ensure()
    for doc_id, payload in DOCS.items():
        store.write_json(store.docs / f"{doc_id}.json", {"id": doc_id, **payload})
    RawStore.write_jsonl(store.discovered, ROUTES)
    paths = [store.docs / "nd11.json", store.docs / "tt_tinh.json"]
    got = scope_for_store(store, paths)
    assert set(got) == {"nd11", "tt_tinh"}
    assert got["nd11"].keep and got["tt_tinh"].reason == "local"


def test_listed_and_labor_titled_documents_win_over_path_rules():
    docs = {
        **DOCS,
        "nd145": {**doc("145/2020/NĐ-CP"), "title": "Nghị định hướng dẫn Bộ luật Lao động"},
        "nd_luong": {**doc("74/2024/NĐ-CP"), "title": "Quy định mức lương tối thiểu"},
        "luat_dat": {**doc("31/2024/QH15", "Quốc hội", "Luật"), "title": "Luật Đất đai"},
    }
    routes = [
        *ROUTES,
        route("nd145", 3, 10, "deep"),
        route("nd_luong", 3, 1, "deep"),
        route("luat_dat", 3, 12, "deep"),
    ]
    got = decide_scope(docs, routes, listed_ids={"nd145"})
    assert got["nd145"].keep and got["nd145"].rule == "listed"
    assert got["nd_luong"].keep and got["nd_luong"].rule == "labor_title"
    assert not got["luat_dat"].keep and got["luat_dat"].rule == "too_deep"
    # Văn bản giữ theo đường đi thì rule là "path" và không có lý do loại
    assert got["blld"].rule == "path" and got["blld"].reason is None


def test_local_documents_are_dropped_even_with_a_labor_title():
    docs = {
        "qd": {**doc("10/2024/QĐ-UBND", "UBND Tỉnh Quảng Ninh"), "title": "Hòa giải viên lao động"}
    }
    assert decide_scope(docs, []).get("qd").rule == "local"


def test_listed_ids_come_from_document_list_csv(tmp_path):
    path = tmp_path / "document_list.csv"
    path.write_text(
        "doc_id,doc_num,role\n139264,45/2019/QH14,seed\n152668,145/2020/NĐ-CP,guidance\n"
    )
    assert load_listed_ids(path) == {"139264", "152668"}
    assert load_listed_ids(tmp_path / "missing.csv") == set()


def test_documents_related_by_guidance_or_basis_are_kept_at_any_depth():
    docs = {
        **DOCS,
        "tt11": {**doc("11/2013/TT-BLĐTBXH"), "title": "Danh mục công việc nhẹ"},
        "tt23": {**doc("23/1999/TT-BLĐTBXH"), "title": "Chế độ giảm giờ làm"},
        "tt46": {**doc("46/2016/TT-BYT"), "title": "Danh mục bệnh cần chữa trị dài ngày"},
        "leaf": {**doc("35/2022/NĐ-CP"), "title": "Quản lý khu công nghiệp"},
    }
    routes = [
        *ROUTES,
        {**route("tt11", 5, 9, "deep"), "relevance": "guidance"},
        {**route("tt23", 5, 3, "deep"), "relevance": "basis"},
        {**route("tt46", 1, 3, "blld"), "relevance": "basis"},
        {**route("leaf", 5, 10, "deep"), "relevance": "leaf"},
    ]
    got = decide_scope(docs, routes)
    assert got["tt11"].keep and got["tt11"].rule == "relation"
    # căn cứ ban hành: tự giữ văn bản của Bộ LĐTBXH, còn lại chờ người duyệt
    assert got["tt23"].keep and got["tt23"].rule == "relation"
    assert not got["tt46"].keep and got["tt46"].reason == "basis_review"
    assert decide_scope(docs, routes, listed_ids={"tt46"})["tt46"].keep
    assert not got["leaf"].keep


def test_non_normative_documents_are_dropped_unless_listed():
    docs = {
        **DOCS,
        "cv": {
            **doc("1564/BHXH-BT", "Bảo hiểm xã hội Việt Nam", "Công văn"),
            "docType": {"name": "Công văn", "code": "LVBM-CV", "parentCode": None},
            "title": "Công văn hướng dẫn thu bảo hiểm xã hội tự nguyện",
        },
        "vbhn": {
            **doc("40/VBHN-BQP"),
            "docGroup": "VBHN",
            "title": "Văn bản hợp nhất về chế độ bảo hiểm xã hội",
        },
    }
    routes = [*ROUTES, route("cv", 0), route("vbhn", 0)]
    got = decide_scope(docs, routes)
    assert got["cv"].reason == "not_normative" and got["vbhn"].reason == "not_normative"
    assert decide_scope(docs, routes, listed_ids={"cv"})["cv"].keep
    # payload không có phân loại (dữ liệu cũ, fixture) thì không loại theo luật này
    assert got["nd152"].reason != "not_normative"
