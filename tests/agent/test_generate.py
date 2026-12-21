"""Node generate: dựng prompt, đổi trích dẫn, cắt ngân sách, sinh lại."""

from __future__ import annotations

from tests.agent.fakes import ScriptedChat, answer_json, make_retriever, settings
from tests.retrieval.fakes import make_chunk

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.generate import fit_context, format_passage, generate, validity_label
from lawrag.agent.state import Calculation, Citation, Critique, new_state
from lawrag.tools.base import Passage

P98 = Passage.from_chunk(
    make_chunk("139264", "98", "Vào ngày thường, ít nhất bằng 150%.", clause="1")
)
P113 = Passage.from_chunk(make_chunk("139264", "113", "Nghỉ hằng năm 12 ngày làm việc."))


def run(replies, context, **state_kw):
    llm = ScriptedChat(replies=replies)
    deps = AgentDeps(settings=settings(), retriever=make_retriever([]), llm=llm)
    state = new_state("Làm thêm giờ ngày thường được trả bao nhiêu?")
    state["context"] = context
    state.update(state_kw)
    return generate(state, deps), llm


def test_prompt_co_passage_id_va_khong_co_tieu_de_may_sinh() -> None:
    p = P98.model_copy(update={"generated_title": "TIÊU ĐỀ MÁY SINH"})
    text = format_passage(p)
    assert "[passage_id=139264:98:1]" in text and "TIÊU ĐỀ MÁY SINH" not in text


def test_trich_dan_lay_doc_id_tu_ngu_canh() -> None:
    out, llm = run([answer_json("Ít nhất 150%.", [("139264:98:1", "ít nhất bằng 150%")])], [P98])
    cite = out["citations"][0]
    assert cite.doc_id == "139264" and cite.article_number == "98" and cite.clause_number == "1"
    assert out["has_basis"] is True and out["draft_answer"] == "Ít nhất 150%."
    assert out["regenerations"] == 0
    assert "139264:98:1" in llm.seen[0][-1].content


def test_passage_id_la_thi_doc_id_rong() -> None:
    out, _ = run([answer_json("x", [("999:1", "bịa")])], [P98])
    assert out["citations"][0].doc_id == ""


def test_ngu_canh_rong_thi_khong_goi_llm() -> None:
    out, llm = run([], [])
    assert llm.seen == [] and out["has_basis"] is False and out["draft_answer"] == ""


def test_luot_sinh_lai_tang_regenerations_va_co_phan_hoi() -> None:
    rejected = [
        Citation(
            passage_id="139264:98:1",
            doc_id="139264",
            quote="200%",
            reject_reason="quote không có trong nguyên văn",
        )
    ]
    out, llm = run(
        [answer_json("Ít nhất 150%.", [("139264:98:1", "ít nhất bằng 150%")])],
        [P98],
        draft_answer="Ít nhất 200%.",
        rejected_citations=rejected,
    )
    assert out["regenerations"] == 1 and out["rejected_citations"] == []
    prompt = llm.seen[0][-1].content
    assert "Trích dẫn bị loại" in prompt and "quote không có trong nguyên văn" in prompt


def test_fit_context_bo_doan_cuoi_va_giu_doan_dau() -> None:
    kept, dropped = fit_context([P98, P113], lambda s: 600, budget=1000)
    assert [p.passage_id for p in kept] == ["139264:98:1"] and dropped == 1
    kept, dropped = fit_context([P98], lambda s: 5000, budget=1000)
    assert len(kept) == 1 and dropped == 0


def test_vuot_ngan_sach_thi_canh_bao_va_cat_context() -> None:
    llm = ScriptedChat(replies=[answer_json("x", [("139264:98:1", "150%")])])
    deps = AgentDeps(
        settings=settings(generate_context_budget_tokens=1000),
        retriever=make_retriever([]),
        llm=llm,
        count_tokens=lambda s: 600,
    )
    state = new_state("q")
    state["context"] = [P98, P113]
    out = generate(state, deps)
    assert [p.passage_id for p in out["context"]] == ["139264:98:1"]
    assert any("vượt ngân sách" in w for w in out["warnings"])


