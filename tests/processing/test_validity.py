"""Test suy hiệu lực cấp Điều và phát hiện mâu thuẫn trong dữ liệu của nguồn."""

from __future__ import annotations

from datetime import date

import pytest

from lawrag.processing.relations import build_relations
from lawrag.processing.validity import (
    article_statuses,
    build_validity,
    check_conflicts,
    parse_provision,
)

TODAY = date(2026, 9, 14)


def doc(**kw):
    base = {
        "id": "1",
        "docNum": "1/2020/NĐ-CP",
        "docType": {"name": "Nghị định"},
        "effStatus": {"code": "CHL", "name": "Còn hiệu lực"},
        "effFrom": "2020-01-01T00:00:00",
        "effTo": None,
    }
    base.update(kw)
    return base


def history(*rows):
    return {"id": "1", "history": list(rows)}


def row(content, *, created_by="Job", created="2021-01-01T00:00:00", source=None, provisions=None):
    return {
        "content": content,
        "createdBy": created_by,
        "createdDate": created,
        "sourceDocumentName": source,
        "expiryProvisions": provisions,
    }


def edges(*triples):
    return build_relations(
        [{"source": s, "target": t, "code": c, "seen_on": t} for s, t, c in triples]
    )


def test_parse_provision_reads_article_and_clause():
    assert parse_provision("Khoản 3, Điều 9, Mục 3, Chương II") == ("9", "3")
    assert parse_provision("Điều 5, Chương II") == ("5", None)
    assert parse_provision("Toàn bộ văn bản") == (None, None)


def test_expiry_provisions_become_article_level_rows():
    rows = article_statuses("1", history(row("HHL1P3", provisions="Khoản 3, Điều 9, Chương II")))
    assert len(rows) == 1
    assert rows[0].article_number == "9" and rows[0].clause_number == "3"
    assert rows[0].effect == "expired_total" and rows[0].source == "history"


def test_partial_code_means_the_named_provision_itself_is_dead():
    """HHL1P* nói về cả văn bản; Điều được nêu tên trong expiryProvisions là Điều đã hết hiệu lực."""
    rows = article_statuses("1", history(row("HHL1P3", provisions=["Điều 12, Chương III"])))
    assert rows[0].status_code == "HHL1P3"
    assert rows[0].effect == "expired_total"


def test_partial_code_with_plain_prefix_also_promotes_the_named_article():
    rows = article_statuses("1", history(row("HHL1P", provisions="Điều 12")))
    assert rows[0].effect == "expired_total"


@pytest.mark.parametrize("code", ["HHL1P1", "HHL1P2", "HHL1P4"])
def test_unverified_suffix_keeps_the_partial_effect(code):
    """Chữ số cuối HHL1P1/2/4 chưa kiểm chứng nghĩa, nên không coi Điều nêu tên là đã chết."""
    rows = article_statuses("1", history(row(code, provisions="Khoản 2, Điều 12")))
    assert rows[0].article_number == "12" and rows[0].clause_number == "2"
    assert rows[0].effect == "expired_partial"


def test_point_level_expiry_does_not_kill_the_whole_clause():
    """Dữ liệu thật (113253): "Điểm c, Khoản 1, Điều 5" chỉ chết một Điểm, Khoản 1 vẫn sống."""
    rows = article_statuses("1", history(row("HHL1P3", provisions="Điểm c, Khoản 1, Điều 5")))
    assert rows[0].article_number == "5" and rows[0].clause_number == "1"
    assert rows[0].effect == "expired_partial"


def test_point_level_expiry_without_a_clause_does_not_kill_the_article():
    rows = article_statuses("1", history(row("HHL1P3", provisions="Điểm a, Điều 5")))
    assert rows[0].article_number == "5" and rows[0].clause_number is None
    assert rows[0].effect == "expired_partial"


def test_partial_code_without_a_named_provision_stays_document_level():
    rows = article_statuses("1", history(row("HHL1P3")))
    assert rows[0].article_number is None
    assert rows[0].effect == "expired_partial"


def test_date_markers_and_free_text_rows_are_skipped():
    rows = article_statuses(
        "1", history(row("DATE_BH"), row("Cập nhật trạng thái hiệu lực từ X sang Y."), row("HHL"))
    )
    assert [r.status_code for r in rows] == ["HHL"]


