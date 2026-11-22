"""Node verify_citations: giữ trích dẫn đúng, loại trích dẫn sai kèm lý do, sinh lại tối đa một lần."""

from __future__ import annotations

from lawrag.agent.nodes.verify_citations import (
    CALC_UNCITED,
    NEXT_AFTER_PASS,
    NEXT_AFTER_REGENERATE,
    closest_line,
    quote_in_text,
    route_after_verify,
    verify_citations,
)
from lawrag.agent.state import Calculation, Citation, new_state
from lawrag.tools.base import Passage

ART_98 = (
    "Điều 98. Tiền lương làm thêm giờ, làm việc vào ban đêm\n"
    "1. Người lao động làm thêm giờ được trả lương được tính theo đơn giá tiền lương hoặc tiền "
    "lương thực trả theo công việc đang làm như sau:\n"
    "a) Vào ngày thường, ít nhất bằng 150%;\n"
    "b) Vào ngày nghỉ hằng tuần, ít nhất bằng 200%;\n"
    "c) Vào ngày nghỉ lễ, tết, ngày nghỉ có hưởng lương, ít nhất bằng 300% chưa kể tiền lương "
    "ngày lễ, tết, ngày nghỉ có hưởng lương đối với người lao động hưởng lương ngày.\n"
    "2. Người lao động làm việc vào ban đêm thì được trả thêm ít nhất bằng 30% tiền lương."
)
CLAUSE_46_1 = (
    "1. Khi hợp đồng lao động chấm dứt ... thì người sử dụng lao động có trách nhiệm trả trợ cấp "
    "thôi việc cho người lao động đã làm việc thường xuyên cho mình từ đủ 12 tháng trở lên, mỗi năm "
    "làm việc được trợ cấp một nửa tháng tiền lương."
)


def passage(passage_id: str, text: str, *, clause: str | None = None, **kw) -> Passage:
    doc_id, article = passage_id.split(":")[:2]
    title = "Bộ luật Lao động"
    citation = f"Điều {article} {title} 45/2019/QH14"
    return Passage(
        passage_id=passage_id,
        doc_id=doc_id,
        doc_num="45/2019/QH14",
        doc_title=title,
        level="clause" if clause else "article",
        article_number=article,
        clause_number=clause,
        citation=(f"Khoản {clause} " if clause else "") + citation,
        text=text,
        source_url=f"https://vbpl.vn/{doc_id}",
        **kw,
    )


CONTEXT = [
    passage("139264:98", ART_98),
    passage("139264:46:1", CLAUSE_46_1, clause="1"),
]


def cite(passage_id: str, quote: str, **kw) -> Citation:
    kw.setdefault("doc_id", passage_id.split(":")[0])
    return Citation(passage_id=passage_id, quote=quote, **kw)


def run(citations, answer="Theo Điều 98, làm thêm ngày thường ít nhất 150%.", regenerations=0):
    state = new_state("câu hỏi")
    state.update(
        context=CONTEXT, citations=citations, draft_answer=answer, regenerations=regenerations
    )
    out = verify_citations(state)
    state.update(out)
    return out, route_after_verify(state)


def test_correct_citation_is_verified_and_display_fields_come_from_context():
    out, route = run(
        [
            cite(
                "139264:98",
                "Vào ngày thường, ít nhất bằng 150%",
                clause_number="1",
                citation="BLLĐ điều 98 (LLM tự viết)",
                doc_num="sai",
            )
        ]
    )
    [c] = out["citations"]
    assert c.verified and c.reject_reason is None
    assert c.citation == "Khoản 1 Điều 98 Bộ luật Lao động 45/2019/QH14"
    assert (c.doc_num, c.source_url) == ("45/2019/QH14", "https://vbpl.vn/139264")
    assert out["rejected_citations"] == [] and out["warnings"] == []
    assert route == NEXT_AFTER_PASS


def test_quote_comparison_ignores_case_spacing_quotes_and_unicode_form():
    nfd = "VÀO NGÀY THƯỜNG,   ít nhất bằng 150%".replace("À", "À")
    assert quote_in_text(nfd, ART_98)
    assert quote_in_text("“mỗi năm làm việc được trợ cấp một nửa tháng tiền lương”", CLAUSE_46_1)


def test_quote_with_ellipsis_must_keep_the_order_of_its_parts():
    assert quote_in_text("Người lao động làm thêm giờ … ít nhất bằng 150%", ART_98)
    assert not quote_in_text("ít nhất bằng 150% ... Người lao động làm thêm giờ được", ART_98)


