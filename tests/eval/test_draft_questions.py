"""Sinh câu hỏi nháp theo khía cạnh với LLM giả và retriever giả; hai bộ lọc tự động."""

from __future__ import annotations

from tests.agent.fakes import FakeLLM
from tests.retrieval.fakes import corpus, make_chunk

from lawrag.eval.draft_questions import (
    DraftItem,
    DraftSet,
    article_chunks,
    draft_questions,
    guidance_doc_ids,
    has_internal_reference,
)

RELATIONS = [{"source_doc_id": "152668", "target_doc_id": "139264", "reference_type": 9}]


def test_loc_tham_chieu_noi_bo() -> None:
    assert has_internal_reference("Theo quy định tại Điều này thì sao?")
    assert has_internal_reference("Khoản trên áp dụng cho ai?")
    assert not has_internal_reference("Tăng ca ngày thường được trả gấp mấy lần?")


def test_chi_lay_dieu_con_hieu_luc() -> None:
    kept = article_chunks(corpus())
    ids = {c.chunk_id for c in kept}
    assert "139264:98" in ids and "152668:5" in ids
    assert "139264:60" not in ids and "46744:1" not in ids  # Điều bị bãi bỏ, luật hết hiệu lực
    assert guidance_doc_ids(RELATIONS, "139264") == ["152668"]


def test_sinh_nhom_1_va_nhom_2_va_bo_cau_khong_tim_lai_duoc(fake_retriever) -> None:
    llm = FakeLLM(
        responses=[
            # Điều 98 (có nghị định hướng dẫn): ba câu, một câu cần cả hai đoạn, một câu tham chiếu nội bộ
            DraftSet(
                items=[
                    DraftItem(
                        aspect="mức",
                        question="Người lao động làm thêm giờ được trả lương thế nào?",
                        answer="150%",
                    ),
                    DraftItem(
                        aspect="hai văn bản",
                        question="Nghị định hướng dẫn hợp đồng lao động tiền lương làm thêm giờ thế nào?",
                        answer="...",
                        needs_both=True,
                    ),
                    DraftItem(aspect="xấu", question="Điều này áp dụng cho ai?", answer="..."),
                    DraftItem(
                        aspect="lạc",
                        question="Luật đất đai về tiền sử dụng đất nói gì?",
                        answer="...",
                    ),
                ]
            ),
        ]
    )
    chunk98 = make_chunk(
        "139264", "98", "Người lao động làm thêm giờ được trả lương tính theo đơn giá tiền lương"
    )
    chunk98 = chunk98.model_copy(
        update={
            "metadata": chunk98.metadata.model_copy(
                update={"article_title": "Tiền lương làm thêm giờ"}
            )
        }
    )
    questions, stats = draft_questions(
        llm,
        fake_retriever,
        [chunk98],
        relations=RELATIONS,
        snapshot_date="2026-09-14",
        limit=5,
        top_k_check=1,  # kho giả chỉ có 6 chunk nên phải siết để thấy bộ lọc hoạt động
    )
    assert stats["dropped_internal_ref"] == 1
    assert stats["dropped_not_in_top_k"] == 1  # câu đất đai tìm ra Luật Đất đai, không ra Điều 98
    assert [q.group for q in questions] == [1, 2]
    assert (
        questions[0].expected_refs[0].article_number == "98"
        and questions[0].annotator == "llm-draft"
    )
    assert {r.doc_id for r in questions[1].expected_refs} == {"139264", "152668"}
    assert (
        questions[0].id.startswith("draft-139264-98-")
        and questions[0].snapshot_date.isoformat() == "2026-09-14"
    )
    # Prompt có cả đoạn hướng dẫn của nghị định 145
    assert "Đoạn hướng dẫn" in llm.calls[0][-1].content


def test_dieu_dinh_nghia_tra_rong_thi_khong_co_cau_nao(fake_retriever) -> None:
    llm = FakeLLM(responses=[DraftSet(items=[])])
    questions, stats = draft_questions(llm, fake_retriever, [corpus()[0]])
    assert questions == [] and stats.get("kept", 0) == 0
