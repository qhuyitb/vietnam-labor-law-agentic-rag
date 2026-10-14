"""Hiệu lực cấp Điều phải đi vào metadata của đúng chunk, không lan sang chunk khác."""

from __future__ import annotations

from pathlib import Path

from lawrag.processing.chunker import article_validity, chunk_document, validity_index
from lawrag.processing.parser import parse_document
from lawrag.processing.validity import ArticleStatusRow, ValidityReport, build_validity

FIXTURES = Path(__file__).parent / "fixtures"


def raw_doc(**kw) -> dict:
    html = (FIXTURES / "modern_law.html").read_text(encoding="utf-8")
    return {
        "id": "139264",
        "docNum": "45/2019/QH14",
        "title": "Bộ luật Lao động",
        "docType": {"name": "Luật"},
        "agencyName": "Quốc hội",
        "effStatus": {"code": "HHL1P", "name": "Hết hiệu lực một phần"},
        "documentContent": {"content": html},
        **kw,
    }


def status(article: str | None, clause: str | None = None, effect: str = "expired_total", **kw):
    return ArticleStatusRow(
        doc_id="139264",
        status_code="HHL",
        effect=effect,
        article_number=article,
        clause_number=clause,
        **kw,
    )


def report(*rows: ArticleStatusRow, conflicts: list[str] | None = None) -> ValidityReport:
    return ValidityReport(
        doc_id="139264",
        doc_num="45/2019/QH14",
        eff_status_code="HHL1P",
        statuses=list(rows),
        conflicts=conflicts or [],
    )


def test_article_level_status_lands_on_that_article_only():
    doc = raw_doc()
    chunks = chunk_document(
        parse_document(doc),
        doc,
        validity=report(status("2", source_doc_id="152668")),
    )
    by_article = {c.metadata.article_number: c.metadata for c in chunks}

    assert by_article["2"].article_eff_effect == "expired_total"
    assert by_article["2"].repealed_by_doc_id == "152668"
    assert by_article["1"].article_eff_effect is None
    assert by_article["1"].repealed_by_doc_id is None


def test_no_validity_means_every_article_follows_the_document_level_status():
    doc = raw_doc()
    chunks = chunk_document(parse_document(doc), doc)

    assert all(c.metadata.article_eff_effect is None for c in chunks)
    assert all(c.metadata.eff_status_code == "HHL1P" for c in chunks)
    assert not any(c.metadata.validity_conflict for c in chunks)


def test_law_41_override_marks_chunks_in_force_at_document_level():
    doc = raw_doc(
        id="175027",
        docNum="41/2024/QH15",
        effStatus={"code": "HHL", "name": "Hết hiệu lực toàn bộ"},
        effTo="2026-01-01T00:00:00",
    )

    chunks = chunk_document(parse_document(doc), doc)

    assert chunks
    assert all(c.metadata.eff_status_code == "CHL" for c in chunks)
    assert all(c.metadata.eff_effect == "in_force" for c in chunks)
    assert all(c.metadata.eff_to is None for c in chunks)


def test_conflict_flag_is_document_wide():
    doc = raw_doc()
    chunks = chunk_document(
        parse_document(doc), doc, validity=report(conflicts=["effStatus nói hết, cạnh nói còn"])
    )
    assert all(c.metadata.validity_conflict for c in chunks)


def test_the_heaviest_event_wins_when_one_article_has_several():
    index = validity_index(
        report(
            status("5", effect="expired_partial"),
            status("5", effect="expired_total"),
        )
    )
    assert article_validity(index, "5").effect == "expired_total"


def test_events_without_an_article_number_are_not_spread_over_the_document():
    """Cạnh văn bản sửa đổi biết ai tác động nhưng không biết vào Điều nào."""
    index = validity_index(
        report(status(None, effect="expired_total", source="amending_edge", source_doc_id="x"))
    )
    assert index == {}
    assert article_validity(index, "1") is None


def test_clause_level_repeal_does_not_touch_the_other_clauses():
    index = validity_index(report(status("60", clause="3")))

    assert article_validity(index, "60", "3").effect == "expired_total"
    assert article_validity(index, "60", "1") is None
    assert article_validity(index, "60") is None


def test_article_level_repeal_covers_every_clause_of_that_article():
    index = validity_index(report(status("60")))

    assert article_validity(index, "60", "1").effect == "expired_total"
    assert article_validity(index, "60", "3").effect == "expired_total"


def test_short_article_lists_its_expired_clauses_but_stays_live():
    doc = raw_doc()
    chunks = chunk_document(parse_document(doc), doc, validity=report(status("2", clause="1")))
    by_article = {c.metadata.article_number: c.metadata for c in chunks}

    assert by_article["2"].article_eff_effect is None  # Điều vẫn sống, chỉ một Khoản chết
    assert by_article["2"].expired_clauses == ["1"]
    assert by_article["1"].expired_clauses == []


