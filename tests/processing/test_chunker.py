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


LONG_APPENDIX = "\n".join(["dòng một"] * 40)


def test_appendices_become_flagged_chunks_after_the_articles():
    from lawrag.processing.parser import ParsedAppendix

    parsed = parse_document(raw_doc())
    parsed.appendices = [
        ParsedAppendix(
            label="Phụ lục I", title="DANH MỤC", text="Phụ lục I\nDANH MỤC\n1. A", order_index=0
        ),
        ParsedAppendix(label="Phụ lục II", title="", text=LONG_APPENDIX, order_index=1),
    ]
    chunks = chunk_document(parsed, raw_doc(), max_article_chars=100)
    appendix = [c for c in chunks if c.level == "appendix"]

    first = appendix[0]
    assert first.chunk_id == "139264:pl1" and first.parent_id is None
    assert first.metadata.appendix_label == "Phụ lục I"
    assert first.metadata.article_number is None
    assert first.context_string == "Bộ luật Lao động > Phụ lục I. DANH MỤC"
    assert first.citation.startswith("Phụ lục I Bộ luật Lao động")
    assert first.position > max(c.position for c in chunks if c.level != "appendix")

    # Phụ lục dài bị cắt theo đoạn, các phần cùng trỏ về một id phụ lục
    pieces = appendix[1:]
    assert len(pieces) > 1 and all(len(p.text) <= 100 for p in pieces)
    assert {p.parent_id for p in pieces} == {"139264:pl2"}
    assert "\n".join(p.text for p in pieces) == LONG_APPENDIX


def test_repeated_article_and_clause_numbers_get_unique_chunk_ids():
    from lawrag.processing.parser import ParsedArticle, ParsedClause

    parsed = parse_document(raw_doc())
    clauses = [ParsedClause(number="1", text="1. " + "x" * 50, order_index=i) for i in range(3)]
    parsed.articles = [
        ParsedArticle(number="1", title="", text="y" * 200, order_index=0, clauses=clauses),
        ParsedArticle(number="1", title="", text="Điều 1.", order_index=1),
    ]
    ids = [c.chunk_id for c in chunk_document(parsed, raw_doc(), max_article_chars=100)]
    assert len(ids) == len(set(ids))
    assert ids == ["139264:1:1", "139264:1:1@1", "139264:1:1@2", "139264:1@1"]


def test_a_single_line_longer_than_the_limit_is_cut_at_sentences_then_spaces():
    from lawrag.processing.chunker import split_paragraphs

    long_line = "Câu một rất dài. " * 300 + "x" * 50  # một dòng ~5.150 ký tự, không xuống dòng
    pieces = split_paragraphs(long_line.strip(), 1000)
    assert len(pieces) > 1 and all(len(p) <= 1000 for p in pieces)
    assert "".join(pieces).replace(" ", "") == long_line.strip().replace(" ", "")

    no_space = "y" * 2500
    assert [len(p) for p in split_paragraphs(no_space, 1000)] == [1000, 1000, 500]


def test_lead_text_before_the_first_clause_becomes_its_own_chunk():
    # Đoạn dẫn và các điểm đứng trước khoản 1 trước đây không vào chunk nào
    body = """
    <div>Điều 3. Đối tượng áp dụng</div>
    <div>Người lao động thuộc một trong các trường hợp sau:</div>
    <div>a) Nam từ đủ 60 tuổi trở lên;</div>
    <div>1. Khoản một.</div>
    <div>2. Khoản hai.</div>
    """
    doc = raw_doc(documentContent={"content": f"<html><body>{body}</body></html>"})
    parsed = parse_document(doc)
    chunks = chunk_document(parsed, doc, max_article_chars=10)
    assert [c.chunk_id for c in chunks] == ["139264:3:dau", "139264:3:1", "139264:3:2"]
    lead = chunks[0]
    assert (
        lead.text
        == "Người lao động thuộc một trong các trường hợp sau:\na) Nam từ đủ 60 tuổi trở lên;"
    )
    assert lead.parent_id == "139264:3" and lead.metadata.clause_number is None
    assert "Điều 3. Đối tượng áp dụng" in lead.context_string
    body_lines = parsed.articles[0].text.split("\n")[1:]
    assert all(any(line in c.text for c in chunks) for line in body_lines)


def test_no_lead_chunk_when_the_first_clause_follows_the_heading():
    doc = raw_doc()
    chunks = chunk_document(parse_document(doc), doc, max_article_chars=10)
    assert not any(c.chunk_id.endswith(":dau") for c in chunks)
