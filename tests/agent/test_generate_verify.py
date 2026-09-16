"""Node generate (structured output, đổi [n] thành chunk_id) và verify_citations (tất định)."""

from __future__ import annotations

from tests.retrieval.fakes import make_chunk

from lawrag.agent.nodes.generate import Answer, CitationDraft, generate
from lawrag.agent.nodes.verify import quote_in, route_after_verify, verify_citations
from lawrag.agent.state import Citation, ToolCallRecord, initial_state
from lawrag.tools.base import Passage

P98 = Passage.from_chunk(
    make_chunk(
        "139264",
        "98",
        "Người lao động làm thêm giờ được trả lương tính theo đơn giá tiền lương, "
        "vào ngày thường ít nhất bằng 150%.",
    )
)
P46 = Passage.from_chunk(
    make_chunk("139264", "46", "Mỗi năm làm việc được trợ cấp một nửa tháng tiền lương.")
)


def state_with(context, **kw) -> dict:
    s = initial_state("làm thêm giờ được trả bao nhiêu?")
    s["standalone_question"] = "Người lao động làm thêm giờ ngày thường được trả bao nhiêu?"
    s["context"] = context
    s.update(kw)
    return s


def test_generate_doi_so_thu_tu_thanh_chunk_id(make_deps) -> None:
    deps = make_deps(
        [
            Answer(
                answer="Ít nhất 150% đơn giá tiền lương [1].",
                citations=[
                    CitationDraft(ref=1, quote="ít nhất bằng 150%"),
                    CitationDraft(ref=1, quote="trùng"),
                    CitationDraft(ref=9, quote="ngoài phạm vi"),
                ],
            )
        ]
    )
    s = state_with([P98, P46], warnings=["cảnh báo A"])
    s["tool_trace"] = [
        ToolCallRecord(
            name="calculate",
            args={"expression": "a*1.5", "variables": {"a": 2}},
            summary="calculate: ok",
        )
    ]
    out = generate(s, deps)
    assert out["draft_answer"].startswith("Ít nhất 150%")
    assert [c.chunk_id for c in out["citations"]] == ["139264:98"]
    assert out["citations"][0].quote == "ít nhất bằng 150%" and out["regenerations"] == 1
    assert out["outcome"] is None
    body = deps.llm.calls[0][-1].content
    assert "[1] Điều 98" in body and "cảnh báo A" in body and "a*1.5" in body


def test_generate_khong_co_ngu_canh_thi_no_basis_khong_goi_llm(make_deps) -> None:
    deps = make_deps([])
    out = generate(state_with([]), deps)
    assert out["outcome"] == "no_basis" and deps.llm.calls == []


def test_generate_llm_tu_bao_khong_du_can_cu(make_deps) -> None:
    deps = make_deps(
        [Answer(answer="Kho chưa có quy định về việc này.", citations=[], no_basis=True)]
    )
    out = generate(state_with([P98]), deps)
    assert out["outcome"] == "no_basis" and out["citations"] == []


def test_quote_in_chap_nhan_lech_nho() -> None:
    text = "Người lao động làm thêm giờ được trả lương tính theo đơn giá tiền lương"
    assert quote_in("được trả  lương tính theo", text)
    assert quote_in("được trả luong tinh theo đơn giá", text)  # lệch dấu vẫn ≥ 85%
    assert not quote_in("được nghỉ phép năm 12 ngày", text)
    assert quote_in("", text)


def test_verify_loai_trich_dan_sai_va_yeu_cau_sinh_lai(make_deps) -> None:
    good = Citation(chunk_id="139264:98", citation=P98.citation, quote="ít nhất bằng 150%")
    bad_quote = Citation(chunk_id="139264:46", citation=P46.citation, quote="ba tháng tiền lương")
    unknown = Citation(chunk_id="999:1", citation="Luật lạ", quote="")
    s = state_with([P98, P46], citations=[good, bad_quote, unknown], regenerations=1)
    s["draft_answer"] = "Theo Điều 98 và Điều 200 thì..."
    out = verify_citations(s, make_deps([]))
    assert [c.chunk_id for c in out["citations"]] == ["139264:98"] and out["citations"][0].verified
    assert [c.chunk_id for c in out["rejected_citations"]] == ["139264:46", "999:1"]
    assert "ba tháng tiền lương" in out["generation_hint"]
    assert any("Điều 200" in w for w in out["warnings"])
    assert route_after_verify(out) == "generate"


def test_verify_het_luot_sinh_lai_thi_giu_phan_da_kiem(make_deps) -> None:
    bad = Citation(chunk_id="139264:46", citation=P46.citation, quote="không có trong đoạn")
    s = state_with([P98, P46], citations=[bad], regenerations=2)
    out = verify_citations(s, make_deps([]))
    assert out["generation_hint"] is None and out["citations"] == []
    assert any("Đã loại 1 trích dẫn" in w for w in out["warnings"])
    assert route_after_verify(out) == "critique"