def test_admin_rows_do_not_carry_a_legal_date():
    rows = article_statuses(
        "1", history(row("HHL", created_by="Admin", created="2025-12-24T00:00:00"))
    )
    assert rows[0].is_legal_date is False and rows[0].event_date is None


def test_clean_document_has_no_conflict():
    assert check_conflicts(doc(), history(row("DATE_HL")), edges(), today=TODAY) == []


def test_expired_without_a_killing_document_is_flagged():
    conflicts = check_conflicts(
        doc(effStatus={"code": "HHL"}, effTo="2024-01-01T00:00:00"), history(), edges(), today=TODAY
    )
    assert any("không có văn bản nào bãi bỏ hoặc thay thế" in c for c in conflicts)


def test_in_force_despite_a_replacing_document_is_flagged():
    conflicts = check_conflicts(doc(), history(), edges(("99", "1", 12)), today=TODAY)
    assert any("đã có văn bản bãi bỏ hoặc thay thế" in c for c in conflicts)


def test_replacement_scheduled_after_the_snapshot_is_not_a_conflict():
    # TT 17/2025/TT-BNV lúc snapshot 24/09/2026: bị thay thế, effTo 01/10/2026, nguồn ghi còn hiệu lực
    scheduled = doc(effTo="2026-10-01T00:00:00")
    replaced = edges(("99", "1", 12))
    assert check_conflicts(scheduled, history(), replaced, today=date(2026, 9, 24)) == []
    # Qua ngày effTo mà nguồn vẫn ghi còn hiệu lực thì cả hai phép kiểm cùng bắt
    late = check_conflicts(scheduled, history(), replaced, today=date(2026, 10, 2))
    assert any("đã có văn bản bãi bỏ hoặc thay thế" in c for c in late)
    assert any("đã qua" in c for c in late)


def test_expiry_date_in_the_past_while_still_in_force_is_flagged():
    conflicts = check_conflicts(doc(effTo="2024-01-01T00:00:00"), history(), edges(), today=TODAY)
    assert any("đã qua" in c for c in conflicts)


def test_a_law_that_dies_within_months_is_flagged_as_suspicious():
    """Đúng ca Luật Bảo hiểm xã hội 41/2024: hiệu lực 01/7/2025, nguồn ghi hết hiệu lực 01/01/2026."""
    conflicts = check_conflicts(
        doc(
            id="175027",
            docNum="41/2024/QH15",
            docType={"name": "Luật"},
            effStatus={"code": "HHL"},
            effFrom="2025-07-01T00:00:00",
            effTo="2026-01-01T00:00:00",
        ),
        history(),
        edges(("179273", "175027", 12)),
        today=TODAY,
    )
    assert any("nghi nhập sai loại quan hệ" in c for c in conflicts)


def test_history_saying_dead_while_status_says_otherwise_is_review_note_not_conflict():
    """Đúng ca Bộ luật Lao động 2019: từng bị ghi hết hiệu lực toàn bộ rồi sửa lại.

    Trạng thái hiện tại khớp cạnh quan hệ nên không gắn cờ mâu thuẫn (cờ này hiện thành ghi chú
    "cần kiểm lại" trên văn bản trung tâm ở khoảng 60% câu hỏi), chỉ ghi để người duyệt xem."""
    args = (
        doc(effStatus={"code": "HHL1P"}),
        history(row("HHL", created_by="Admin", provisions="Toàn bộ văn bản")),
        edges(("99", "1", 10)),
    )
    assert check_conflicts(*args, today=TODAY) == []
    report = build_validity(*args, today=TODAY)
    assert not report.has_conflict
    assert any("từng ghi hết hiệu lực toàn bộ" in n for n in report.review_notes)


def test_build_validity_adds_edge_based_rows_with_their_own_source():
    report = build_validity(
        doc(effStatus={"code": "HHL1P"}),
        history(row("HHL1P3", provisions="Điều 9")),
        edges(("99", "1", 10)),
        today=TODAY,
    )
    sources = {r.source for r in report.statuses}
    assert sources == {"history", "amending_edge"}
    edge_row = next(r for r in report.statuses if r.source == "amending_edge")
    assert edge_row.source_doc_id == "99" and edge_row.is_legal_date is False


