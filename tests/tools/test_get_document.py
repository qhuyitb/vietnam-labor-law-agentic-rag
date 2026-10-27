"""Tool get_document trên kho mẫu SQLite: tra theo số hiệu, theo id nội bộ, và các ca không thấy."""

from __future__ import annotations

import unicodedata
from datetime import date

import pytest
from tests.retrieval.fakes import make_chunk
from tests.tools.fakes import make_context

from lawrag.tools.get_document import GetDocumentInput, get_document


@pytest.fixture(scope="module")
def ctx():
    return make_context()


def call(ctx, ref, **kw):
    return get_document(ctx, GetDocumentInput(ref=ref, **kw))


def test_clause_by_number_returns_the_clause_text_and_document_validity(ctx):
    r = call(ctx, "Điều 25 khoản 2 Bộ luật Lao động 45/2019/QH14")
    assert r.found and r.document.doc_id == "139264"
    assert r.document.eff_effect == "expired_partial"
    [p] = r.passages
    assert (p.passage_id, p.article_number, p.clause_number) == ("139264:25:2", "25", "2")
    assert "60 ngày" in p.text and p.doc_num == "45/2019/QH14"


def test_include_parent_adds_the_whole_article(ctx):
    r = call(ctx, "khoản 2 điều 25 45/2019/QH14", include_parent=True)
    assert [p.passage_id for p in r.passages] == ["139264:25:2", "139264:25"]


def test_include_neighbors_adds_the_articles_before_and_after(ctx):
    r = call(ctx, "Điều 25 45/2019/QH14", include_neighbors=True)
    assert [p.passage_id for p in r.passages] == ["139264:25", "139264:24", "139264:26"]


def test_document_without_article_returns_an_outline_not_the_full_text(ctx):
    r = call(ctx, "45/2019/QH14")
    assert r.found and r.passages == []
    assert [o.number for o in r.outline] == ["24", "25", "26", "35"]


def test_internal_ids_from_other_tools_resolve_directly(ctx):
    assert call(ctx, "139264:25:2").passages[0].clause_number == "2"
    assert call(ctx, "139264:26").passages[0].article_title == "Tiền lương thử việc"
    assert call(ctx, "139264").outline


def test_clause_status_is_reported(ctx):
    [p] = call(ctx, "Điều 35 Khoản 2 45/2019/QH14").passages
    assert p.eff_effect == "expired_partial"  # văn bản
    assert p.article_eff_effect == "expired_total" and p.effective_status == "expired_total"


def test_superseded_document_says_who_replaced_it(ctx):
    r = call(ctx, "Điều 5 27/2014/NĐ-CP")
    assert r.found and r.document.eff_effect == "in_force"
    assert r.document.superseded_by_doc_id == "152668"
    # ngày hết hiệu lực suy ra đi cùng văn bản và từng đoạn, nguồn vẫn để trống
    assert (r.document.eff_to, r.document.eff_to_inferred) == (None, date(2021, 2, 1))
    assert r.document.eff_to_inferred_by == "152668"
    assert r.passages and all(p.eff_end == date(2021, 2, 1) for p in r.passages)


def test_numbers_written_differently_by_the_source_still_match(ctx):
    assert call(ctx, "Thông tư 73/2008/TT-BTC").document.doc_id == "27000"
    assert call(ctx, "06/2002/TTLT/BLĐTBXH-BTC").document.doc_id == "7000"


def test_partial_number_matching_several_documents_lists_candidates(ctx):
    r = call(ctx, "Nghị định 145/2020")
    assert not r.found
    assert {c.doc_id for c in r.candidates} == {"152668", "9001"}


def test_unknown_document_points_to_check_source(ctx):
    r = call(ctx, "Điều 1 999/2099/NĐ-CP")
    assert not r.found and "check_source" in r.message


def test_unknown_article_returns_the_outline_to_choose_from(ctx):
    r = call(ctx, "Điều 999 45/2019/QH14")
    assert not r.found and r.outline and "không có Điều 999" in r.message


def test_text_without_any_number_asks_for_search_legal_instead(ctx):
    r = call(ctx, "thời gian thử việc tối đa")
    assert not r.found and "search_legal" in r.message


def test_document_name_resolves_without_accents_or_case(ctx):
    r = call(ctx, "Điều 25 khoản 2 bộ luật lao động")
    assert r.found and r.passages[0].passage_id == "139264:25:2"


