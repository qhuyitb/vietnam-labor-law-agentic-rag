"""Node gộp contextualize + route + plan với LLM giả."""

from __future__ import annotations

from lawrag.agent.nodes.intake import IntakeResult, intake, route_after_intake
from lawrag.agent.state import initial_state


def test_intake_ghi_ba_ket_qua_vao_state(make_deps) -> None:
    deps = make_deps(
        [
            IntakeResult(
                standalone_question="Người lao động làm thêm giờ ngày lễ được trả bao nhiêu?",
                route_label="legal",
                sub_questions=[
                    "Mức lương làm thêm ngày lễ",
                    "  ",
                    "Có được nghỉ bù không",
                    "x",
                    "y",
                ],
                needs_history=False,
                reason="câu hỏi lao động",
            )
        ]
    )
    out = intake(initial_state("làm thêm ngày lễ được bao nhiêu?"), deps)
    assert out["route_label"] == "legal"
    assert out["standalone_question"].startswith("Người lao động")
    assert out["sub_questions"] == ["Mức lương làm thêm ngày lễ", "Có được nghỉ bù không", "x"]
    assert out["clarify_question"] is None
    assert route_after_intake(out) == "retrieve"
    # Prompt phải mang lịch sử hội thoại và câu hỏi
    assert "Câu hỏi: làm thêm ngày lễ" in deps.llm.calls[0][-1].content


def test_intake_mo_ho_lan_dau_thi_hoi_lai(make_deps) -> None:
    deps = make_deps(
        [
            IntakeResult(
                standalone_question="Bị chấm dứt hợp đồng có được đền bù không?",
                route_label="ambiguous",
                clarify_question="Chấm dứt theo hình thức nào?",
            )
        ]
    )
    out = intake(initial_state("bị đuổi việc có được đền bù không"), deps)
    assert route_after_intake(out) == "clarify"
    assert out["clarify_question"] == "Chấm dứt theo hình thức nào?"


def test_intake_van_mo_ho_sau_khi_da_hoi_lai_thi_di_tiep(make_deps) -> None:
    deps = make_deps(
        [
            IntakeResult(
                standalone_question="Công ty đơn phương chấm dứt hợp đồng, có được đền bù không?",
                route_label="ambiguous",
                clarify_question="vẫn hỏi",
            )
        ]
    )
    state = initial_state("bị đuổi việc")
    state["clarification"] = "công ty tự cho nghỉ"
    out = intake(state, deps)
    assert out["route_label"] == "legal" and out["clarify_question"] is None
    assert "công ty tự cho nghỉ" in deps.llm.calls[0][-1].content


def test_intake_ngoai_pham_vi(make_deps) -> None:
    deps = make_deps(
        [
            IntakeResult(
                standalone_question="Mua đất nông nghiệp có cần công chứng không?",
                route_label="out_of_scope",
                reason="đất đai",
            )
        ]
    )
    out = intake(initial_state("mua đất có cần công chứng"), deps)
    assert route_after_intake(out) == "refuse" and out["route_reason"] == "đất đai"


def test_intake_cau_xa_giao(make_deps) -> None:
    deps = make_deps(
        [IntakeResult(standalone_question="chào bạn", route_label="chitchat", reason="xã giao")]
    )
    out = intake(initial_state("chào bạn"), deps)
    assert route_after_intake(out) == "chitchat"


def test_parse_as_of_nam_thang_ngay_va_chuoi_hong() -> None:
    from datetime import date

    from lawrag.agent.nodes.intake import parse_as_of

    d, note = parse_as_of("2018")
    assert d == date(2018, 1, 1) and "01/01/2018" in note
    d, note = parse_as_of("2020-03")
    assert d == date(2020, 3, 1) and "01/03/2020" in note
    assert parse_as_of("2019-06-15") == (date(2019, 6, 15), None)
    assert parse_as_of("năm ngoái") == (None, None)
    assert parse_as_of("2019-13-01") == (None, None)
    assert parse_as_of(None) == (None, None)


def test_intake_ghi_as_of_va_bat_needs_history(make_deps) -> None:
    from datetime import date

    deps = make_deps(
        [
            IntakeResult(
                standalone_question="Năm 2018 người lao động nghỉ hằng năm bao nhiêu ngày?",
                route_label="legal",
                as_of="2018",
            )
        ]
    )
    out = intake(initial_state("năm 2018 nghỉ phép mấy ngày"), deps)
    assert out["as_of"] == date(2018, 1, 1) and out["needs_history"] is True
    assert out["warnings"] and "01/01/2018" in out["warnings"][0]


def test_intake_bo_as_of_khi_khong_phai_cau_hoi_phap_ly(make_deps) -> None:
    deps = make_deps(
        [IntakeResult(standalone_question="chào", route_label="chitchat", as_of="2018")]
    )
    out = intake(initial_state("chào"), deps)
    assert out["as_of"] is None and out["warnings"] == []
