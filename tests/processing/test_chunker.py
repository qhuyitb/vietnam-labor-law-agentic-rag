"""Test chunking phân cấp: mặc định một Điều một chunk, Điều dài thì tách xuống Khoản."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from lawrag.processing.chunker import build_metadata, chunk_document, context_string
from lawrag.processing.parser import parse_document

FIXTURES = Path(__file__).parent / "fixtures"


def raw_doc(**kw) -> dict:
    html = (FIXTURES / "modern_law.html").read_text(encoding="utf-8")
    return {
        "id": "139264",
        "docNum": "45/2019/QH14",
        "title": "Bộ luật Lao động",
        "docType": {"name": "Luật"},
        "agencyName": "Quốc hội",
        "issueDate": "2019-11-20T00:00:00",
        "effFrom": "2021-01-01T00:00:00",
        "effTo": None,
        "effStatus": {"code": "HHL1P", "name": "Hết hiệu lực một phần"},
        "documentContent": {"content": html},
        **kw,
    }


def test_metadata_maps_dates_and_status_effect():
    meta = build_metadata(raw_doc(), snapshot_date="2026-09-14")
    assert meta.issue_date == date(2019, 11, 20) and meta.eff_from == date(2021, 1, 1)
    assert meta.eff_status_code == "HHL1P" and meta.eff_effect == "expired_partial"
    assert meta.snapshot_date == date(2026, 9, 14)
    assert meta.source_url.endswith("139264")


def test_unknown_status_code_leaves_effect_empty_instead_of_guessing():
    meta = build_metadata(raw_doc(effStatus={"code": "ZZZ"}))
    assert meta.eff_status_code == "ZZZ" and meta.eff_effect is None


def test_one_chunk_per_article_by_default():
    doc = raw_doc()
    chunks = chunk_document(parse_document(doc), doc, snapshot_date="2026-09-14")
    assert [c.chunk_id for c in chunks] == ["139264:1", "139264:2", "139264:3"]
    assert all(c.level == "article" and c.parent_id is None for c in chunks)


def test_context_string_and_embedding_text_keep_verbatim_text_clean():
    doc = raw_doc()
    parsed = parse_document(doc)
    chunks = chunk_document(parsed, doc)
    third = chunks[2]
    assert third.context_string == (
        "Bộ luật Lao động > Chương I NHỮNG QUY ĐỊNH CHUNG > Mục 1 GIAO KẾT HỢP ĐỒNG > "
        "Điều 3. Giải thích từ ngữ"
    )
    assert third.embedding_text.startswith("Bộ luật Lao động >")
    assert not third.text.startswith("Bộ luật Lao động >")
    assert context_string("", parsed.articles[0]).startswith("Chương I")


def test_long_article_is_split_into_clause_chunks_pointing_at_the_parent():
    doc = raw_doc()
    parsed = parse_document(doc)
    chunks = chunk_document(parsed, doc, max_article_chars=10)

    first_article_chunks = [c for c in chunks if c.chunk_id.startswith("139264:1")]
    assert [c.chunk_id for c in first_article_chunks] == ["139264:1:1", "139264:1:2"]
    assert all(c.level == "clause" and c.parent_id == "139264:1" for c in first_article_chunks)
    assert first_article_chunks[1].metadata.clause_number == "2"
    # Điều 2 chỉ có một Khoản nhưng vẫn dài hơn ngưỡng nên cũng bị tách
    assert first_article_chunks[0].metadata.article_number == "1"


def test_article_without_clauses_is_never_split():
    doc = raw_doc(
        documentContent={"content": '<p class="prov-article">Điều 9. ' + "x" * 5000 + "</p>"}
    )
    chunks = chunk_document(parse_document(doc), doc, max_article_chars=10)
    assert len(chunks) == 1 and chunks[0].level == "article"


def test_article_without_number_falls_back_to_a_positional_id():
    doc = raw_doc(documentContent={"content": '<p class="prov-article">Điều</p>'})
    chunks = chunk_document(parse_document(doc), doc)
    assert chunks[0].chunk_id == "139264:idx0" and chunks[0].metadata.article_number is None


def test_metadata_lay_them_linh_vuc_va_nganh_tu_payload() -> None:
    from lawrag.processing.chunker import build_metadata, names_of

    doc = {
        "id": "1",
        "title": "Văn bản",
        "documentFields": [{"name": "Lao động"}, {"name": "Bảo hiểm"}, {"name": "Lao động"}],
        "documentMajors": [],
    }
    meta = build_metadata(doc)
    assert meta.fields == "Lao động; Bảo hiểm" and meta.majors is None
    assert names_of(None) is None and names_of([{"code": "x"}]) is None