def test_long_quote_tolerates_small_copy_errors_but_never_a_changed_number():
    slightly_off = "mỗi năm làm việc đươc trợ cấp một nữa tháng tiền lương"
    assert quote_in_text(slightly_off, CLAUSE_46_1)
    wrong_number = "từ đủ 24 tháng trở lên, mỗi năm làm việc được trợ cấp một nửa tháng tiền lương"
    assert not quote_in_text(wrong_number, CLAUSE_46_1)


def test_short_quote_must_match_exactly():
    assert not quote_in_text("ít nhất bằng 250%", ART_98)
    assert not quote_in_text("ngày thường ít nhất bằg", ART_98)


def test_each_kind_of_wrong_citation_is_rejected_with_its_reason():
    out, _ = run(
        [
            cite("139264:99", "Vào ngày thường"),  # không có trong ngữ cảnh
            cite("139264:98", "Vào ngày thường", doc_id="999"),  # sai văn bản
            cite("139264:98", "Vào ngày thường", article_number="97"),  # sai Điều
            cite("139264:98", "Vào ngày thường", clause_number="5"),  # Điều 98 không có Khoản 5
            cite("139264:46:1", "mỗi năm làm việc", clause_number="2"),  # đoạn là Khoản 1
            cite("139264:98", ""),  # thiếu quote
            cite("139264:98", "ít nhất bằng 400%"),  # quote không có
        ]
    )
    assert out["citations"] == []
    reasons = [c.reject_reason for c in out["rejected_citations"]]
    assert len(reasons) == 7 and all(reasons)
    assert "không có trong ngữ cảnh" in reasons[0]
    assert "doc_id 999" in reasons[1]
    assert "Điều 97" in reasons[2]
    assert "Khoản 5" in reasons[3] and "Khoản 2" in reasons[4]
    assert "thiếu quote" in reasons[5] and "không khớp" in reasons[6]
    assert not any(c.verified for c in out["rejected_citations"])


def test_duplicates_are_kept_once():
    c = cite("139264:98", "Vào ngày thường, ít nhất bằng 150%")
    out, _ = run([c, c.model_copy(update={"quote": "vào ngày thường,  ít nhất bằng 150%"})])
    assert len(out["citations"]) == 1


def test_rejected_citation_sends_back_to_generate_once():
    bad = [cite("139264:98", "ít nhất bằng 400%")]
    out, route = run(bad, regenerations=0)
    assert route == NEXT_AFTER_REGENERATE
    assert out["warnings"] == []  # còn lượt sinh lại thì chưa cảnh báo

    out, route = run(bad, regenerations=1)  # generate đã sinh lại một lần
    assert route == NEXT_AFTER_PASS
    assert any("đã loại 1 trích dẫn" in w for w in out["warnings"])
    assert any("không còn trích dẫn nào" in w for w in out["warnings"])


def test_answer_without_any_citation_is_regenerated():
    _, route = run([], answer="Làm thêm giờ được trả ít nhất 150%.")
    assert route == NEXT_AFTER_REGENERATE
    _, route = run([], answer="")  # chưa có câu trả lời thì không có gì để sinh lại
    assert route == NEXT_AFTER_PASS


def test_partial_success_keeps_the_good_ones_after_the_last_regeneration():
    good = cite("139264:46:1", "mỗi năm làm việc được trợ cấp một nửa tháng tiền lương")
    bad = cite("139264:98", "ít nhất bằng 400%")
    out, route = run([good, bad], regenerations=1)
    assert [c.passage_id for c in out["citations"]] == ["139264:46:1"]
    assert route == NEXT_AFTER_PASS


def test_article_mentioned_but_not_in_context_only_warns():
    good = cite("139264:98", "Vào ngày thường, ít nhất bằng 150%")
    out, route = run([good], answer="Theo Điều 98 và Điều 107, làm thêm giờ được trả ít nhất 150%.")
    assert len(out["citations"]) == 1 and route == NEXT_AFTER_PASS
    assert out["warnings"] == ["câu trả lời nhắc Điều 107 không có trong ngữ cảnh đã truy xuất"]


