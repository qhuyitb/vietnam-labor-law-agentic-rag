"""`Passage.rerank_text` phải trùng từng ký tự với `Chunk.embedding_text` (chuỗi rerank đã tune)."""

from __future__ import annotations

from tests.retrieval.fakes import make_chunk

from lawrag.tools.base import Passage


def _with_generated(chunk, title, summary):
    meta = chunk.metadata.model_copy(
        update={"generated_title": title, "generated_summary": summary, "article_title": None}
    )
    return chunk.model_copy(update={"metadata": meta})


def test_rerank_text_trung_embedding_text_khi_khong_co_tieu_de_may_sinh() -> None:
    chunk = make_chunk("139264", "98", "Người lao động làm thêm giờ được trả lương ...")
    assert Passage.from_chunk(chunk).rerank_text == chunk.embedding_text


def test_rerank_text_trung_embedding_text_khi_co_tieu_de_may_sinh() -> None:
    chunk = _with_generated(
        make_chunk("10427", "121", "Người sử dụng lao động chỉ được sử dụng ..."),
        "Sử dụng lao động chưa thành niên",
        "Chỉ được sử dụng vào công việc phù hợp sức khỏe.",
    )
    passage = Passage.from_chunk(chunk)
    assert passage.generated_title == "Sử dụng lao động chưa thành niên"
    assert passage.rerank_text == chunk.embedding_text
    assert "[tiêu đề tạm do máy sinh]" in passage.rerank_text
    assert "máy sinh" not in passage.text and "máy sinh" not in passage.citation


def test_passage_mang_ngay_ban_hanh() -> None:
    from datetime import date

    chunk = make_chunk("139264", "98", "x")
    meta = chunk.metadata.model_copy(update={"issue_date": date(2019, 11, 20)})
    passage = Passage.from_chunk(chunk.model_copy(update={"metadata": meta}))
    assert passage.issue_date == date(2019, 11, 20)


def test_passage_mang_validity_hint_tu_chunk() -> None:
    chunk = make_chunk("1", "2", "Nội dung", doc_num="1/2020/NĐ-CP")
    meta = chunk.metadata.model_copy(update={"validity_hint": "cần kiểm"})
    assert (
        Passage.from_chunk(chunk.model_copy(update={"metadata": meta})).validity_hint == "cần kiểm"
    )