def test_validity_label() -> None:
    expired = P98.model_copy(update={"eff_effect": "expired_total"})
    assert validity_label(expired) == "văn bản đã hết hiệu lực"
    replaced = P98.model_copy(update={"superseded_by_doc_id": "200"})
    assert validity_label(replaced) == "văn bản đã bị thay thế"


def test_validity_label_phan_biet_cap_van_ban_va_cap_dieu() -> None:
    """Văn bản hết hiệu lực một phần mà Điều không có trạng thái riêng thì Điều vẫn áp dụng."""
    partial_doc = P98.model_copy(update={"eff_effect": "expired_partial"})
    assert validity_label(partial_doc) == "văn bản hết hiệu lực một phần, điều này còn áp dụng"
    dead_article = P98.model_copy(
        update={"eff_effect": "in_force", "article_eff_effect": "expired_total"}
    )
    assert validity_label(dead_article) == "điều này đã hết hiệu lực"
    some_clauses = P98.model_copy(update={"expired_clauses": ["2", "3"]})
    assert validity_label(some_clauses) == "còn hiệu lực; khoản 2, 3 đã hết hiệu lực"


def test_canh_bao_truy_xuat_di_vao_prompt() -> None:
    out, llm = run(
        [answer_json("x", [("139264:98:1", "150%")])],
        [P98],
        warnings=["văn bản được hỏi bị bộ lọc hiệu lực ẩn: 27/2014/NĐ-CP"],
    )
    prompt = llm.seen[0][-1].content
    assert "CẢNH BÁO" in prompt and "27/2014/NĐ-CP" in prompt


def test_khong_co_canh_bao_thi_prompt_khong_co_khoi_canh_bao() -> None:
    _, llm = run([answer_json("x", [("139264:98:1", "150%")])], [P98])
    assert "CẢNH BÁO" not in llm.seen[0][-1].content


def test_nhan_doan_co_loai_van_ban_va_ngay_ban_hanh() -> None:
    from datetime import date

    p = P98.model_copy(update={"doc_type": "Bộ luật", "issue_date": date(2019, 11, 20)})
    assert "(Bộ luật, ban hành 20/11/2019; còn hiệu lực)" in format_passage(p)


def test_nhan_doan_thieu_ngay_ban_hanh_van_dung() -> None:
    p = P98.model_copy(update={"doc_type": None, "issue_date": None})
    assert "(còn hiệu lực)" in format_passage(p)


def test_thoi_diem_ap_dung_va_canh_bao_hieu_luc_vao_prompt() -> None:
    from datetime import date

    _, llm = run(
        [answer_json("x", [("139264:98:1", "150%")])],
        [P98],
        as_of=date(2024, 7, 1),
        warnings=[
            "Câu hỏi chỉ nêu tháng 7/2024; hệ thống áp dụng quy định có hiệu lực ngày 01/07/2024.",
            "bỏ 5 đoạn cuối vì vượt ngân sách token ngữ cảnh",
        ],
        validity_notes={"139264": "quy định tại thời điểm 01/07/2024: 45/2019 nay đã hết hiệu lực"},
    )
    prompt = llm.seen[0][-1].content
    assert "THỜI ĐIỂM ÁP DỤNG: 01/07/2024" in prompt
    assert "Câu hỏi chỉ nêu tháng 7/2024" in prompt
    assert "45/2019 nay đã hết hiệu lực" in prompt
    assert "vượt ngân sách" not in prompt


