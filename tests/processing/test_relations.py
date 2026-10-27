"""Test chuẩn hóa cạnh quan hệ văn bản."""

from __future__ import annotations

import pytest

from lawrag.processing.relations import (
    build_relations,
    diagram_names,
    external_documents,
    incoming,
    outgoing,
)
from lawrag.vbpl.vocab import UnknownCodeError


def edge(source, target, code, seen_on=None):
    return {"source": source, "target": target, "code": code, "seen_on": seen_on or source}


def test_labels_and_groups_come_from_the_frozen_table():
    relations = build_relations([edge("B", "A", 10), edge("C", "A", 3)])
    by_code = {r.reference_type: r for r in relations}
    assert by_code[10].label_vi == "Văn bản được sửa đổi bổ sung"
    assert by_code[10].group == "genealogy"
    assert by_code[3].group == "open_citation"


def test_duplicate_triples_collapse_but_different_codes_survive():
    relations = build_relations([edge("B", "A", 10), edge("B", "A", 10), edge("B", "A", 12)])
    assert len(relations) == 2


def test_self_loops_and_empty_ids_are_dropped():
    relations = build_relations([edge("A", "A", 10), edge("", "A", 10), edge("B", "", 10)])
    assert relations == []


def test_unknown_code_stops_the_build():
    with pytest.raises(UnknownCodeError):
        build_relations([edge("B", "A", 13)])


def test_incoming_and_outgoing_read_the_same_edge_from_both_sides():
    relations = build_relations([edge("B", "A", 10), edge("A", "C", 12)])
    assert [r.source_doc_id for r in incoming(relations, "A")] == ["B"]
    assert [r.target_doc_id for r in outgoing(relations, "A")] == ["C"]
    assert incoming(relations, "A", {12}) == []


def test_false_law_74_replacement_edge_to_social_insurance_law_is_excluded():
    relations = build_relations([edge("179273", "175027", 12), edge("999", "175027", 12)])

    assert [(r.source_doc_id, r.target_doc_id, r.reference_type) for r in relations] == [
        ("999", "175027", 12)
    ]


def test_false_decree_235_2026_replacement_edge_to_decree_111_2022_is_excluded():
    """Điều 16 khoản 2 NĐ 235/2026 chỉ cho hết hiệu lực phần hợp đồng trong đơn vị sự nghiệp công
    lập của NĐ 111/2022, không thay cả văn bản (docs/notes/eff-to-review.md)."""
    nd235 = "ced51c40-7a19-11f1-88f2-57aec1a21e5e"
    relations = build_relations([edge(nd235, "158651", 12), edge(nd235, "158651", 10)])

    assert [(r.source_doc_id, r.target_doc_id, r.reference_type) for r in relations] == [
        (nd235, "158651", 10)
    ]


def test_external_documents_lay_ten_va_so_hieu_tu_diagram():
    """q3-06 (26/10 tối): văn bản ngoài kho chỉ có id nên Agent gọi get_document rồi check_source."""
    diagrams = [
        {
            "documentNamesByType": {
                "3": [{"id": "176817", "name": "Quyết định số 41/2025/QĐ-UBND Quy định mức chi"}]
            },
            "documentNamesBySource": {
                "12": [{"id": "900", "name": "Thông tư 26/TT-LB về tiền lương"}]
            },
        },
        # tên gặp trước được giữ; tên rỗng thì bỏ
        {
            "documentNamesByType": {
                "9": [{"id": "901", "name": ""}, {"id": "176817", "name": "khác"}]
            }
        },
    ]
    names = diagram_names(diagrams)
    assert names["176817"].startswith("Quyết định số 41/2025")
    relations = build_relations(
        [
            {"source": "1", "target": "176817", "code": 3},
            {"source": "900", "target": "1", "code": 12},
            {"source": "901", "target": "1", "code": 9},
            {"source": "2", "target": "1", "code": 9},
        ]
    )
    rows = external_documents(relations, names, corpus_ids={"1", "2"})
    assert rows == [
        {
            "doc_id": "176817",
            "name": "Quyết định số 41/2025/QĐ-UBND Quy định mức chi",
            "doc_num": "41/2025/QĐ-UBND",
        },
        # số hiệu không có năm thì không tách được, vẫn giữ tên
        {"doc_id": "900", "name": "Thông tư 26/TT-LB về tiền lương", "doc_num": None},
    ]
