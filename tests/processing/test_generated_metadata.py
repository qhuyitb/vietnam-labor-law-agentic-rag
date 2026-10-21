"""Test cache metadata do máy sinh và lệnh tạo cache với LLM giả."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lawrag.processing.generate_article_metadata import ArticleMetadata, candidates, main
from lawrag.processing.generated_metadata import (
    matching_metadata,
    read_generated_metadata,
    source_hash,
)
from lawrag.storage.raw import RawStore

UNTITLED_HTML = (
    '<p class="prov-article">Điều 1.</p>'
    '<p class="prov-clause">1. Người lao động được nghỉ hằng năm.</p>'
)


def seed_store(root: Path) -> RawStore:
    store = RawStore(root)
    store.ensure()
    store.write_json(
        store.docs / "100.json",
        {
            "id": "100",
            "docNum": "1/2020/QH15",
            "title": "Luật thử nghiệm",
            "documentContent": {"content": UNTITLED_HTML},
        },
    )
    return store


def write_candidate_chunk(path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "chunk_id": "100:1",
                "doc_id": "100",
                "level": "article",
                "text": "Điều 1. Nội dung",
                "metadata": {
                    "unit": "article",
                    "article_number": "1",
                    "article_title": None,
                },
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )


def test_matching_metadata_requires_exact_source_hash():
    text = "nguyên văn Điều 1"
    rows = {
        "100:1": {
            "source_sha256": source_hash(text),
            "generated_title": "  Tiêu đề tạm  ",
            "generated_summary": " Tóm tắt tạm ",
        }
    }

    assert matching_metadata(rows, "100:1", text) == {
        "generated_title": "Tiêu đề tạm",
        "generated_summary": "Tóm tắt tạm",
    }
    assert matching_metadata(rows, "100:1", text + " đã sửa") is None


def test_read_cache_uses_last_duplicate_row(tmp_path):
    cache = tmp_path / "metadata.jsonl"
    cache.write_text(
        "\n".join(
            json.dumps(row)
            for row in (
                {"article_id": "100:1", "source_sha256": "old", "generated_title": "cũ"},
                {"article_id": "100:1", "source_sha256": "new", "generated_title": "mới"},
            )
        )
        + "\n",
        encoding="utf-8",
    )

    assert read_generated_metadata(cache)["100:1"]["generated_title"] == "mới"


def test_read_cache_reports_malformed_line_number(tmp_path):
    cache = tmp_path / "metadata.jsonl"
    cache.write_text('{"article_id":"ok"}\n{not json}\n', encoding="utf-8")

    with pytest.raises(ValueError, match=r"metadata\.jsonl:2"):
        read_generated_metadata(cache)


def test_candidates_reads_only_untitled_articles_in_chunks(tmp_path):
    store = seed_store(tmp_path / "raw")
    chunks = tmp_path / "chunks.jsonl"
    write_candidate_chunk(chunks)

    found = candidates(store, chunks)

    assert len(found) == 1
    assert found[0]["article_id"] == "100:1"
    assert found[0]["number"] == "1"
    assert found[0]["text"].startswith("Điều 1.")


def test_main_generates_cache_with_stubbed_llm(tmp_path, monkeypatch):
    import lawrag.agent.llm as llm_module
    import lawrag.processing.generate_article_metadata as generator
    from lawrag.config import get_settings

    store = seed_store(tmp_path / "raw")
    chunks = tmp_path / "chunks.jsonl"
    write_candidate_chunk(chunks)
    output = tmp_path / "out" / "metadata.jsonl"
    settings = get_settings()
    monkeypatch.setattr(generator, "get_settings", lambda: settings)
    monkeypatch.setattr(llm_module, "chat_model", lambda *_args, **_kwargs: object())
    monkeypatch.setattr(
        llm_module,
        "invoke_structured",
        lambda *_args, **_kwargs: ArticleMetadata(
            generated_title="Quyền nghỉ hằng năm",
            generated_summary="Người lao động được nghỉ hằng năm theo quy định.",
        ),
    )

    assert main(["--raw-dir", str(store.root), "--chunks", str(chunks), "--out", str(output)]) == 0
    row = read_generated_metadata(output)["100:1"]
    assert row["source_sha256"] == source_hash(candidates(store, chunks)[0]["text"])
    assert row["generated_title"] == "Quyền nghỉ hằng năm"
