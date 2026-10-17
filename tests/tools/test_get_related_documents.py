"""Test tool tra quan hệ văn bản trên SQLite trong bộ nhớ."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from tests.tools.fakes import make_context

from lawrag.tools.get_related_documents import (
    GetRelatedDocumentsInput,
    get_related_documents,
)


@pytest.fixture(scope="module")
def ctx():
    return make_context()


def test_incoming_relation_finds_replacement(ctx):
    result = get_related_documents(ctx, GetRelatedDocumentsInput(ref="27/2014/NĐ-CP", relation=12))
    assert result.found
    assert result.document.doc_id == "34095"
    assert [(r.doc_num, r.reference_type, r.in_corpus) for r in result.related] == [
        ("145/2020/NĐ-CP", 12, True)
    ]


def test_incoming_relation_can_find_guidance_documents(ctx):
    result = get_related_documents(
        ctx,
        GetRelatedDocumentsInput(ref="45/2019/QH14", relation=9, direction="in"),
    )
    assert result.found
    assert [r.doc_id for r in result.related] == ["152668"]


def test_ambiguous_document_returns_candidates(ctx):
    result = get_related_documents(ctx, GetRelatedDocumentsInput(ref="145/2020"))
    assert not result.found
    assert {candidate.doc_id for candidate in result.candidates} == {"152668", "9001"}


def test_unknown_reference_type_is_rejected():
    with pytest.raises(ValidationError):
        GetRelatedDocumentsInput(ref="45/2019/QH14", relation=999)


def test_unknown_document_is_reported_without_relations(ctx):
    result = get_related_documents(ctx, GetRelatedDocumentsInput(ref="999/2099/NĐ-CP"))
    assert not result.found and result.related == []