def test_ghi_chu_hieu_luc_chi_cua_doan_trong_ngu_canh() -> None:
    _, llm = run(
        [answer_json("x", [("139264:98:1", "150%")])],
        [P98, P113],
        validity_notes={
            "999": "dữ liệu hiệu lực của 41/2024/QH15 trên nguồn mâu thuẫn",
            "139264:113": "Điều 113 về sau đã bị sửa đổi",
            "139264:98": "Điều 98 về sau đã bị sửa đổi",
            "139264": "dữ liệu hiệu lực của 45/2019/QH14 trên nguồn mâu thuẫn",
            "139264:7": "Điều 7 đã bị bãi bỏ",
        },
    )
    prompt = llm.seen[0][-1].content
    assert "41/2024/QH15" not in prompt and "Điều 7 đã bị bãi bỏ" not in prompt
    block = prompt[prompt.index("CẢNH BÁO") :]
    assert block.count("45/2019/QH14") == 1  # hai đoạn cùng văn bản chỉ một dòng
    # Theo thứ tự xuất hiện trong ngữ cảnh: đoạn đầu (Điều 98) trước Điều 113
    assert block.index("Điều 98 về sau") < block.index("Điều 113 về sau")


def test_ghi_chu_cua_doan_bi_cat_vi_ngan_sach_khong_vao_prompt() -> None:
    notes = {"139264:113": "Điều 113 đã bị bãi bỏ"}
    _, llm = run([answer_json("x", [("139264:98:1", "150%")])], [P98, P113], validity_notes=notes)
    assert "Điều 113 đã bị bãi bỏ" in llm.seen[0][-1].content
    tight = ScriptedChat(replies=[answer_json("x", [("139264:98:1", "150%")])])
    deps = AgentDeps(
        settings=settings(generate_context_budget_tokens=1000),
        retriever=make_retriever([]),
        llm=tight,
        count_tokens=lambda s: 600,
    )
    state = new_state("q")
    state["context"], state["validity_notes"] = [P98, P113], notes
    generate(state, deps)
    assert "Điều 113 đã bị bãi bỏ" not in tight.seen[0][-1].content


def test_khong_co_validity_notes_thi_prompt_nhu_ban_co_so() -> None:
    llm = ScriptedChat(replies=[answer_json("x", [("139264:98:1", "150%")])])
    deps = AgentDeps(settings=settings(), retriever=make_retriever([]), llm=llm)
    state = new_state("Làm thêm giờ ngày thường được trả bao nhiêu?")
    state.pop("validity_notes")
    state["context"] = [P98]
    generate(state, deps)
    _, llm_empty = run([answer_json("x", [("139264:98:1", "150%")])], [P98])
    assert "CẢNH BÁO" not in llm.seen[0][-1].content
    assert llm.seen[0][-1].content == llm_empty.seen[0][-1].content


def test_prompt_co_ket_qua_tinh() -> None:
    calc = Calculation(
        expression="don_gia * 150% * so_gio",
        variables={"don_gia": 50000, "so_gio": 2},
        passage_id="139264:98:1",
        doc_id="139264",
        result_text="150000",
    )
    _, llm = run(
        [answer_json("150.000 đồng.", [("139264:98:1", "ít nhất bằng 150%")])],
        [P98],
        calculations=[calc],
    )
    prompt = llm.seen[0][-1].content
    assert "KẾT QUẢ TÍNH" in prompt and "= 150000 (công thức từ passage_id=139264:98:1)" in prompt


def test_sinh_lai_do_self_critique_dua_nhan_xet_va_dem_critique_rounds() -> None:
    critique = Critique(grounded="partial", complete=True, feedback="Bỏ ý về 300 giờ.")
    out, llm = run(
        [answer_json("Ít nhất 150%.", [("139264:98:1", "ít nhất bằng 150%")])],
        [P98],
        draft_answer="Ít nhất 150%, tối đa 300 giờ.",
        critique=critique,
    )
    assert (
        "chưa bám ngữ cảnh" in llm.seen[0][-1].content
        and "Bỏ ý về 300 giờ." in llm.seen[0][-1].content
    )
    assert out["critique_rounds"] == 1 and out["regenerations"] == 1 and out["critique"] is None


def test_prompt_cam_lay_quote_tu_nhan_va_ket_qua_tinh_va_vi_du_khong_trung_chu_de_nhom_5() -> None:
    """Buổi đo 25/10: quote chép nhãn hiệu lực, dòng KẾT QUẢ TÍNH và quote của ví dụ Điều 98."""
    from lawrag.agent.llm import load_prompt

    system, _ = load_prompt("generate")
    assert "DƯỚI dòng `[passage_id=...]`" in system
    assert "không lấy dòng trong KẾT QUẢ TÍNH" in system
    assert "Vào ngày thường, ít nhất bằng 150%" not in system
    assert "139264:98" not in system


