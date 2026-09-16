"""Bốn tool tra cứu trên SQLite đã nạp bằng loader: get_document, status, related, definition."""

from __future__ import annotations

from lawrag.tools.get_document import GetDocumentInput, get_document
from lawrag.tools.get_document_status import GetDocumentStatusInput, get_document_status
from lawrag.tools.get_related_documents import GetRelatedDocumentsInput, get_related_documents
from lawrag.tools.lookup_definition import LookupDefinitionInput, lookup_definition

# --- get_document -----------------------------------------------------------


def test_get_document_theo_so_hieu_va_so_dieu(ctx) -> None:
    out = get_document(ctx, GetDocumentInput(ref="45/2019/QH14", article_number="3"))
    assert out.found and out.document.doc_id == "139264"
    assert len(out.passages) == 1
    p = out.passages[0]
    assert p.chunk_id == "139264:3" and p.article_title == "Giải thích từ ngữ"
    assert p.citation == "Điều 3 Bộ luật Lao động 45/2019/QH14"
    assert "Người lao động" in p.text


def test_get_document_doc_dieu_va_khoan_tu_ref(ctx) -> None:
    out = get_document(ctx, GetDocumentInput(ref="Khoản 1 Điều 3 Bộ luật Lao động"))
    assert out.found and [p.level for p in out.passages] == ["clause", "article"]
    assert out.passages[0].clause_number == "1" and out.passages[0].chunk_id == "139264:3:1"

    no_parent = get_document(
        ctx,
        GetDocumentInput(ref="139264", article_number="3", clause_number="1", include_parent=False),
    )
    assert [p.level for p in no_parent.passages] == ["clause"]


def test_get_document_khong_neu_dieu_thi_tra_muc_luc(ctx) -> None:
    out = get_document(ctx, GetDocumentInput(ref="Bộ luật Lao động"))
    assert out.found and out.passages == []
    assert [a.number for a in out.table_of_contents] == ["3"]
    assert "article_number" in out.message


def test_get_document_ten_mo_ho_tra_ung_vien(ctx) -> None:
    out = get_document(ctx, GetDocumentInput(ref="Luật"))
    assert not out.found and {c.doc_id for c in out.candidates} == {"139264", "175027"}
    # Văn bản còn hiệu lực đứng trước văn bản hết hiệu lực
    assert out.candidates[0].doc_id == "139264"


def test_get_document_khong_thay_thi_goi_y_check_source(ctx) -> None:
    out = get_document(ctx, GetDocumentInput(ref="Nghị định 999/2030/NĐ-CP"))
    assert not out.found and out.candidates == [] and "check_source" in out.message

    missing_article = get_document(ctx, GetDocumentInput(ref="139264", article_number="999"))
    assert missing_article.found and missing_article.passages == []
    assert "không có Điều 999" in missing_article.message


def test_get_document_so_hieu_thieu_ky_hieu(ctx) -> None:
    out = get_document(ctx, GetDocumentInput(ref="45/2019"))
    assert out.found and out.document.doc_num == "45/2019/QH14"


# --- get_document_status ----------------------------------------------------


def test_status_tra_hieu_luc_su_kien_va_van_ban_sua_doi(ctx) -> None:
    out = get_document_status(ctx, GetDocumentStatusInput(ref="139264", article_number="35"))
    assert out.found and out.document.eff_status_code == "HHL1P"
    assert out.document.eff_status_name == "Hết hiệu lực một phần"
    # Sự kiện từ history ghi "Khoản 2, Điều 35"
    history_events = [e for e in out.events if e.source == "history"]
    assert history_events and history_events[0].article_id == "139264:35"
    # Luật Nhà giáo sửa đổi BLLĐ nhưng chưa nạp vào kho
    assert [r.doc_id for r in out.amended_by] == ["179262"]
    assert out.amended_by[0].in_corpus is False
    assert out.replaced_by == [] and "không có Điều 35" in out.message


def test_status_bao_mau_thuan_hieu_luc(ctx) -> None:
    out = get_document_status(ctx, GetDocumentStatusInput(ref="Luật Bảo hiểm xã hội"))
    assert out.found and out.document.validity_conflict is True
    assert "mâu thuẫn" in out.message
    assert [r.doc_id for r in out.replaced_by] == ["179273"]


def test_status_cap_dieu_khi_dieu_co_trong_kho(ctx) -> None:
    out = get_document_status(ctx, GetDocumentStatusInput(ref="139264", article_number="3"))
    assert out.article is not None and out.article.article_number == "3"
    assert out.article.effective_status == "expired_partial"  # theo cấp văn bản


# --- get_related_documents --------------------------------------------------


def test_related_huong_dan_chieu_vao_cua_luat(ctx) -> None:
    out = get_related_documents(
        ctx, GetRelatedDocumentsInput(ref="139264", relation="guidance", direction="in")
    )
    assert out.found and [r.doc_id for r in out.related] == ["152668"]
    r = out.related[0]
    assert r.relation_code == 9 and r.direction == "in" and r.in_corpus is False
    assert "chưa nạp" in out.message


def test_related_all_both_gom_ca_hai_chieu(ctx) -> None:
    out = get_related_documents(ctx, GetRelatedDocumentsInput(ref="139264"))
    assert {(r.doc_id, r.relation_code) for r in out.related} == {("152668", 9), ("179262", 10)}

    outward = get_related_documents(ctx, GetRelatedDocumentsInput(ref="139264", direction="out"))
    assert outward.related == []


def test_related_khong_thay_van_ban(ctx) -> None:
    out = get_related_documents(ctx, GetRelatedDocumentsInput(ref="0"))
    assert not out.found and "không thấy" in out.message


# --- lookup_definition ------------------------------------------------------


def test_definition_khop_dung_khong_phan_biet_dau_va_hoa(ctx) -> None:
    out = lookup_definition(ctx, LookupDefinitionInput(term="NGUOI LAO DONG"))
    assert out.found and out.definitions[0].exact
    d = out.definitions[0]
    assert d.term == "Người lao động" and d.doc_id == "139264"
    assert d.citation == "Khoản 1 Điều 3 Bộ luật Lao động 45/2019/QH14"
    assert d.eff_effect == "expired_partial"


def test_definition_chua_chuoi_khi_khong_khop_dung(ctx) -> None:
    out = lookup_definition(ctx, LookupDefinitionInput(term="lao động"))
    assert out.found and not out.definitions[0].exact and "chứa chuỗi" in out.message


def test_definition_gioi_han_theo_van_ban_va_khong_thay(ctx) -> None:
    assert (
        lookup_definition(ctx, LookupDefinitionInput(term="người lao động", doc_id="175027")).found
        is False
    )
    out = lookup_definition(ctx, LookupDefinitionInput(term="hợp đồng điện tử"))
    assert not out.found and "search_legal" in out.message