def test_replaced_document_is_superseded_only_when_the_replacer_is_live_in_the_corpus():
    from lawrag.processing.validity import superseded_by

    rel = edges(("152668", "1", 12))  # 152668 thay thế văn bản 1
    assert superseded_by(doc(), rel, {"1": "in_force", "152668": "in_force"}) == "152668"
    assert superseded_by(doc(), rel, {"1": "in_force", "152668": "expired_partial"}) == "152668"
    # văn bản thay thế không có trong kho, hoặc chính nó đã hết hiệu lực: không đủ tin để loại
    assert superseded_by(doc(), rel, {"1": "in_force"}) is None
    assert superseded_by(doc(), rel, {"1": "in_force", "152668": "expired_total"}) is None


def test_repeal_edge_does_not_supersede_because_it_may_be_partial():
    from lawrag.processing.validity import superseded_by

    rel = edges(("175025", "1", 1))
    assert superseded_by(doc(), rel, {"1": "in_force", "175025": "in_force"}) is None


def test_scheduled_expiry_is_not_superseded_yet():
    from lawrag.processing.validity import superseded_by

    rel = edges(("2", "1", 12))
    later = doc(effTo="2026-12-01T00:00:00")
    assert superseded_by(later, rel, {"1": "in_force", "2": "in_force"}, today=TODAY) is None


def test_build_validity_only_infers_superseded_when_given_the_corpus():
    rel = edges(("2", "1", 12))
    assert build_validity(doc(), history(), rel).superseded_by_doc_id is None
    report = build_validity(
        doc(), history(), rel, corpus_effects={"1": "in_force", "2": "in_force"}
    )
    assert report.superseded_by_doc_id == "2"


def test_document_the_source_already_marks_dead_is_not_given_a_replacer():
    """Luật BHXH 41/2024: nguồn ghi hết hiệu lực và có cạnh mã 12 sai tới Luật Việc làm 2025."""
    from lawrag.processing.validity import superseded_by

    rel = edges(("2", "1", 12))
    assert superseded_by(doc(), rel, {"1": "expired_total", "2": "in_force"}) is None
    assert superseded_by(doc(), rel, {"2": "in_force"}) is None  # không biết trạng thái thì thôi


def test_law_41_gateway_full_expiry_is_overridden_but_scoped_article_event_survives():
    raw_doc = doc(
        id="175027",
        docNum="41/2024/QH15",
        effStatus={"code": "HHL", "name": "Hết hiệu lực toàn bộ", "id": "bad-status-id"},
        effFrom="2025-07-01T00:00:00",
        effTo="2026-01-01T00:00:00",
    )
    history_rows = history(
        row("HHL", created_by="Admin", provisions="Toàn bộ văn bản"),
        row("HHL", created_by="Admin", provisions=["Toàn bộ văn bản"]),
        row("HHL1P3", provisions="Điều 12"),
    )

    report = build_validity(raw_doc, history_rows, edges(("179273", "175027", 12)))

    assert report.eff_status_code == "CHL"
    assert report.superseded_by_doc_id is None
    assert len(report.statuses) == 1
    assert report.statuses[0].article_number == "12"
    assert report.statuses[0].effect == "expired_total"
    assert raw_doc["effStatus"]["code"] == "HHL"  # không sửa raw tại chỗ
    assert raw_doc["effTo"] == "2026-01-01T00:00:00"


def test_mutual_replacement_edges_cancel_out():
    """Hai văn bản còn sống có cạnh mã 12 trỏ vào nhau là nguồn nhập sai: không loại bên nào."""
    from lawrag.processing.validity import superseded_by

    rel = edges(("2", "1", 12), ("1", "2", 12))
    assert superseded_by(doc(), rel, {"1": "in_force", "2": "in_force"}) is None


def test_replacer_issued_before_the_replaced_document_is_not_trusted():
    from lawrag.processing.validity import superseded_by

    rel = edges(("2", "1", 12))
    effects = {"1": "in_force", "2": "in_force"}
    mine = doc(issueDate="2020-01-01T00:00:00")
    older = {"2": date(2015, 1, 1)}
    newer = {"2": date(2021, 1, 1)}
    assert superseded_by(mine, rel, effects, issue_dates=older) is None
    assert superseded_by(mine, rel, effects, issue_dates=newer) == "2"
    # thiếu ngày ở một bên thì giữ cách cũ: tin cạnh
    assert superseded_by(doc(effFrom=None), rel, effects, issue_dates=older) == "2"
    assert superseded_by(mine, rel, effects, issue_dates={}) == "2"


