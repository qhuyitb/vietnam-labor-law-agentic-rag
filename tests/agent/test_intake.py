"""Node intake: contextualize + route + plan trong một lượt LLM."""

from __future__ import annotations

from datetime import date

import httpx
import openai
import pytest
from langchain_core.messages import AIMessage
from openai import APIConnectionError
from tests.agent.fakes import ScriptedChat, intake_json, settings

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.intake import (
    build_messages,
    intake,
    refusal_message,
    resolve_as_of,
    route_after_intake,
)
from lawrag.agent.state import ChatTurn, new_state


class NoRetriever:
    def candidates(self, query, *, filters=None):  # pragma: no cover - intake không truy xuất
        raise AssertionError("intake không được truy xuất")


def run(question, *replies, history=None):
    llm = ScriptedChat(replies=list(replies))
    deps = AgentDeps(settings=settings(), retriever=NoRetriever(), llm=llm)
    state = new_state(question, history)
    out = intake(state, deps)
    return out, llm


def test_retrieve_ghi_cau_doc_lap_va_cau_con_da_lam_sach() -> None:
    out, _ = run(
        "BHXH đóng bao nhiêu và chậm đóng bị phạt gì?",
        intake_json(
            "Tỷ lệ đóng BHXH bắt buộc và mức phạt chậm đóng BHXH?",
            sub_questions=[
                "Tỷ lệ đóng BHXH bắt buộc là bao nhiêu?",
                " ",
                "tỷ lệ đóng bhxh bắt buộc là bao nhiêu?",
                "Tỷ lệ đóng BHXH bắt buộc và mức phạt chậm đóng BHXH?",
                "Chậm đóng BHXH bị phạt thế nào?",
                "Ai là người đóng?",
                "Câu thứ năm?",
            ],
            reason="hai ý",
        ),
    )
    assert out["route_label"] == "retrieve"
    assert out["standalone_question"] == "Tỷ lệ đóng BHXH bắt buộc và mức phạt chậm đóng BHXH?"
    assert out["sub_questions"] == [
        "Tỷ lệ đóng BHXH bắt buộc là bao nhiêu?",
        "Chậm đóng BHXH bị phạt thế nào?",
        "Ai là người đóng?",
    ]
    assert out["route_reason"] == "hai ý"
    assert out["refuse_kind"] is None and out["clarify_question"] is None
    assert route_after_intake(out) == "retrieve"


def test_refuse_chitchat_va_thieu_refuse_kind() -> None:
    out, _ = run("chào bạn", intake_json("chào bạn", "refuse", refuse_kind="chitchat"))
    assert out["route_label"] == "refuse" and out["refuse_kind"] == "chitchat"
    assert out["sub_questions"] == [] and out["as_of"] is None
    assert route_after_intake(out) == "refuse"
    out, _ = run("Mua đất có cần công chứng?", intake_json("Mua đất có cần công chứng?", "refuse"))
    assert out["refuse_kind"] == "out_of_scope"


def test_refuse_khong_tinh_as_of() -> None:
    out, _ = run(
        "Ngày 01/07/2024 thủ tục ly hôn thế nào?",
        intake_json("Thủ tục ly hôn?", "refuse", refuse_kind="out_of_scope"),
    )
    assert out["as_of"] is None and "warnings" not in out


def test_clarify_co_va_khong_co_cau_hoi_lai() -> None:
    out, _ = run(
        "Tôi bị đuổi việc có được đền bù không?",
        intake_json(
            "Tôi bị đuổi việc có được đền bù không?",
            "clarify",
            clarify_question="Bạn bị sa thải hay bị đơn phương chấm dứt?",
        ),
    )
    assert out["clarify_question"] == "Bạn bị sa thải hay bị đơn phương chấm dứt?"
    assert route_after_intake(out) == "clarify"
    out, _ = run("Tôi bị đuổi việc?", intake_json("Tôi bị đuổi việc?", "clarify"))
    assert out["clarify_question"] == refusal_message("clarify_default")
    assert out["clarify_question"].strip()


def test_json_hong_thi_truy_xuat_cau_goc() -> None:
    bad = AIMessage(content="không phải json")
    out, _ = run("Ngày 01/07/2024 lương tối thiểu vùng I?", bad, bad)
    assert out["route_label"] == "retrieve"
    assert out["standalone_question"] == "Ngày 01/07/2024 lương tối thiểu vùng I?"
    assert out["sub_questions"] == [] and out["as_of"] == date(2024, 7, 1)
    assert out["warnings"][0] == "intake lỗi, dùng câu gốc: StructuredOutputError"


