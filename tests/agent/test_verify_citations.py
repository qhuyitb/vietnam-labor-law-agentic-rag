"""Node verify_citations: giữ trích dẫn đúng, loại trích dẫn sai kèm lý do, sinh lại tối đa một lần."""

from __future__ import annotations

from lawrag.agent.nodes.verify_citations import (
    NEXT_AFTER_PASS,
    NEXT_AFTER_REGENERATE,
    closest_line,
    quote_in_text,
    route_after_verify,
    verify_citations,
)
from lawrag.agent.state import Citation, new_state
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