def test_json_hong_het_luot_sua_thi_khong_nem_loi_ma_bao_khong_du_can_cu() -> None:
    """Như grade_context / self_critique: StructuredOutputError không được làm hỏng cả câu hỏi."""
    from langchain_core.messages import AIMessage

    bad = AIMessage(content="không phải json")
    out, _ = run([bad, bad], [P98])
    assert out["has_basis"] is False and out["citations"] == []
    assert any("generate lỗi" in w and "StructuredOutputError" in w for w in out["warnings"])


def test_validity_label_theo_thoi_diem_ap_dung() -> None:
    """Buổi đo 27/10, q3-06, q3-22: đoạn có hiệu lực vào ngày hỏi nhưng nhãn chỉ ghi đã hết hiệu lực."""
    from datetime import date

    old = P98.model_copy(
        update={
            "eff_effect": "expired_total",
            "eff_from": date(2024, 7, 1),
            "eff_to": date(2026, 1, 1),
        }
    )
    assert validity_label(old) == "văn bản đã hết hiệu lực"  # không có as_of: như cũ
    assert validity_label(old, date(2024, 7, 1)) == (
        "văn bản có hiệu lực vào ngày 01/07/2024, nay văn bản đã hết hiệu lực"
    )
    # Ngày hỏi nằm ngoài khoảng hiệu lực thì không nói có hiệu lực vào ngày đó
    assert validity_label(old, date(2026, 3, 1)) == "văn bản đã hết hiệu lực"
    # Văn bản còn hiệu lực thì nhãn không đổi
    live = P98.model_copy(update={"eff_effect": "in_force", "eff_from": date(2021, 1, 1)})
    assert validity_label(live, date(2024, 7, 1)) == validity_label(live)
    assert "có hiệu lực vào ngày 01/07/2024" in format_passage(old, date(2024, 7, 1))
    no_dates = P98.model_copy(update={"eff_effect": "expired_total", "eff_from": None})
    assert validity_label(no_dates, date(2024, 7, 1)) == "văn bản đã hết hiệu lực"


def test_nhan_theo_thoi_diem_dung_ngay_het_suy_ra() -> None:
    from datetime import date

    from lawrag.agent.nodes.generate import validity_label

    p = P98.model_copy(
        update={
            "eff_effect": "in_force",
            "superseded_by_doc_id": "183939",
            "eff_from": date(2020, 1, 1),
            "eff_to_inferred": date(2022, 7, 1),
        }
    )
    assert validity_label(p, date(2022, 6, 30)).startswith("văn bản có hiệu lực vào ngày")
    assert validity_label(p, date(2023, 1, 1)) == "văn bản đã bị thay thế"


def test_khoi_ket_qua_tinh_hien_chu_y_cua_calc_check():
    from lawrag.agent.nodes.generate import calculations_block
    from lawrag.agent.state import Calculation, new_state

    s = new_state("Lương 60.000 đồng/giờ, làm thêm 3 giờ thì được bao nhiêu?")
    calc = Calculation(
        expression="luong_gio * 150%",
        variables={"luong_gio": 60000},
        passage_id="139264:98",
        doc_id="139264",
        result_text="90000",
        notes=["LƯU Ý: câu hỏi có số 3 nhưng phép tính không dùng; ..."],
    )
    block = calculations_block({**s, "calculations": [calc]})
    assert "CHÚ Ý: câu hỏi có số 3" in block and "chưa dùng đủ dữ kiện" in block
    clean = calc.model_copy(update={"notes": []})
    assert "CHÚ Ý" not in calculations_block({**s, "calculations": [clean]})