# ---- quan hệ đọc từ câu chữ và cảnh báo B, C (deviation #50) --------------------------------


def text_rel(source, target, kind="expire", provisions=(), evidence=""):
    from lawrag.processing.text_relations import TextRelation

    return TextRelation(
        source_doc_id=source,
        target_doc_id=target,
        kind=kind,
        target_num=target,
        provisions=provisions,
        evidence=evidence,
    )


def test_cau_chu_cua_van_ban_moi_thay_canh_bi_thieu() -> None:
    from lawrag.processing.validity import superseded_by

    effects = {"1": "in_force", "2": "in_force"}
    assert superseded_by(doc(), [], effects, text_relations=[text_rel("2", "1")]) == "2"
    # văn bản nói câu đó chưa có hiệu lực, hay ban hành trước văn bản này: không tin
    assert (
        superseded_by(
            doc(),
            [],
            {"1": "in_force", "2": "not_yet_in_force"},
            text_relations=[text_rel("2", "1")],
        )
        is None
    )
    dates = {"1": date(2020, 1, 1), "2": date(2019, 1, 1)}
    assert (
        superseded_by(
            doc(issueDate="2020-01-01"),
            [],
            effects,
            issue_dates=dates,
            text_relations=[text_rel("2", "1")],
        )
        is None
    )
    # bãi bỏ một phần hay "trừ ..." không loại cả văn bản
    partial = text_rel("2", "1", "repeal_provisions", (("5", None),))
    assert (
        superseded_by(
            doc(), [], effects, text_relations=[partial, text_rel("2", "1", "whole_except")]
        )
        is None
    )


def test_di_theo_chuoi_thay_the_toi_van_ban_cuoi() -> None:
    """122/2015 ← 153/2016 (đã chết) ← 141/2017 (nguồn ghi còn, nhưng bị 157/2018 thay mã 12)."""
    from lawrag.processing.validity import superseded_by

    effects = {"1": "in_force", "2": "expired_total", "3": "in_force", "4": "in_force"}
    rel = edges(("4", "3", 12))
    texts = [text_rel("2", "1"), text_rel("3", "2")]
    assert superseded_by(doc(), rel, effects, text_relations=texts) == "4"
    # cạnh mã 12 cũng trả văn bản cuối chuỗi
    assert superseded_by(doc(id="3"), rel, effects) == "4"


def test_bai_bo_dieu_khoan_thanh_hieu_luc_cap_dieu() -> None:
    texts = [text_rel("2", "1", "repeal_provisions", (("5", None), ("6", "2")))]
    report = build_validity(
        doc(),
        history(),
        [],
        corpus_effects={"1": "in_force", "2": "in_force"},
        text_relations=texts,
    )
    rows = [(r.article_number, r.clause_number, r.effect, r.source) for r in report.statuses]
    assert rows == [("5", None, "expired_total", "text"), ("6", "2", "expired_total", "text")]
    assert report.superseded_by_doc_id is None


def test_ngay_het_hieu_luc_cap_dieu_tu_cau_chu() -> None:
    """Câu ghi ngày cụ thể thì lấy ngày đó; "kể từ ngày Nghị định này có hiệu lực" thì lấy ngày có
    hiệu lực của văn bản nói câu đó. Ngày suy ra nên `is_legal_date` vẫn False (review #133)."""
    dated = text_rel(
        "2",
        "1",
        "repeal_provisions",
        (("5", None),),
        evidence="Điều 5 Nghị định số 1/NĐ-CP hết hiệu lực kể từ ngày 01 tháng 7 năm 2025.",
    )
    relative = text_rel(
        "3",
        "1",
        "repeal_provisions",
        (("6", "2"),),
        evidence="Bãi bỏ khoản 2 Điều 6 Nghị định số 1/NĐ-CP kể từ ngày Nghị định này có hiệu lực.",
    )
    report = build_validity(
        doc(),
        history(),
        [],
        corpus_effects={"1": "in_force", "2": "in_force", "3": "in_force"},
        text_relations=[dated, relative],
        eff_froms={"2": date(2025, 3, 1), "3": date(2024, 1, 15)},
    )
    rows = [
        (r.article_number, r.event_date, r.is_legal_date)
        for r in report.statuses
        if r.source == "text"
    ]
    assert rows == [("5", date(2025, 7, 1), False), ("6", date(2024, 1, 15), False)]