def test_ly_do_loai_quote_noi_ro_kieu_loi_da_gap_o_buoi_do_25_10():
    """13/13 trích dẫn bị loại ngày 25/10 đúng passage_id nhưng quote bịa theo ba kiểu."""
    out, route = run(
        [
            cite("139264:98", "chưa rõ hiệu lực"),  # nhãn trong ngoặc của dòng tiêu đề
            cite(
                "139264:98", "luong * 0.05 với {'luong': 12000000.0} = 600000"
            ),  # dòng KẾT QUẢ TÍNH
            cite("139264:46:1", "Vào ngày thường, ít nhất bằng 150%"),  # quote của đoạn khác
            cite("139264:98", "ít nhất bằng 400%"),  # chép sai
        ]
    )
    reasons = [c.reject_reason for c in out["rejected_citations"]]
    assert all(r.startswith("quote không khớp nguyên văn của đoạn: ") for r in reasons)
    assert "dòng tiêu đề hoặc nhãn trong ngoặc" in reasons[0]
    assert "phép tính" in reasons[1]
    assert "quote có trong đoạn 139264:98, không phải đoạn 139264:46:1" in reasons[2]
    assert "chép đúng từng chữ" in reasons[3]
    assert route == NEXT_AFTER_REGENERATE


def test_quote_bo_chu_o_giua_thi_ly_do_kem_cau_gan_nhat_de_chep_lai():
    """Buổi đo 26/10, q5-10: quote bỏ cụm "ngày nghỉ có hưởng lương" giữa câu, sinh lại vẫn trượt."""
    quote = "vào ngày nghỉ lễ, tết, ít nhất bằng 300% đối với người lao động hưởng lương ngày."
    out, route = run([cite("139264:98", quote)])
    reason = out["rejected_citations"][0].reject_reason
    assert reason.startswith("quote không khớp nguyên văn của đoạn: chép đúng từng chữ")
    assert (
        'câu gần nhất trong đoạn: "c) Vào ngày nghỉ lễ, tết, ngày nghỉ có hưởng lương, ít nhất'
        in (reason)
    )
    assert route == NEXT_AFTER_REGENERATE


def test_closest_line_khong_goi_y_khi_khong_cau_nao_du_giong():
    assert closest_line("thời gian thử việc tối đa 180 ngày", ART_98) is None
    assert closest_line("Vào ngày thường, ít nhất bằng 150", ART_98) == (
        "a) Vào ngày thường, ít nhất bằng 150%;"
    )


def _calc(passage_id: str) -> Calculation:
    return Calculation(
        expression="luong_gio * 300% * so_gio",
        variables={"luong_gio": 60000, "so_gio": 2},
        passage_id=passage_id,
        doc_id=passage_id.split(":")[0],
        result_text="360000",
    )


def test_phep_tinh_dua_tren_doan_khong_duoc_trich_thi_sinh_lai():
    """26/10 tối, q5-10: tính theo Điều 98 BLLĐ nhưng chỉ trích văn bản khác có câu chữ trùng."""
    state = new_state("câu hỏi")
    other = cite("139264:46:1", "mỗi năm làm việc được trợ cấp một nửa tháng tiền lương")
    state.update(
        context=CONTEXT,
        citations=[other],
        draft_answer="Tiền lương làm thêm tối thiểu là 360.000 đồng.",
        calculations=[_calc("139264:98")],
    )
    out = verify_citations(state)
    assert [c.passage_id for c in out["citations"]] == ["139264:46:1"]
    assert [(c.passage_id, c.reject_reason) for c in out["rejected_citations"]] == [
        ("139264:98", CALC_UNCITED)
    ]
    state.update(out)
    assert route_after_verify(state) == NEXT_AFTER_REGENERATE
    # Hết lượt sinh lại: cảnh báo riêng, không đếm vào "đã loại"
    state.update(citations=[other], regenerations=1)
    warnings = verify_citations(state)["warnings"]
    assert warnings == ["câu trả lời không trích đoạn chứa công thức của phép tính: 139264:98"]


def test_phep_tinh_da_duoc_trich_dung_dieu_thi_khong_bao():
    state = new_state("câu hỏi")
    state.update(
        context=CONTEXT,
        citations=[cite("139264:98", "Vào ngày thường, ít nhất bằng 150%")],
        draft_answer="Theo Điều 98, ít nhất 150%.",
        calculations=[_calc("139264:98")],
    )
    out = verify_citations(state)
    assert out["rejected_citations"] == [] and len(out["citations"]) == 1