def test_validity_label_van_ban_chua_co_hieu_luc_vao_ngay_hoi() -> None:
    """Điều hiệu lực của văn bản mới được `filter_validity` giữ làm căn cứ (07/11, q3-22): nhãn hôm nay
    "còn hiệu lực" sẽ làm mô hình áp dụng văn bản đó vào ngày hỏi."""
    from datetime import date

    new = P98.model_copy(update={"eff_effect": "in_force", "eff_from": date(2026, 9, 10)})
    assert validity_label(new, date(2026, 9, 9)) == (
        "văn bản chưa có hiệu lực vào ngày 09/09/2026, có hiệu lực từ ngày 10/09/2026"
    )
    assert validity_label(new, date(2026, 9, 10)) == validity_label(new)


# --- Ngân sách ngữ cảnh: một đoạn rất dài không được chiếm hết chỗ (buổi đo 07/11, q2-22) ---

CUT_MARK = "…(đoạn dài, đã cắt bớt)"


def test_fit_context_cat_doan_dai_va_giu_doan_sau() -> None:
    big = P98.model_copy(update={"passage_id": "139264:98:9", "text": "x" * 120_000})
    p114 = P113.model_copy(update={"passage_id": "139264:114"})

    def count(s: str) -> int:
        return len(s) // 10

    kept, dropped = fit_context([big, P113, p114], count, budget=10_000, max_passage_tokens=4000)
    assert [p.passage_id for p in kept] == ["139264:98:9", "139264:113", "139264:114"]
    assert dropped == 0
    assert kept[0].text.endswith(CUT_MARK)
    assert count(format_passage(kept[0])) <= 4000
    # generate chạy lại trên `context` đã cắt (sinh lại) thì không cắt thêm lần nữa
    again, _ = fit_context(kept, count, budget=10_000, max_passage_tokens=4000)
    assert again[0].text == kept[0].text


def test_fit_context_doan_khong_vua_thi_xet_doan_sau() -> None:
    costs = {"139264:98:1": 6000, "139264:113": 5000, "139264:114": 3000}
    p114 = P113.model_copy(update={"passage_id": "139264:114"})

    def count(s: str) -> int:
        return next(c for pid, c in costs.items() if f"[passage_id={pid}]" in s)

    kept, dropped = fit_context([P98, P113, p114], count, budget=10_000)
    assert [p.passage_id for p in kept] == ["139264:98:1", "139264:114"] and dropped == 1


def test_generate_cat_doan_dai_theo_cau_hinh() -> None:
    big = P98.model_copy(update={"text": "x" * 120_000})
    llm = ScriptedChat(replies=[answer_json("x", [("139264:98:1", "x")])])
    deps = AgentDeps(
        settings=settings(generate_passage_max_tokens=2000),
        retriever=make_retriever([]),
        llm=llm,
        count_tokens=lambda s: len(s) // 10,
    )
    state = new_state("q")
    state["context"] = [big, P113]
    out = generate(state, deps)
    assert [p.passage_id for p in out["context"]] == ["139264:98:1", "139264:113"]
    assert out["context"][0].text.endswith(CUT_MARK)


# --- Bảng trường hợp cho câu tính toán (cờ calc_table, deviation #78) ---

from langchain_core.messages import AIMessage  # noqa: E402

from lawrag.agent.nodes.generate import route_after_generate  # noqa: E402
from lawrag.agent.state import CalcCase, CalcFact, CalcTable  # noqa: E402

CALC_Q = "Lương 50.000 đồng/giờ, làm thêm 2 giờ vào ngày thường thì được trả ít nhất bao nhiêu?"
CALC_ANSWER = answer_json("Ít nhất 150.000 đồng.", [("139264:98:1", "ít nhất bằng 150%")])
PENDING = {"retrieval_eval": "ambiguous", "clarify_question": "Bạn làm việc ở đâu?"}


def overtime_table(formula: str = "luong_gio * 150% * so_gio") -> AIMessage:
    table = CalcTable(
        needs_calculation=True,
        asked="tiền làm thêm giờ",
        unit="đồng",
        facts=[
            CalcFact(name="luong_gio", value=50_000, quote="50.000 đồng/giờ"),
            CalcFact(name="so_gio", value=2, quote="2 giờ"),
        ],
        cases=[
            CalcCase(
                passage_id="139264:98:1",
                quotes=["Vào ngày thường, ít nhất bằng 150%"],
                formula=formula,
            )
        ],
    )
    return AIMessage(content=table.model_dump_json())