def test_real_partial_code_drops_the_named_article_from_default_search():
    """Dữ liệu thật dùng mã HHL1P3, không phải HHL: Điều được nêu tên phải bị lọc mặc định."""
    from lawrag.retrieval.filters import is_live

    doc = raw_doc()
    history = {
        "id": "139264",
        "history": [
            {
                "content": "HHL1P3",
                "createdBy": "Job",
                "createdDate": "2026-01-01T00:00:00",
                "sourceDocumentName": "10/2024/NĐ-CP",
                "expiryProvisions": ["Điều 3, Chương I"],
            }
        ],
    }
    chunks = chunk_document(
        parse_document(doc), doc, validity=build_validity(doc, history, relations=[])
    )
    by_article = {c.metadata.article_number: c.metadata for c in chunks}

    assert by_article["3"].article_eff_effect == "expired_total"
    assert not is_live(by_article["3"])
    assert is_live(by_article["1"])  # văn bản hết hiệu lực một phần, Điều khác vẫn sống


def test_pipeline_path_from_raw_history_to_chunk_metadata():
    """Đi đúng đường mà make process đi: history thô -> build_validity -> chunk."""
    doc = raw_doc()
    history = {
        "id": "139264",
        "history": [
            {
                "content": "HHL",
                "createdBy": "Job",
                "createdDate": "2026-01-01T00:00:00",
                "sourceDocumentName": "10/2024/NĐ-CP",
                "expiryProvisions": ["Điều 3"],
            }
        ],
    }
    chunks = chunk_document(
        parse_document(doc), doc, validity=build_validity(doc, history, relations=[])
    )
    by_article = {c.metadata.article_number: c.metadata for c in chunks}

    assert by_article["3"].article_eff_effect == "expired_total"
    assert by_article["3"].repealed_by_doc_id == "10/2024/NĐ-CP"
    assert by_article["1"].article_eff_effect is None


def test_superseded_document_marks_every_chunk_and_leaves_source_status_alone():
    from lawrag.retrieval.filters import is_live

    doc = raw_doc()
    rep = report()
    rep.superseded_by_doc_id = "999"
    chunks = chunk_document(parse_document(doc), doc, validity=rep)

    assert chunks and all(c.metadata.superseded_by_doc_id == "999" for c in chunks)
    assert all(c.metadata.eff_status_code == "HHL1P" for c in chunks)  # vẫn đúng mã của nguồn
    assert not any(is_live(c.metadata) for c in chunks)


def _history(*provisions: str, code: str = "HHL1P3") -> dict:
    return {
        "id": "139264",
        "history": [
            {
                "content": code,
                "createdBy": "Job",
                "createdDate": "2026-01-01T00:00:00",
                "sourceDocumentName": "10/2024/NĐ-CP",
                "expiryProvisions": list(provisions),
            }
        ],
    }


def test_point_level_expiry_keeps_the_short_article_and_its_clause_live():
    """Chỉ một Điểm chết: Khoản không vào expired_clauses, Điều vẫn qua bộ lọc mặc định."""
    from lawrag.retrieval.filters import is_live

    doc = raw_doc()
    validity = build_validity(doc, _history("Điểm a, Khoản 1, Điều 2", "Điểm a, Điều 3"), [])
    chunks = chunk_document(parse_document(doc), doc, validity=validity)
    by_article = {c.metadata.article_number: c.metadata for c in chunks}

    assert by_article["2"].expired_clauses == []
    assert is_live(by_article["2"])
    assert is_live(by_article["3"])


def test_point_level_expiry_keeps_the_split_clause_chunk_live():
    """Điều dài tách xuống Khoản (đúng trường hợp 113253): chunk của Khoản đó không bị loại."""
    from lawrag.retrieval.filters import is_live

    doc = raw_doc()
    validity = build_validity(doc, _history("Điểm a, Khoản 1, Điều 2"), [])
    chunks = chunk_document(parse_document(doc), doc, validity=validity, max_article_chars=10)
    clause_chunks = [
        c for c in chunks if c.metadata.article_number == "2" and c.metadata.clause_number == "1"
    ]

    assert clause_chunks
    assert all(is_live(c.metadata) for c in clause_chunks)


def test_unverified_suffix_does_not_drop_the_named_article():
    from lawrag.retrieval.filters import is_live

    doc = raw_doc()
    validity = build_validity(doc, _history("Điều 3, Chương I", code="HHL1P1"), [])
    chunks = chunk_document(parse_document(doc), doc, validity=validity)
    by_article = {c.metadata.article_number: c.metadata for c in chunks}

    assert by_article["3"].article_eff_effect == "expired_partial"
    assert is_live(by_article["3"])