def test_phep_tinh_tro_id_khoan_cua_dieu_trong_ngu_canh_van_duoc_kiem():
    """26/10 tối, q5-08: calculate dùng `139264:98:1` trong khi ngữ cảnh có `139264:98`."""
    from lawrag.agent.state import passage_id_prefixes

    assert passage_id_prefixes("139264:98:1") == ["139264:98:1", "139264:98"]
    assert passage_id_prefixes("139264:98") == ["139264:98"]
    state = new_state("câu hỏi")
    other = cite("139264:46:1", "mỗi năm làm việc được trợ cấp một nửa tháng tiền lương")
    state.update(
        context=CONTEXT,
        citations=[other],
        draft_answer="360.000 đồng.",
        calculations=[_calc("139264:98:1")],
    )
    rejected = verify_citations(state)["rejected_citations"]
    assert [(c.passage_id, c.reject_reason) for c in rejected] == [("139264:98", CALC_UNCITED)]


def test_quote_trung_doan_khac_nhung_gan_cau_cua_doan_dang_trich_thi_noi_ca_hai():
    """26/10 tối, q5-10: quote bỏ chữ của Điều 98 tình cờ trùng nguyên văn một Nghị định khác."""
    from lawrag.agent.nodes.verify_citations import explain_quote_mismatch

    other = passage(
        "185562:22", "Điều 22. Chế độ làm thêm giờ\nVào ngày nghỉ lễ, tết, ít nhất bằng 300%."
    )
    quote = "vào ngày nghỉ lễ, tết, ít nhất bằng 300%"
    reason = explain_quote_mismatch(quote, CONTEXT[0], [*CONTEXT, other])
    assert "quote có trong đoạn 185562:22" in reason
    assert 'nếu cần trích đoạn 139264:98 thì chép đúng câu của nó: "c) Vào ngày nghỉ lễ' in reason


def test_closest_line_nhan_quote_ngan_trich_tu_cau_dai():
    assert closest_line("vào ngày nghỉ lễ, tết, ít nhất bằng 300%", ART_98).startswith(
        "c) Vào ngày nghỉ lễ, tết, ngày nghỉ có hưởng lương"
    )


def test_quote_chep_nhan_hieu_luc_khi_ten_van_ban_co_xuong_dong():
    """Trace q3-18 (26/10 tối): tên 88/2015/NĐ-CP có ký tự xuống dòng nên nhãn hiệu lực nằm ở dòng
    thứ hai của tiêu đề; lý do loại thành "quote là phép tính" và lượt sinh lại chép y hệt."""
    from datetime import date

    from lawrag.agent.nodes.verify_citations import explain_quote_mismatch

    title = (
        "Nghị định số 88/2015/NĐ-CP Sửa đổi, bổ sung một số điều của Nghị định số 95/2013/NĐ-CP \n"
        "của Chính phủ quy định xử phạt vi phạm hành chính trong lĩnh vực lao động"
    )
    amended = passage(
        "85953:1:13",
        "13. Sửa đổi, bổ sung Điều 17 như sau: phạt tiền từ 20.000.000 đồng đến 25.000.000 đồng.",
        clause="13",
        eff_effect="expired_total",
        eff_from=date(2015, 11, 25),
    ).model_copy(update={"doc_title": title, "citation": f"Khoản 13 Điều 1 {title} 88/2015/NĐ-CP"})
    quote = "văn bản có hiệu lực vào ngày 14/04/2020, nay văn bản đã hết hiệu lực"
    reason = explain_quote_mismatch(quote, amended, [amended], date(2020, 4, 14))
    assert "dòng tiêu đề hoặc nhãn" in reason and "phép tính" not in reason


def test_ngay_thang_va_so_hieu_trong_quote_khong_bi_coi_la_phep_tinh():
    from lawrag.agent.nodes.verify_citations import explain_quote_mismatch

    for quote in (
        "Nghị định này có hiệu lực thi hành kể từ ngày 15/04/2020",
        "thay thế Nghị định số 95/2013/NĐ-CP về xử phạt",
        # phân số của điều luật (q2-24 buổi đo 18/11: quote ghép hai đoạn bị báo "phép tính", lượt
        # sinh lại không được gợi ý câu nguyên văn gần nhất nên trượt tiếp, thành no_basis)
        "tháng lẻ ít hơn hoặc bằng 06 tháng được tính bằng 1/2 năm làm việc",
    ):
        assert "phép tính" not in explain_quote_mismatch(quote, CONTEXT[0], CONTEXT)
    # phép tính thật vẫn nhận ra
    for quote in (
        "60.000 * 2 * 300% = 360.000",
        "luong_gio * 300%",
        "60000 / 8 giờ",
        "luong * 1/2",
        "1/2 * luong",
    ):
        assert "phép tính" in explain_quote_mismatch(quote, CONTEXT[0], CONTEXT)