BAD_TABLE = overtime_table("luong_gio * 100% * so_gio")


def run_calc(replies, context=None, flag=True, **state_kw):
    llm = ScriptedChat(replies=replies)
    deps = AgentDeps(
        settings=settings(calc_table_enabled=flag), retriever=make_retriever([]), llm=llm
    )
    state = new_state(CALC_Q)
    state["context"] = context or [P98]
    state.update(state_kw)
    return generate(state, deps, use_calc_table=True), llm


def test_bang_dat_thi_dung_ket_qua_cua_bang() -> None:
    out, llm = run_calc([overtime_table(), CALC_ANSWER])
    assert out["calc_table"].status == "verified"
    assert [c.result_text for c in out["calculations"]] == ["150000"]
    prompt = llm.seen[1][-1].content
    assert "đã kiểm theo bảng trường hợp" in prompt and "150000" in prompt


def test_khoi_ket_qua_tinh_doi_trich_moi_doan_da_dung() -> None:
    """Buổi đo 07/12: bảng đạt thì câu trả lời chỉ trích đoạn công thức, bỏ Điều quy định cách tính
    thời gian, tiền lương dù có trong ngữ cảnh. Cả hai dạng khối và prompt đều đòi trích đủ."""
    from lawrag.agent.llm import load_prompt
    from lawrag.agent.nodes.generate import calculations_block

    out, llm = run_calc([overtime_table(), CALC_ANSWER])
    assert out["calc_table"].status == "verified"
    assert "mọi đoạn khác đã dùng" in llm.seen[1][-1].content
    calc = Calculation(
        expression="luong_gio * 150%",
        variables={"luong_gio": 60000},
        passage_id="139264:98",
        doc_id="139264",
        result_text="90000",
    )
    assert "mọi đoạn khác đã dùng" in calculations_block(
        {**new_state(CALC_Q), "calculations": [calc]}
    )
    system, _ = load_prompt("generate")
    assert "11. Trích dẫn đủ" in system
    assert "không chỉ đoạn chứa công thức" in system


def test_bang_khong_dat_thi_khong_dua_con_so() -> None:
    out, llm = run_calc([BAD_TABLE, BAD_TABLE, CALC_ANSWER])
    assert out["calc_table"].status == "withheld" and out["calculations"] == []
    prompt = llm.seen[2][-1].content
    assert "CHƯA TÍNH ĐƯỢC CHẮC CHẮN" in prompt and "vẫn được nêu các mức, tỷ lệ" in prompt
    # Chưa tính được không có nghĩa là thiếu căn cứ (lượt dev 17/11: mô hình đặt has_basis false)
    assert "không phải ngữ cảnh thiếu căn cứ" in prompt


def test_co_tat_thi_khong_goi_bang() -> None:
    out, llm = run_calc([CALC_ANSWER], flag=False)
    assert len(llm.seen) == 1 and "calc_table" not in out
    assert "bảng trường hợp" not in llm.seen[0][-1].content


def test_ban_co_so_khong_goi_bang_du_bat_co() -> None:
    """Không truyền `use_calc_table` (bản cơ sở) thì cờ bật cũng không chạy bước bảng."""
    llm = ScriptedChat(replies=[CALC_ANSWER])
    deps = AgentDeps(
        settings=settings(calc_table_enabled=True), retriever=make_retriever([]), llm=llm
    )
    state = new_state(CALC_Q)
    state["context"] = [P98]
    out = generate(state, deps)
    assert len(llm.seen) == 1 and "calc_table" not in out


def test_sinh_lai_cung_ngu_canh_khong_tinh_lai_bang() -> None:
    first, _ = run_calc([overtime_table(), CALC_ANSWER])
    again, llm = run_calc(
        [CALC_ANSWER], calc_table=first["calc_table"], draft_answer="x", rejected_citations=[]
    )
    assert len(llm.seen) == 1 and again["calculations"][0].result_text == "150000"