def test_ngay_ghi_trong_cau() -> None:
    from lawrag.processing.validity import stated_from_date

    assert stated_from_date("hết hiệu lực kể từ ngày 01/7/2025.") == date(2025, 7, 1)
    assert stated_from_date("có hiệu lực từ ngày 15 tháng 01 nãm 2021") == date(2021, 1, 15)
    assert stated_from_date("kể từ ngày Nghị định này có hiệu lực thi hành") is None
    # ngày không có thật thì bỏ, không đoán
    assert stated_from_date("kể từ ngày 31/02/2025") is None


def corpus_doc(doc_id, title, issued, effect="in_force", **kw):
    from lawrag.processing.validity import CorpusDoc

    base = {
        "doc_id": doc_id,
        "doc_num": f"{doc_id}/NĐ-CP",
        "title": title,
        "doc_type": "Nghị định",
        "agency": "Chính phủ",
        "issue_date": issued,
        "effect": effect,
    }
    return CorpusDoc(**{**base, **kw})


def test_canh_bao_b_van_ban_cung_ten_ban_hanh_sau() -> None:
    from lawrag.processing.validity import validity_hints

    corpus = {
        "1": corpus_doc(
            "1",
            "Nghị định số 1/NĐ-CP Quy định mức lương tối thiểu vùng đối với người lao động làm việc theo hợp đồng lao động",
            date(2019, 1, 1),
        ),
        "2": corpus_doc(
            "2",
            "Nghị định số 2/NĐ-CP Quy định mức lương tối thiểu đối với người lao động làm việc theo hợp đồng lao động",
            date(2022, 6, 12),
        ),
        "3": corpus_doc(
            "3", "Nghị định số 3/NĐ-CP Quy định chi tiết về hợp đồng lao động", date(2023, 1, 1)
        ),
    }
    [hint] = validity_hints("1", [], corpus)
    assert hint.startswith("1/NĐ-CP có thể đã được thay bởi 2/NĐ-CP") and "12/06/2022" in hint
    assert validity_hints("2", [], corpus) == []
    # cùng một văn bản nguồn đăng hai id, khác cơ quan, hay văn bản mới đã chết: không cảnh báo
    twin = {**corpus, "2": corpus_doc("2", corpus["2"].title, date(2022, 6, 12), doc_num="1/NĐ-CP")}
    assert validity_hints("1", [], twin) == []
    other = {
        **corpus,
        "2": corpus_doc("2", corpus["2"].title, date(2022, 6, 12), agency="Bộ Tài chính"),
    }
    assert validity_hints("1", [], other) == []
    dead = {**corpus, "2": corpus_doc("2", corpus["2"].title, date(2022, 6, 12), superseded=True)}
    assert validity_hints("1", [], dead) == []


def test_canh_bao_b_bo_cap_da_soat_tay_la_nham() -> None:
    """QCVN bụi (02/2019/TT-BYT) và QCVN hóa chất (10/2019/TT-BYT) tên gần trùng nhưng khác đối tượng
    (soát 06/12): cặp này không gắn cờ B, cặp khác cùng tên vẫn gắn."""
    from lawrag.processing.validity import validity_hints

    title = "Thông tư ban hành Quy chuẩn kỹ thuật quốc gia giá trị giới hạn tiếp xúc cho phép tại nơi làm việc"
    corpus = {
        "137233": corpus_doc("137233", title, date(2019, 3, 21), doc_num="02/2019/TT-BYT"),
        "137239": corpus_doc("137239", title, date(2019, 6, 10), doc_num="10/2019/TT-BYT"),
    }
    assert validity_hints("137233", [], corpus) == []
    other = {**corpus, "x": corpus_doc("x", title, date(2020, 1, 1), doc_num="5/2020/TT-BYT")}
    [hint] = validity_hints("137233", [], other)
    assert "5/2020/TT-BYT" in hint