def test_article_and_clause_can_be_passed_as_separate_fields(ctx):
    r = call(ctx, "45/2019/QH14", article_number="25", clause_number="1")
    assert [p.passage_id for p in r.passages] == ["139264:25:1"]
    r = call(ctx, "139264", article_number="26")
    assert r.passages[0].article_title == "Tiền lương thử việc"


def test_outline_shows_each_article_status(ctx):
    r = call(ctx, "27/2014/NĐ-CP")
    assert r.outline[0].number == "5"


def test_candidates_put_live_documents_first(ctx):
    r = call(ctx, "145/2020")
    assert not r.found
    assert [c.doc_id for c in r.candidates] == ["152668", "9001"]  # 9001 không rõ hiệu lực


def test_name_shared_by_several_versions_picks_the_only_live_one(ctx):
    """'Nghị định' khớp NĐ 27/2014 (đã bị thay thế) và NĐ 145/2020: chọn bản còn hiệu lực."""
    r = call(ctx, "Nghị định")
    assert r.found and r.document.doc_id == "152668"
    assert "hết hiệu lực" in r.message


def test_article_passage_lists_its_dead_clauses_and_a_citation(ctx):
    [p] = call(ctx, "Điều 35 45/2019/QH14").passages
    assert p.expired_clauses == ["2"]
    assert p.citation == "Điều 35 Bộ luật Lao động 45/2019/QH14"
    [c] = call(ctx, "Điều 35 Khoản 2 45/2019/QH14").passages
    assert c.citation == "Khoản 2 Điều 35 Bộ luật Lao động 45/2019/QH14"


def test_passage_from_a_qdrant_chunk_uses_the_same_citation_format():
    from lawrag.tools.base import Passage

    chunk = make_chunk(
        "139264", "35", "2. Không cần báo trước.", clause="2", doc_num="45/2019/QH14"
    )
    p = Passage.from_chunk(chunk, score=0.8)
    assert p.passage_id == chunk.chunk_id and p.citation == chunk.citation


def test_missing_database_gives_an_actionable_error():
    from lawrag.tools.base import ToolContext, ToolUnavailableError

    with pytest.raises(ToolUnavailableError, match="make load-db"):
        get_document(ToolContext(), GetDocumentInput(ref="45/2019/QH14"))


def test_clause_that_does_not_exist_is_not_found_instead_of_returning_the_article(ctx):
    r = call(ctx, "45/2019/QH14", article_number="25", clause_number="9")
    assert not r.found and r.passages == []
    assert "không có Khoản 9" in r.message and "1, 2" in r.message


def test_article_without_clauses_returns_the_whole_article_for_a_clause(ctx):
    r = call(ctx, "45/2019/QH14", article_number="26", clause_number="1")
    [p] = r.passages
    assert r.found and p.article_number == "26" and p.clause_number is None
    assert "không tách Khoản" in r.message


@pytest.mark.parametrize("ref", ["145/2020/ND-CP", "145/2020/nđ-cp", "145/2020/nd-cp"])
def test_number_typed_without_accent_or_in_lower_case_still_matches(ctx, ref):
    r = call(ctx, ref)
    assert r.found and r.document.doc_id == "152668"


def test_full_number_with_a_wrong_symbol_falls_back_to_number_and_year(ctx):
    r = call(ctx, "145/2020/NĐ")
    assert not r.found and len(r.candidates) == 2
    assert "khớp theo 145/2020" in r.message


@pytest.mark.parametrize(
    "ref",
    [
        "Điều 25 Bộ luật Lao động năm 2019",
        "Điều 25 của Bộ luật Lao động",
        unicodedata.normalize("NFD", "Điều 25 Bộ luật Lao động"),
    ],
)
def test_document_name_written_the_usual_ways_resolves(ctx, ref):
    r = call(ctx, ref)
    assert r.found and r.passages[0].article_number == "25"


def test_year_in_the_name_filters_out_other_versions(ctx):
    r = call(ctx, "Bộ luật Lao động năm 2012")
    assert not r.found and "Bộ luật Lao động năm 2012" in r.message


@pytest.mark.parametrize("ref", ["Điều 25 BLLĐ", "dieu 25 blld", "Điều 25 BLLĐ năm 2019"])
def test_common_abbreviations_resolve_to_the_document(ctx, ref):
    r = call(ctx, ref)
    assert r.found and r.document.doc_id == "139264" and r.passages[0].article_number == "25"
