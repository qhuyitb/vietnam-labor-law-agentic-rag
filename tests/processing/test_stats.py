"""Thống kê kho trên bộ chunk nhỏ tự dựng; nội dung là dữ liệu tổng hợp, không phải luật thật."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from lawrag.processing.stats import (
    approx_tokens,
    collect,
    decade_label,
    length_summary,
    main,
    percentile,
    render_markdown,
)
from lawrag.schemas import Chunk, ChunkMetadata


def make_chunk(
    chunk_id: str,
    doc_id: str,
    *,
    level: str = "article",
    article: str | None = "1",
    text: str = "văn bản mẫu",
    doc_type: str | None = "Luật",
    issued: date | None = date(2019, 11, 20),
    effect: str | None = "in_force",
    article_effect: str | None = None,
    generated_title: str | None = None,
    conflict: bool = False,
    superseded_by: str | None = None,
) -> Chunk:
    return Chunk(
        chunk_id=chunk_id,
        doc_id=doc_id,
        level=level,
        text=text,
        context_string="Văn bản mẫu > Điều",
        metadata=ChunkMetadata(
            doc_id=doc_id,
            doc_title="Văn bản mẫu",
            doc_type=doc_type,
            issue_date=issued,
            eff_effect=effect,
            article_eff_effect=article_effect,
            article_number=article,
            generated_title=generated_title,
            validity_conflict=conflict,
            superseded_by_doc_id=superseded_by,
            snapshot_date=date(2026, 10, 1),
        ),
    )


@pytest.fixture
def chunks() -> list[Chunk]:
    return [
        make_chunk("a:1", "a", article="1", text="x" * 30),
        # Khoản của Điều 1: cùng Điều nên không tăng số Điều
        make_chunk("a:1:1", "a", level="clause", article="1", text="y" * 60),
        make_chunk("a:2", "a", article="2", generated_title="tiêu đề máy sinh"),
        make_chunk(
            "b:1",
            "b",
            doc_type="Nghị định",
            issued=date(1996, 5, 1),
            effect="expired_total",
            article_effect="expired_total",
            conflict=True,
            superseded_by="a",
        ),
        # Phụ lục không tính vào số Điều
        make_chunk("b:pl", "b", level="appendix", article="1", doc_type="Nghị định"),
        make_chunk("c:1", "c", doc_type=None, issued=None, effect=None),
    ]


SCOPE = [
    {"doc_id": "a", "keep": True, "rule": "labor_title"},
    {"doc_id": "b", "keep": True, "rule": "labor_title"},
    {"doc_id": "c", "keep": True, "rule": "labor_title"},
    {"doc_id": "d", "keep": True, "rule": "labor_title"},
    {"doc_id": "e", "keep": False, "rule": "local_government"},
    {"doc_id": "f", "keep": False, "rule": "local_government"},
]


def test_percentile_is_nearest_rank_and_summary_handles_empty():
    assert percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 50) == 5
    assert percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 95) == 10
    assert percentile([], 50) == 0
    assert length_summary([]) == {"min": 0, "median": 0, "p90": 0, "p99": 0, "max": 0}
    assert length_summary([5, 1, 3])["max"] == 5
    assert approx_tokens("a" * 30) == 10 and approx_tokens("") == 1


def test_decade_label():
    assert decade_label(date(1996, 5, 1)) == "1990–1999"
    assert decade_label(date(2026, 1, 1)) == "2020–2029"
    assert decade_label(None) == "(không rõ)"


def test_funnel_documents_and_articles(chunks):
    stats = collect(chunks, raw_docs=7, scope_rows=SCOPE)

    assert stats["funnel"] == {
        "raw_files": 7,
        "scope_decided": 6,
        "scope_kept": 4,
        "docs_with_chunks": 3,
        "kept_without_chunks": 1,
    }
    assert stats["scope_dropped_by_rule"] == {"local_government": 2}
    assert stats["docs_by_type"] == {"Luật": 1, "Nghị định": 1, "(không rõ)": 1}
    assert stats["docs_by_decade"] == {"1990–1999": 1, "2010–2019": 1, "(không rõ)": 1}
    assert stats["chunks"]["total"] == 6
    assert stats["chunks"]["by_level"] == {"article": 4, "clause": 1, "appendix": 1}
    # a:1 (có thêm Khoản), a:2, b:1, c:1; phụ lục b:pl không tính
    assert stats["chunks"]["articles"] == 4


def test_generated_title_and_validity_counts(chunks):
    stats = collect(chunks, raw_docs=3, scope_rows=SCOPE)

    assert stats["generated_title"] == {
        "chunks": 1,
        "chunks_total": 6,
        "articles": 1,
        "articles_total": 4,
    }
    validity = stats["validity"]
    assert validity["docs_by_effect"] == {"in_force": 1, "expired_total": 1, "(không rõ)": 1}
    assert validity["chunks_by_effect"] == {"in_force": 4, "expired_total": 1, "(không rõ)": 1}
    assert validity["chunks_by_article_effect"] == {"theo văn bản": 5, "expired_total": 1}
    assert validity["chunks_with_conflict"] == 1  # chỉ b:1 đặt cờ
    assert validity["chunks_superseded"] == 1


def test_lengths_use_text_and_embedding_text(chunks):
    stats = collect(chunks, raw_docs=3, scope_rows=SCOPE)

    assert stats["length"]["text_chars"]["max"] == 60
    assert stats["length"]["text_chars"]["min"] == len("văn bản mẫu")
    # embedding_text dài hơn text vì có thêm chuỗi ngữ cảnh
    assert stats["length"]["embedding_chars"]["max"] > stats["length"]["text_chars"]["max"]
    assert stats["length"]["text_tokens"]["max"] == 20


def test_render_markdown_has_every_section_and_is_deterministic(chunks):
    stats = collect(chunks, raw_docs=7, scope_rows=SCOPE)
    first = render_markdown(stats)

    for heading in (
        "# Thống kê kho dữ liệu",
        "## Phễu văn bản",
        "## Văn bản theo loại",
        "## Văn bản theo thập kỷ ban hành",
        "## Điều và chunk",
        "## Độ dài chunk",
        "## Tiêu đề do máy sinh",
        "## Hiệu lực",
    ):
        assert heading in first
    assert "Snapshot: 2026-10-01" in first
    assert render_markdown(stats) == first


def test_main_writes_markdown_and_reports_missing_chunks(tmp_path: Path, chunks, capsys):
    processed = tmp_path / "processed"
    processed.mkdir()
    (processed / "chunks.jsonl").write_text(
        "".join(c.model_dump_json() + "\n" for c in chunks), encoding="utf-8"
    )
    (processed / "scope.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in SCOPE), encoding="utf-8"
    )
    raw = tmp_path / "raw" / "docs"
    raw.mkdir(parents=True)
    for name in ("a", "b", "c"):
        (raw / f"{name}.json").write_text("{}", encoding="utf-8")
    out = tmp_path / "stats.md"

    code = main(
        [
            "--chunks", str(processed / "chunks.jsonl"),
            "--scope", str(processed / "scope.jsonl"),
            "--raw-dir", str(tmp_path / "raw"),
            "--out", str(out),
        ]
    )  # fmt: skip

    assert code == 0
    assert "| Đã tải về (`data/raw/docs`) | 3 |" in out.read_text(encoding="utf-8")
    assert "3 văn bản, 4 Điều, 6 chunk" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="make process"):
        main(["--chunks", str(tmp_path / "khong-co.jsonl"), "--out", str(out)])


def test_kept_without_chunks_is_a_set_difference_and_gets_a_reason():
    info = {
        "d": {"doc_num": "13-TC/HCVX", "year": "1993", "effect": "expired_total",
              "text_chars": 0, "attachment": "13.doc"},
        "x": {"doc_num": "99/2000/ND-CP", "year": "2000", "effect": "in_force",
              "text_chars": 5000, "attachment": None},
    }  # fmt: skip
    # "x" có chunk nhưng không được giữ theo phạm vi: không được làm số "thiếu chunk" lệch đi
    chunks = [make_chunk("a:1", "a"), make_chunk("x:1", "x")]
    scope = [
        {"doc_id": "a", "keep": True},
        {"doc_id": "d", "keep": True},
        {"doc_id": "e", "keep": True},
    ]

    stats = collect(chunks, raw_docs=3, scope_rows=scope, doc_info=info)

    assert stats["funnel"]["kept_without_chunks"] == 2
    by_id = {row["doc_id"]: row for row in stats["without_chunks"]}
    assert set(by_id) == {"d", "e"}
    assert by_id["d"]["reason"] == "nguồn không có toàn văn"
    assert by_id["e"]["reason"] == "(không rõ)"  # không có thông tin trong manifest


def test_reason_separates_missing_fulltext_from_parser_failure():
    from lawrag.processing.stats import missing_reason

    assert missing_reason({"text_chars": 94}) == "nguồn không có toàn văn"
    assert missing_reason({"text_chars": 471}) == "parser không tách được"
    assert missing_reason(None) == "(không rõ)"


def test_render_lists_documents_without_chunks_and_data_version(chunks):
    info = {"d": {"doc_num": "13-TC/HCVX", "year": "1993", "effect": "expired_total",
                  "text_chars": 0, "attachment": "13.doc"}}  # fmt: skip
    stats = collect(chunks, raw_docs=7, scope_rows=SCOPE, doc_info=info)
    stats["chunks_sha256"] = "abc123def456"
    stats["index_tag"] = "index-2026-10-01-v8"

    text = render_markdown(stats)

    assert "`chunks.jsonl` sha256 `abc123def456`, index `index-2026-10-01-v8`" in text
    assert "| 13-TC/HCVX | 1993 | expired_total | 0 | 13.doc | nguồn không có toàn văn |" in text
    assert "parser không tách được Điều" not in text  # câu cũ viết cứng đã bỏ