def test_canh_bao_c_huong_dan_van_ban_da_het_hieu_luc() -> None:
    from lawrag.processing.validity import validity_hints

    corpus = {
        "tt": corpus_doc(
            "tt", "Thông tư hướng dẫn Bộ luật Lao động 1994", date(1995, 4, 11), doc_type="Thông tư"
        ),
        "bl": corpus_doc(
            "bl", "Bộ luật Lao động", date(1994, 6, 23), effect="expired_total", doc_num=None
        ),
        "cc": corpus_doc("cc", "Nghị định căn cứ", date(1994, 1, 1), effect="expired_total"),
    }
    guide = edges(("tt", "bl", 9))
    [hint] = validity_hints("tt", guide, corpus)
    assert "hướng dẫn Bộ luật Lao động, nay đã hết hiệu lực" in hint
    # cạnh căn cứ ban hành (mã 3) không dùng: quá nhiễu
    assert validity_hints("tt", edges(("tt", "cc", 3)), corpus) == []
    # văn bản đã bị thay thế thì không cần cảnh báo nữa
    report = build_validity(
        doc(id="tt"),
        history(),
        guide + edges(("x", "tt", 12)),
        corpus_effects={"tt": "in_force", "x": "in_force"},
        corpus_docs=corpus,
    )
    assert report.superseded_by_doc_id == "x" and report.hints == []


def test_canh_bao_c_bo_qua_van_ban_cua_che_do_moi() -> None:
    """Cờ C là cho văn bản hướng dẫn cũ còn sót. Văn bản có hiệu lực từ ngày văn bản được hướng dẫn
    hết hiệu lực trở đi (69/2020/QH14 với 72/2006/QH11, 338/2025/NĐ-CP với Luật Việc làm 2013),
    hay chính nó thay văn bản đó (20/2021/TT-BLĐTBXH với 35/2017/TT-BLĐTBXH), là của chế độ mới."""
    from lawrag.processing.validity import validity_hints

    luat_cu = corpus_doc(
        "old", "Luật cũ", date(2006, 11, 29), effect="expired_total", eff_to=date(2022, 1, 1)
    )
    corpus = {
        "old": luat_cu,
        "new": corpus_doc("new", "Luật mới", date(2020, 11, 13), eff_from=date(2022, 1, 1)),
    }
    guide = edges(("new", "old", 9))
    assert validity_hints("new", guide, corpus) == []
    # có hiệu lực trước ngày văn bản kia chết: đúng là hướng dẫn cũ, vẫn cảnh báo
    early = {**corpus, "new": corpus_doc("new", "TT", date(2015, 1, 1), eff_from=date(2015, 3, 1))}
    [hint] = validity_hints("new", guide, early)
    assert "nay đã hết hiệu lực" in hint
    # thiếu ngày ở một bên thì không suy, giữ cảnh báo như cũ
    no_date = {**corpus, "new": corpus_doc("new", "TT", date(2020, 11, 13))}
    assert len(validity_hints("new", guide, no_date)) == 1
    # văn bản đích bị thay (không có effTo) bởi chính văn bản đang xét: không cảnh báo
    replaced = {
        "old": corpus_doc("old", "TT cũ", date(2017, 1, 1), superseded=True, replaced_by="new"),
        "new": corpus_doc("new", "TT mới", date(2021, 12, 15)),
    }
    assert validity_hints("new", guide, replaced) == []
    by_other = {
        **replaced,
        "old": corpus_doc("old", "TT cũ", date(2017, 1, 1), superseded=True, replaced_by="x"),
    }
    assert len(validity_hints("new", guide, by_other)) == 1
    # còn hướng dẫn văn bản chết khác (văn bản cũ thật sự) thì vẫn cảnh báo, chỉ nêu văn bản đó
    both = {
        **corpus,
        "ancient": corpus_doc("ancient", "Luật rất cũ", date(1990, 1, 1), effect="expired_total"),
    }
    [hint] = validity_hints("new", guide + edges(("new", "ancient", 9)), both)
    assert "ancient/NĐ-CP" in hint and "old/NĐ-CP" not in hint


# ---- cạnh mã 12 mà câu chữ nói một phần; suy ngày hết hiệu lực (docs/notes/eff-to-review.md) ----


def test_canh_ma_12_ma_cau_chu_cung_van_ban_noi_mot_phan_thi_khong_thay_ca_van_ban() -> None:
    """74/2025/QH15 có cạnh mã 12 tới 38/2013/QH13 nhưng câu chữ chỉ bãi bỏ vài Điều."""
    from lawrag.processing.validity import superseded_by

    effects = {"1": "in_force", "2": "in_force"}
    rel = edges(("2", "1", 12))
    partial = [text_rel("2", "1", "repeal_provisions", (("5", None),))]
    assert superseded_by(doc(), rel, effects, text_relations=partial) is None
    assert (
        superseded_by(doc(), rel, effects, text_relations=[text_rel("2", "1", "whole_except")])
        is None
    )
    # chỉ sửa cụm từ, bãi bỏ một Điểm hay Phụ lục (TT 18/2023/TT-BCT với TT 12/2020/TT-BCT)
    assert (
        superseded_by(doc(), rel, effects, text_relations=[text_rel("2", "1", "partial")]) is None
    )
    # câu chữ cũng nói thay cả văn bản, hay không nhắc gì: tin cạnh như trước
    assert superseded_by(doc(), rel, effects, text_relations=[*partial, text_rel("2", "1")]) == "2"
    assert superseded_by(doc(), rel, effects) == "2"