def test_loi_ket_noi_noi_len() -> None:
    class Down(ScriptedChat):
        def with_structured_output(self, schema, **kwargs):  # noqa: ANN001
            raise APIConnectionError(request=httpx.Request("POST", "http://x"))

    deps = AgentDeps(settings=settings(), retriever=NoRetriever(), llm=Down())
    with pytest.raises(APIConnectionError):
        intake(new_state("q?"), deps)


def test_prompt_co_lich_su_sau_luot_cuoi() -> None:
    history = [ChatTurn(role="user", content=f"câu {i}") for i in range(8)]
    messages = build_messages("còn nếu tôi tự nghỉ thì sao?", history)
    user = messages[-1].content
    assert "câu 1" not in user and "câu 2" in user and "câu 7" in user
    assert "còn nếu tôi tự nghỉ thì sao?" in user
    assert "(không có)" in build_messages("q?", [])[-1].content


def test_resolve_as_of_regex_thang_llm() -> None:
    as_of, warnings = resolve_as_of(
        "Ngày 01/07/2024 lương?", "Ngày 01/07/2024 lương?", "2025-01-01"
    )
    assert as_of == date(2024, 7, 1)
    assert warnings == ["as_of: regex 2024-07-01, LLM 2025-01-01; dùng regex"]


def test_resolve_as_of_cau_doc_lap_co_ngay() -> None:
    as_of, _ = resolve_as_of("còn ngày đó thì sao?", "Ngày 01/07/2024 lương tối thiểu?", None)
    assert as_of == date(2024, 7, 1)


def test_resolve_as_of_chi_llm_va_canh_bao_do_chinh_xac() -> None:
    q = "Tôi sinh năm 1970, năm 2030 nghỉ hưu được chưa?"  # regex không bắt "năm 2030" ở giữa câu
    as_of, warnings = resolve_as_of(q, q, "2030")
    assert as_of == date(2030, 1, 1)
    assert warnings[0].startswith("Câu hỏi chỉ nêu năm 2030")


@pytest.mark.parametrize(
    ("question", "llm"),
    [
        ("Bộ luật Lao động năm 2019 quy định thử việc thế nào?", "2019"),
        ("Nghị định 145/2020/NĐ-CP hướng dẫn gì?", "2020-12-14"),
        ("Đầu năm ngoái lương tối thiểu là bao nhiêu?", "2025"),
        ("Lương tối thiểu?", "2024-13-01"),
        ("Lương tối thiểu?", "tháng bảy"),
        ("Luật Việc làm 2013 quy định gì về bảo hiểm thất nghiệp?", "2013"),
        ("Bộ luật Lao động 2019 và Luật Bảo hiểm xã hội 2024 quy định gì?", "2024"),
    ],
)
def test_resolve_as_of_bo_ngay_llm_khong_dang_tin(question: str, llm: str) -> None:
    assert resolve_as_of(question, question, llm) == (None, [])


def test_resolve_as_of_nam_rieng_cua_nguoi_dung() -> None:
    q = "Luật cho phép nghỉ phép thế nào nếu tôi nghỉ việc hồi năm 2022 ở công ty cũ?"
    as_of, _ = resolve_as_of(q, q, "2022")
    assert as_of == date(2022, 1, 1)


def test_resolve_as_of_llm_chi_giu_nam() -> None:
    q = "Lương tối thiểu 2024 thế nào?"
    as_of, warnings = resolve_as_of(q, q, "2024-07-01")
    assert as_of == date(2024, 1, 1)
    assert warnings[0].startswith("Câu hỏi chỉ nêu năm 2024")


@pytest.mark.parametrize("kind", ["out_of_scope", "chitchat", "clarify_default"])
def test_refusal_message_du_ba_loai(kind: str) -> None:
    assert refusal_message(kind).strip()


def test_loi_http_status_noi_len() -> None:
    class Boom(ScriptedChat):
        def with_structured_output(self, schema, **kwargs):  # noqa: ANN001
            response = httpx.Response(500, request=httpx.Request("POST", "http://x"))
            raise openai.APIStatusError("boom", response=response, body=None)

    deps = AgentDeps(settings=settings(), retriever=NoRetriever(), llm=Boom())
    with pytest.raises(openai.APIStatusError):
        intake(new_state("q?"), deps)
