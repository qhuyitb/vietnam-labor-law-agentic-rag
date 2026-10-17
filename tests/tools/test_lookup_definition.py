"""Test tool tra định nghĩa và kiểm tra đoạn nguồn được đính kèm."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session
from tests.tools.fakes import make_context

from lawrag.storage.models import Definition
from lawrag.tools.lookup_definition import LookupDefinitionInput, lookup_definition


@pytest.fixture(scope="module")
def ctx():
    context = make_context()
    with Session(context.engine) as session, session.begin():
        session.add(
            Definition(
                term="Người lao động",
                term_normalized="nguoi lao dong",
                definition="Người làm việc theo thỏa thuận.",
                doc_id="139264",
                article_id="139264:25",
                clause_number="2",
            )
        )
    return context


def test_lookup_definition_is_accent_and_case_insensitive_and_returns_source(ctx):
    result = lookup_definition(ctx, LookupDefinitionInput(term="NGUOI LAO DONG"))
    assert result.found and len(result.definitions) == 1
    entry = result.definitions[0]
    assert entry.term == "Người lao động"
    assert entry.definition == "Người làm việc theo thỏa thuận."
    assert entry.passage.passage_id == "139264:25:2"
    assert entry.passage.citation and entry.passage.text


def test_lookup_definition_can_be_scoped_to_a_document(ctx):
    result = lookup_definition(
        ctx,
        LookupDefinitionInput(term="người lao động", scope="45/2019/QH14"),
    )
    assert result.found and result.document.doc_id == "139264"
    assert len(result.definitions) == 1


def test_lookup_definition_reports_unknown_scope(ctx):
    result = lookup_definition(
        ctx,
        LookupDefinitionInput(term="người lao động", scope="999/2099/NĐ-CP"),
    )
    assert not result.found and result.definitions == []


def test_lookup_definition_returns_clear_empty_result(ctx):
    result = lookup_definition(ctx, LookupDefinitionInput(term="thuật ngữ không có"))
    assert not result.found and result.definitions == []
    assert "không có định nghĩa" in result.message