def test_ngu_canh_doi_thi_tinh_lai_bang() -> None:
    first, _ = run_calc([overtime_table(), CALC_ANSWER])
    _, llm = run_calc(
        [overtime_table(), CALC_ANSWER], context=[P98, P113], calc_table=first["calc_table"]
    )
    assert len(llm.seen) == 2


def test_dang_cho_hoi_lai_ma_bang_khong_dat_thi_di_hoi_lai() -> None:
    out, llm = run_calc([BAD_TABLE, BAD_TABLE], **PENDING)
    assert "draft_answer" not in out and len(llm.seen) == 2
    # Không xóa phép tính của agent_retrieve: vòng sau HITL rerank vẫn giữ đoạn công thức
    assert "calculations" not in out and out["calc_table"].status == "withheld"
    # Không ghi đè `context` bằng bản đã cắt theo ngân sách: finalize và escalation đọc bản đầy đủ
    assert "context" not in out
    assert route_after_generate({**new_state(CALC_Q), **PENDING, **out}) == "ask_user"


def test_dang_cho_hoi_lai_ma_bang_dat_thi_tra_loi() -> None:
    out, _ = run_calc([overtime_table(), CALC_ANSWER], **PENDING)
    assert out["draft_answer"] == "Ít nhất 150.000 đồng."
    assert route_after_generate({**new_state(CALC_Q), **PENDING, **out}) == "verify_citations"


def test_buoc_bang_van_thay_doan_cong_thuc_khi_dung_sau_doan_dai() -> None:
    """Ngân sách của bước bảng nhỏ hơn generate: đoạn có tỷ lệ đứng sau một đoạn dài không có công
    thức vẫn phải vào prompt của bước bảng."""
    big = P113.model_copy(update={"passage_id": "1:5", "text": "x" * 30_000})
    llm = ScriptedChat(replies=[overtime_table(), CALC_ANSWER])
    deps = AgentDeps(
        settings=settings(calc_table_enabled=True, calc_table_context_budget_tokens=1000),
        retriever=make_retriever([]),
        llm=llm,
        count_tokens=lambda s: len(s) // 10,
    )
    state = new_state(CALC_Q)
    state["context"] = [big, P98]
    out = generate(state, deps, use_calc_table=True)
    assert "[passage_id=139264:98:1]" in llm.seen[0][-1].content
    assert out["calc_table"].status == "verified"


def test_cau_mot_luot_giu_nguyen_prompt_da_do() -> None:
    """Hội thoại nhiều lượt (#172) không đổi prompt của câu một lượt: không có khối lịch sử, quy tắc 6
    giữ chữ của bản đã đo (freeze 22/11). Hướng dẫn nối mạch chỉ nằm trong khối lịch sử."""
    from lawrag.agent.llm import load_prompt
    from lawrag.agent.nodes.generate import followup_history_block
    from lawrag.agent.state import ChatTurn

    system, user_template = load_prompt("generate")
    assert "kết luận ngắn trước, rồi căn cứ theo từng ý, cuối cùng là lưu ý" in system
    assert "LƯỢT HỘI THOẠI TRƯỚC" not in system
    assert "{history}CÂU HỎI:" in user_template

    history = [
        ChatTurn(role="user", content="Thử việc tối đa bao lâu?"),
        ChatTurn(role="assistant", content="Không quá 180 ngày với người quản lý doanh nghiệp."),
    ]
    single = new_state("Thử việc tối đa bao lâu?", chat_history=history)
    assert followup_history_block(single) == ""  # is_followup=False: không có khối nào

    followup = new_state("vậy lương thử việc bao nhiêu?", chat_history=history)
    followup["is_followup"] = True
    block = followup_history_block(followup)
    assert block.startswith("LƯỢT HỘI THOẠI TRƯỚC")
    assert "không giải thích lặp lại" in block and "user: Thử việc tối đa bao lâu?" in block