def test_canh_ma_12_noi_mot_phan_khong_dung_khi_di_theo_chuoi() -> None:
    from lawrag.processing.validity import superseded_by

    effects = {"1": "in_force", "2": "in_force", "3": "in_force"}
    rel = edges(("2", "1", 12), ("3", "2", 12))
    partial = [text_rel("3", "2", "repeal_provisions", (("5", None),))]
    assert superseded_by(doc(), rel, effects, text_relations=partial) == "2"


def eff_to(**kw):
    from lawrag.processing.validity import inferred_eff_to

    return inferred_eff_to(**kw)


CHAIN_EFFECTS = {"1": "in_force", "2": "expired_total", "3": "in_force", "4": "in_force"}
CHAIN_FROM = {
    "1": date(2016, 1, 1),
    "2": date(2017, 1, 1),
    "3": date(2018, 1, 25),
    "4": date(2019, 1, 1),
}


def test_ngay_het_hieu_luc_la_ngay_van_ban_thay_truc_tiep_co_hieu_luc_khong_phai_cuoi_chuoi() -> (
    None
):
    """122/2015 ← 153/2016 ← 141/2017 ← 157/2018: `superseded_by` của 122/2015 là 157/2018, nhưng
    122/2015 hết hiệu lực ngày 153/2016 có hiệu lực."""
    texts = [text_rel("2", "1"), text_rel("3", "2")]
    rel = edges(("4", "3", 12))
    assert eff_to(
        doc=doc(effFrom="2016-01-01"),
        relations=rel,
        corpus_effects=CHAIN_EFFECTS,
        eff_froms=CHAIN_FROM,
        text_relations=texts,
        superseded="4",
    ) == (date(2017, 1, 1), "2")
    assert eff_to(
        doc=doc(id="3", effFrom="2018-01-25"),
        relations=rel,
        corpus_effects=CHAIN_EFFECTS,
        eff_froms=CHAIN_FROM,
        text_relations=texts,
        superseded="4",
    ) == (date(2019, 1, 1), "4")


def test_ngay_ghi_ro_trong_cau_chu_thang_ngay_co_hieu_luc_cua_van_ban_thay() -> None:
    """74/2024 Điều 4: 38/2022 hết hiệu lực "kể từ ngày 01 tháng 7 năm 2024"."""
    said = text_rel(
        "2",
        "1",
        evidence=(
            "Nghị định số 38/2022/NĐ-CP ngày 12 tháng 6 năm 2022 của Chính phủ quy định mức lương "
            "tối thiểu đối với người lao động hết hiệu lực kể từ ngày 01 tháng 7 năm 2024."
        ),
    )
    assert eff_to(
        doc=doc(effFrom="2022-07-01"),
        relations=[],
        corpus_effects={"1": "expired_total", "2": "in_force"},
        eff_froms={"1": date(2022, 7, 1), "2": date(2024, 6, 1)},
        text_relations=[said],
        superseded=None,
    ) == (date(2024, 7, 1), "2")


def test_khong_suy_khi_nguon_da_ghi_ngay_hoac_van_ban_con_song() -> None:
    kw = dict(
        relations=[],
        eff_froms=CHAIN_FROM,
        text_relations=[text_rel("2", "1")],
    )
    effects = {"1": "expired_total", "2": "in_force"}
    dated = doc(effFrom="2016-01-01", effTo="2016-12-31T00:00:00")
    assert eff_to(doc=dated, corpus_effects=effects, superseded=None, **kw) is None
    # nguồn ghi còn hiệu lực và pipeline không coi là bị thay: không đoán ngày chết
    live = {"1": "in_force", "2": "in_force"}
    assert eff_to(doc=doc(effFrom="2016-01-01"), corpus_effects=live, superseded=None, **kw) is None


