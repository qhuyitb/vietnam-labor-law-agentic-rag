"""Test chuẩn hóa cạnh quan hệ văn bản."""

from __future__ import annotations

import pytest

from lawrag.processing.relations import build_relations, incoming, outgoing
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
    relations = build_relations(
        [edge("179273", "175027", 12), edge("999", "175027", 12)]
    )

    assert [(r.source_doc_id, r.target_doc_id, r.reference_type) for r in relations] == [
        ("999", "175027", 12)
    ]
