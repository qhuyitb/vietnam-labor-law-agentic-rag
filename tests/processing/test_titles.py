"""Sinh tiêu đề tạm cho Điều không có tiêu đề: chỉ đụng chunk thiếu tiêu đề, một lượt LLM mỗi Điều."""

from __future__ import annotations

from pathlib import Path

from tests.agent.fakes import FakeLLM
from tests.retrieval.fakes import make_chunk

from lawrag.processing.titles import TitleDraft, generate_titles, main, read_chunks, write_chunks


def untitled(doc: str, article: str, text: str, clause: str | None = None):
    c = make_chunk(doc, article, text, clause=clause)
    return c.model_copy(update={"metadata": c.metadata.model_copy(update={"article_title": None})})


def titled(doc: str, article: str, text: str):
    c = make_chunk(doc, article, text)
    return c.model_copy(
        update={"metadata": c.metadata.model_copy(update={"article_title": "Có sẵn"})}
    )


def test_chi_sinh_cho_dieu_thieu_tieu_de_va_gop_cac_khoan() -> None:
    chunks = [
        titled("1", "1", "Điều có tiêu đề"),
        untitled("1", "2", "Khoản 1 của Điều 2", clause="1"),
        untitled("1", "2", "Khoản 2 của Điều 2", clause="2"),
        untitled("1", "3", "Điều 3 không tiêu đề"),
    ]
    llm = FakeLLM(
        responses=[
            TitleDraft(title="Thời giờ làm việc", summary="Quy định giờ làm."),
            TitleDraft(title="Trợ cấp", summary=""),
        ]
    )
    out, stats = generate_titles(llm, chunks)
    assert stats == {"articles": 2, "calls": 2, "chunks_updated": 3}
    assert out[0].metadata.generated_title is None
    assert out[1].metadata.generated_title == "Thời giờ làm việc" == out[2].metadata.generated_title
    assert out[1].metadata.generated_summary == "Quy định giờ làm."
    assert (
        out[3].metadata.generated_title == "Trợ cấp" and out[3].metadata.generated_summary is None
    )
    # Cả hai Khoản được ghép vào một prompt
    body = llm.calls[0][-1].content
    assert "Khoản 1 của Điều 2" in body and "Khoản 2 của Điều 2" in body
    # embedding_text dùng tiêu đề tạm, text và citation thì không
    assert "[tiêu đề tạm do máy sinh] Thời giờ làm việc" in out[1].embedding_text
    assert "Thời giờ" not in out[1].text and "Thời giờ" not in out[1].citation


def test_only_missing_va_limit_va_llm_hong() -> None:
    a = untitled("1", "5", "a")
    a = a.model_copy(
        update={"metadata": a.metadata.model_copy(update={"generated_title": "đã có"})}
    )
    b = untitled("1", "6", "b")
    c = untitled("1", "7", "c")
    llm = FakeLLM(responses=["không phải json", "vẫn hỏng"])
    out, stats = generate_titles(llm, [a, b, c], only_missing=True, limit=1)
    assert stats["articles"] == 1 and out[0].metadata.generated_title == "đã có"
    assert out[1].metadata.generated_title is None  # LLM hỏng thì để nguyên, không ném


def test_cli_ghi_lai_file(tmp_path: Path, monkeypatch, capsys) -> None:
    path = tmp_path / "chunks.jsonl"
    write_chunks(path, [untitled("1", "9", "nội dung")])
    monkeypatch.setattr(
        "lawrag.agent.llm.make_llm",
        lambda settings: FakeLLM(responses=[TitleDraft(title="Tiêu đề mới")]),
    )
    assert main(["--chunks", str(path)]) == 0
    assert read_chunks(path)[0].metadata.generated_title == "Tiêu đề mới"
    assert "lượt LLM: 1" in capsys.readouterr().out
