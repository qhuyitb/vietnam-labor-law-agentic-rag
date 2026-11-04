"""Tool get_document_status trên kho mẫu SQLite: ba lớp hiệu lực, sự kiện, văn bản tác động."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy.orm import Session
from tests.tools.fakes import make_context

from lawrag.storage.models import ArticleStatus, DocRelation, Document
from lawrag.tools import get_document_status as status_module
from lawrag.tools.get_document_status import GetDocumentStatusInput, get_document_status


@pytest.fixture(scope="module")
def ctx():
    return make_context()


def call(ctx, ref, **kw):
    return get_document_status(ctx, GetDocumentStatusInput(ref=ref, **kw))


def test_superseded_document_keeps_the_source_status_but_says_who_replaced_it(ctx):
    r = call(ctx, "27/2014/NĐ-CP")
    assert r.found and r.status == "superseded"
    assert r.document.eff_effect == "in_force"  # nguồn ghi, giữ nguyên
    assert [d.doc_num for d in r.replaced_by] == ["145/2020/NĐ-CP"]
    assert r.replaced_by[0].in_corpus
    assert "145/2020/NĐ-CP (có hiệu lực từ 2021-02-01) thay thế" in r.message
    assert "CHÚ Ý" in r.message  # nguồn mâu thuẫn thì phải nói ra


def test_every_article_of_a_superseded_document_is_dead(ctx):
    r = call(ctx, "27/2014/NĐ-CP", article_number="5")
    assert r.provisions[0].effective_status == "superseded"


def test_amending_document_outside_the_corpus_has_a_link_and_the_diagram_name(ctx):
    r = call(ctx, "45/2019/QH14")
    [amender] = r.amended_by
    assert not amender.in_corpus and amender.eff_from is None
    # tên, số hiệu lấy từ external_documents (q3-06: trước chỉ có id)
    assert amender.doc_num == "28/2018/QH14" and amender.title.startswith("Luật số 28/2018")
    assert amender.source_url.endswith("179262")
    assert r.replaced_by == [] and r.repealed_by == []
    # cạnh hướng dẫn (mã 9) không phải cạnh hiệu lực
    assert all(d.reference_type != 9 for d in r.amended_by + r.replaced_by + r.repealed_by)


def test_article_status_reports_dead_clauses_and_events(ctx):
    r = call(ctx, "Điều 35 45/2019/QH14")
    [p] = r.provisions
    assert p.expired_clauses == ["2"] and p.effective_status == "expired_partial"
    [e] = r.events
    assert e.provision_text == "Khoản 2, Điều 35" and e.effect == "expired_total"
    assert e.event_date.isoformat() == "2022-01-01"


def test_clause_status_follows_the_clause(ctx):
    r = call(ctx, "45/2019/QH14", article_number="35", clause_number="2")
    assert r.provisions[0].effective_status == "expired_total"


def test_internal_clause_id_resolves_the_document_and_article(ctx):
    r = call(ctx, "139264:35:2")
    [p] = r.provisions
    assert (p.article_number, p.clause_number, p.effective_status) == ("35", "2", "expired_total")


def test_unknown_article_is_reported(ctx):
    r = call(ctx, "Điều 999 45/2019/QH14")
    assert r.found and r.provisions == [] and "không có Điều 999" in r.message


def test_unknown_document_points_to_check_source(ctx):
    r = call(ctx, "999/2099/NĐ-CP")
    assert not r.found and "check_source" in r.message


def test_partial_number_lists_candidates(ctx):
    r = call(ctx, "145/2020")
    assert not r.found and len(r.candidates) == 2


def test_clause_that_does_not_exist_is_reported_with_the_article_status(ctx):
    r = call(ctx, "45/2019/QH14", article_number="25", clause_number="9")
    assert not r.found
    [p] = r.provisions
    assert p.clause_number is None and p.article_number == "25"
    assert "không có Khoản 9" in r.message and "1, 2" in r.message


def test_internal_clause_id_reads_the_clause_number_from_the_table_not_the_id(ctx):
    [p] = call(ctx, "139264:24:idx1").provisions
    assert (p.article_number, p.clause_number) == ("24", "1")


def test_events_keep_the_newest_and_say_when_cut(monkeypatch):
    ctx = make_context()
    with Session(ctx.engine) as s, s.begin():
        s.add(
            ArticleStatus(
                doc_id="139264",
                article_id="139264:35",
                provision_text="Khoản 1, Điều 35",
                status_code="HHL1P3",
                effect="expired_total",
                event_date=date(2020, 1, 1),
                source="history",
            )
        )
    monkeypatch.setattr(status_module, "MAX_EVENTS", 1)
    r = call(ctx, "Điều 35 45/2019/QH14")
    [e] = r.events
    assert e.event_date.isoformat() == "2022-01-01"
    assert "1/2 sự kiện" in r.message


def test_repeal_edge_without_superseded_is_still_spelled_out():
    """Văn bản bãi bỏ nằm ngoài kho nên pipeline không suy ra superseded; message vẫn phải nói."""
    ctx = make_context()
    with Session(ctx.engine) as s, s.begin():
        s.add(
            DocRelation(
                source_doc_id="888888",
                target_doc_id="152668",
                reference_type=1,
                label_vi="Văn bản bị bãi bỏ",
                group="genealogy",
            )
        )
    r = call(ctx, "145/2020/NĐ-CP")
    assert r.status == "expired_partial"
    assert "bãi bỏ hoặc thay thế" in r.message and "ngoài kho" in r.message


def test_replacer_that_was_itself_replaced_points_to_the_end_of_the_chain():
    """73/2014 ← 29/2019 ← 145/2020: báo cả văn bản cuối chuỗi, không chỉ văn bản đã chết ở giữa."""
    ctx = make_context()
    with Session(ctx.engine) as s, s.begin():
        s.add(Document(doc_id="500", doc_num="500/2013/NĐ-CP", title="Nghị định 500/2013"))
        s.get(Document, "500").superseded_by_doc_id = "34095"  # 27/2014 đã bị 145/2020 thay
    r = call(ctx, "500/2013/NĐ-CP")
    assert r.status == "superseded"
    # Không có cạnh mã 12 (superseded suy từ câu chữ, deviation #50) vẫn phải nêu số hiệu, không nêu id:
    # lượt q3-12 ngày 26/10 nhận "Đã bị 183939 thay thế" rồi đoán id khác để gọi get_document
    assert "Đã bị 27/2014/NĐ-CP" in r.message and "34095" not in r.message
    assert "27/2014/NĐ-CP → 145/2020/NĐ-CP" in r.message
    assert "đang áp dụng là 145/2020/NĐ-CP" in r.message


def test_validity_hint_vao_thong_diep_va_document_info():
    context = make_context()
    with Session(context.require_engine()) as session:
        doc = session.get(Document, "152668")
        doc.validity_hint = "145/2020/NĐ-CP có thể đã được thay bởi X"
        session.commit()
    r = call(context, "145/2020/NĐ-CP")
    assert r.document.validity_hint == "145/2020/NĐ-CP có thể đã được thay bởi X"
    assert "CẦN KIỂM: 145/2020/NĐ-CP có thể đã được thay bởi X." in r.message


def test_ghi_chu_mau_thuan_doi_id_thanh_so_hieu():
    """Lượt q3-12 ngày 26/10: Agent đọc "(139094)" trong ghi chú mâu thuẫn và "superseded_by_doc_id"."""
    context = make_context()
    with Session(context.engine) as s, s.begin():
        doc = s.get(Document, "34095")
        doc.validity_conflict = True
        doc.validity_conflict_note = (
            "ghi còn hiệu lực nhưng đã có văn bản bãi bỏ hoặc thay thế (152668, 999999)"
        )
    r = call(context, "27/2014/NĐ-CP")
    assert "(145/2020/NĐ-CP, 999999)" in r.message  # id ngoài kho giữ nguyên
    assert r.document.validity_conflict_note.endswith("(145/2020/NĐ-CP, 999999)")
    assert r.document.superseded_by_doc_num == "145/2020/NĐ-CP"


# --- Điều hiệu lực trả kèm làm căn cứ trích dẫn (buổi đo 01/11: q3-18 chép nhãn hiệu lực làm quote) ---


@pytest.fixture()
def effect_ctx():
    """Kho mẫu thêm Điều hiệu lực cho 27/2014 (đã bị 145/2020 thay) và 145/2020."""
    from lawrag.storage.models import Article

    ctx = make_context()
    with Session(ctx.engine) as s:
        s.add_all(
            [
                Article(
                    article_id="34095:12",
                    doc_id="34095",
                    number="12",
                    title="Hiệu lực thi hành",
                    text="Điều 12. Hiệu lực thi hành\nNghị định này có hiệu lực từ ngày 01 tháng 7 năm 2014.",
                    order_index=12,
                ),
                Article(
                    article_id="152668:124",
                    doc_id="152668",
                    number="124",
                    title="Điều khoản thi hành",
                    text=(
                        "Điều 124. Điều khoản thi hành\n1. Nghị định này có hiệu lực từ ngày 01 tháng"
                        " 02 năm 2021.\n2. Nghị định số 27/2014/NĐ-CP hết hiệu lực kể từ ngày Nghị"
                        " định này có hiệu lực."
                    ),
                    order_index=124,
                ),
                Article(
                    article_id="152668:123",
                    doc_id="152668",
                    number="123",
                    title="Điều khoản chuyển tiếp",
                    text="Điều 123. Điều khoản chuyển tiếp\nHợp đồng đã giao kết được tiếp tục thực hiện.",
                    order_index=123,
                ),
            ]
        )
        s.commit()
    return ctx


def test_tra_kem_dieu_hieu_luc_cua_van_ban_va_van_ban_thay_truc_tiep(effect_ctx):
    r = call(effect_ctx, "27/2014/NĐ-CP")
    assert [p.passage_id for p in r.passages] == ["34095:12", "152668:124"]
    assert r.passages[1].doc_num == "145/2020/NĐ-CP"
    assert "hết hiệu lực kể từ ngày" in r.passages[1].text


def test_dieu_khoan_thi_hanh_chi_tinh_khi_noi_dung_noi_ve_hieu_luc(effect_ctx):
    r = call(effect_ctx, "145/2020/NĐ-CP")
    assert [p.passage_id for p in r.passages] == ["152668:124"]


def test_van_ban_khong_co_dieu_hieu_luc_thi_khong_tra_doan(effect_ctx):
    r = call(effect_ctx, "45/2019/QH14", article_number="35")
    assert r.passages == [] and r.provisions


def test_doan_hieu_luc_di_vao_ngu_canh_cua_agent(effect_ctx):
    from lawrag.agent.toolbox import result_passages

    r = call(effect_ctx, "27/2014/NĐ-CP")
    assert [p.passage_id for p in result_passages(r)] == ["34095:12", "152668:124"]


def test_dieu_hieu_luc_chung_thang_dieu_hieu_luc_mot_phan(effect_ctx):
    from lawrag.storage.models import Article
    from lawrag.tools.get_document_status import effect_article

    with Session(effect_ctx.engine) as s:
        s.add_all(
            [
                Article(
                    article_id="139264:220",
                    doc_id="139264",
                    number="220",
                    title="Hiệu lực của Bộ luật",
                    text="Điều 220. Bộ luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2021.",
                    order_index=220,
                ),
                Article(
                    article_id="139264:221",
                    doc_id="139264",
                    number="221",
                    title="Hiệu lực đối với nơi sử dụng dưới 10 người lao động",
                    text="Điều 221. ...",
                    order_index=221,
                ),
            ]
        )
        s.commit()
        assert effect_article(s, "139264").article_id == "139264:220"