def test_van_ban_nguon_ghi_het_hieu_luc_toan_bo_cung_duoc_suy_ngay() -> None:
    """`superseded_by` chỉ áp cho văn bản nguồn ghi còn sống; văn bản nguồn đã ghi chết thiếu
    `effTo` vẫn suy ngày từ văn bản thay trực tiếp."""
    assert eff_to(
        doc=doc(effFrom="2016-01-01"),
        relations=edges(("2", "1", 12)),
        corpus_effects={"1": "expired_total", "2": "expired_total"},
        eff_froms=CHAIN_FROM,
        text_relations=[],
        superseded=None,
    ) == (date(2017, 1, 1), "2")


def test_bo_van_ban_thay_co_hieu_luc_truoc_va_canh_khong_tin() -> None:
    effects = {"1": "expired_total", "2": "in_force", "3": "in_force"}
    froms = {"1": date(2016, 1, 1), "2": date(2015, 1, 1), "3": date(2020, 1, 1)}
    base = dict(
        doc=doc(effFrom="2016-01-01"), corpus_effects=effects, eff_froms=froms, superseded=None
    )
    # văn bản thay có hiệu lực trước chính văn bản này: bỏ, lấy văn bản kế tiếp
    assert eff_to(relations=edges(("2", "1", 12), ("3", "1", 12)), text_relations=[], **base) == (
        date(2020, 1, 1),
        "3",
    )
    # cạnh mã 12 mà câu chữ nói một phần, hay văn bản thay không có trong kho: không suy
    partial = [text_rel("3", "1", "repeal_provisions", (("5", None),))]
    assert eff_to(relations=edges(("3", "1", 12)), text_relations=partial, **base) is None
    assert eff_to(relations=edges(("9", "1", 12)), text_relations=[], **base) is None
    # câu chữ chỉ bãi bỏ vài Điều thì không phải văn bản thay
    assert eff_to(relations=[], text_relations=partial, **base) is None


def test_build_validity_ghi_ngay_suy_ra_vao_bao_cao() -> None:
    report = build_validity(
        doc(effFrom="2016-01-01"),
        history(),
        [],
        corpus_effects={"1": "in_force", "2": "in_force"},
        eff_froms={"1": date(2016, 1, 1), "2": date(2017, 1, 1)},
        text_relations=[text_rel("2", "1")],
    )
    assert report.superseded_by_doc_id == "2"
    assert (report.eff_to_inferred, report.eff_to_inferred_by) == (date(2017, 1, 1), "2")
    # không truyền eff_froms thì không suy, như trước
    plain = build_validity(
        doc(),
        history(),
        [],
        corpus_effects={"1": "in_force", "2": "in_force"},
        text_relations=[text_rel("2", "1")],
    )
    assert plain.eff_to_inferred is None and plain.eff_to_inferred_by is None


def test_van_ban_thay_truc_tiep_co_ca_khi_nguon_da_ghi_ngay_het() -> None:
    """38/2022 có `effTo` của nguồn nên không cần suy ngày, nhưng vẫn cần biết 74/2024 thay nó."""
    from lawrag.processing.validity import direct_replacer

    kw = dict(
        relations=[],
        corpus_effects={"1": "expired_total", "2": "in_force"},
        eff_froms={"1": date(2022, 7, 1), "2": date(2024, 7, 1)},
        text_relations=[text_rel("2", "1")],
        superseded=None,
    )
    dated = doc(effFrom="2022-07-01", effTo="2024-07-01T00:00:00")
    assert direct_replacer(doc=dated, **kw) == (date(2024, 7, 1), "2")
    assert eff_to(doc=dated, **kw) is None
    report = build_validity(
        dated,
        history(),
        [],
        **{k: kw[k] for k in ("corpus_effects", "eff_froms", "text_relations")},
    )
    assert report.replaced_directly_by == "2" and report.eff_to_inferred is None


def test_van_ban_thay_truc_tiep_thieu_ngay_hieu_luc_van_tra_id() -> None:
    from lawrag.processing.validity import direct_replacer

    assert direct_replacer(
        doc=doc(effFrom="2016-01-01"),
        relations=[],
        corpus_effects={"1": "expired_total", "2": "in_force"},
        eff_froms={"1": date(2016, 1, 1)},
        text_relations=[text_rel("2", "1")],
        superseded=None,
    ) == (None, "2")