def test_quote_chep_nhan_hieu_luc_thi_ly_do_kem_cau_nguyen_van_ve_hieu_luc():
    """L8, buổi đo 01/11 (q3-16, q3-24): đã có đúng Điều hiệu lực nhưng quote chép nhãn hiệu lực, lượt
    sinh lại chép y hệt vì lý do loại không chỉ câu nào để chép."""
    from datetime import date

    from lawrag.agent.nodes.verify_citations import explain_quote_mismatch

    effect = passage(
        "27615:240",
        "Điều 240. Hiệu lực của Bộ luật lao động\n1. Bộ luật này có hiệu lực thi hành từ ngày 01 tháng "
        "05 năm 2013. Bộ luật Lao động ngày 23 tháng 6 năm 1994 hết hiệu lực.\n2. Kể từ ngày ...",
        eff_effect="expired_total",
        eff_from=date(2013, 5, 1),
    )
    reason = explain_quote_mismatch("văn bản đã hết hiệu lực", effect, [effect], date(2020, 12, 31))
    assert "dòng tiêu đề hoặc nhãn" in reason
    assert '"1. Bộ luật này có hiệu lực thi hành từ ngày 01 tháng 05 năm 2013.' in reason
    # Không có câu nói về hiệu lực thì gợi ý câu nguyên văn đầu tiên sau tên Điều
    plain = passage(
        "139264:98",
        "Điều 98. Tiền lương làm thêm giờ\n1. Vào ngày thường, ít nhất bằng 150%.",
        eff_effect="in_force",
    )
    reason = explain_quote_mismatch("còn hiệu lực", plain, [plain])
    assert '"1. Vào ngày thường, ít nhất bằng 150%."' in reason


def test_khop_lech_nho_khong_phu_thuoc_vi_tri_cau_trong_doan():
    """q5-10: cùng quote bỏ cụm giữa câu qua trên fixture Điều 98 nhưng trượt trên đoạn thật 995 ký
    tự, vì cửa sổ cũ trượt bước `len(quote) // 8`. Đẩy câu đi mọi độ lệch (khoảng trắng bị gộp khi chuẩn hóa nên đệm bằng chữ), kết quả phải như
    nhau."""
    quote = (
        "vào ngày nghỉ lễ, tết, ít nhất bằng 300% chưa kể tiền lương ngày lễ, tết, ngày nghỉ có "
        "hưởng lương đối với người lao động hưởng lương ngày"
    )
    filler = "Người sử dụng lao động bố trí làm thêm giờ phải được sự đồng ý của người lao động. "
    results = {quote_in_text(quote, filler * 6 + "a" * shift + " " + ART_98) for shift in range(24)}
    assert results == {True}
    # Lệch chạm chữ số vẫn bị loại ở mọi vị trí
    wrong = quote.replace("300%", "200%")
    assert {quote_in_text(wrong, filler * 6 + "a" * s + " " + ART_98) for s in range(24)} == {False}


# --- Bảng trường hợp đạt thì câu trả lời phải nêu con số kết quả (deviation #78) ---

from lawrag.agent.state import CalcTableResult  # noqa: E402

TABLE_CALC = Calculation(
    expression="luong_gio * 150% * so_gio",
    variables={"luong_gio": 50000, "so_gio": 2},
    passage_id="139264:98",
    doc_id="139264",
    result_text="150000",
)


def run_with_table(answer: str):
    state = new_state("câu hỏi")
    state.update(
        context=CONTEXT,
        citations=[cite("139264:98", "Vào ngày thường, ít nhất bằng 150%")],
        draft_answer=answer,
        regenerations=0,
        calculations=[TABLE_CALC],
        calc_table=CalcTableResult(
            status="verified", attempts=1, calculation=TABLE_CALC, unit="đồng"
        ),
    )
    out = verify_citations(state)
    state.update(out)
    return out, route_after_verify(state)


def test_bang_dat_ma_cau_tra_loi_khong_neu_con_so_thi_sinh_lai():
    out, route = run_with_table("Tiền làm thêm được tính theo Điều 98.")
    reasons = [c.reject_reason or "" for c in out["rejected_citations"]]
    assert any(
        r.startswith("câu trả lời phải nêu đúng con số kết quả tính 150000") for r in reasons
    )
    assert route == NEXT_AFTER_REGENERATE


def test_bang_dat_va_cau_tra_loi_co_con_so_thi_khong_bat_sinh_lai():
    out, _ = run_with_table("Ít nhất 150.000 đồng theo Điều 98.")
    reasons = [c.reject_reason or "" for c in out["rejected_citations"]]
    assert not any(r.startswith("câu trả lời phải nêu") for r in reasons)
