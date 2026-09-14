"""Test schema chunk: ranh giới giữa nguyên văn và phần ngữ cảnh tự thêm."""

from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from lawrag.data.schemas import Chunk, ChunkMetadata


def make_chunk(**kw) -> Chunk:
    meta_kw = kw.pop("meta", {})
    meta = ChunkMetadata(
        doc_id="139264",
        doc_num="45/2019/QH14",
        doc_title="Bộ luật Lao động",
        article_number="35",
        eff_status_code="HHL1P",
        eff_effect="expired_partial",
        snapshot_date=date(2026, 9, 14),
        **meta_kw,
    )
    fields = {
        "chunk_id": "139264:35",
        "doc_id": "139264",
        "level": "article",
        "position": 35,
        "text": "Người lao động có quyền đơn phương chấm dứt hợp đồng lao động...",
        "context_string": "Bộ luật Lao động > Chương III > Mục 3 > Điều 35",
        "metadata": meta,
    }
    fields.update(kw)
    return Chunk(**fields)


def test_embedding_text_prepends_context_but_text_stays_clean():
    chunk = make_chunk()
    assert chunk.embedding_text.startswith("Bộ luật Lao động > Chương III")
    assert chunk.text.startswith("Người lao động")
    assert "Chương III" not in chunk.text


def test_embedding_text_without_context_is_just_the_text():
    chunk = make_chunk(context_string="")
    assert chunk.embedding_text == chunk.text


def test_citation_includes_clause_when_present():
    assert make_chunk().citation == "Điều 35 Bộ luật Lao động 45/2019/QH14"
    clause = make_chunk(level="clause", parent_id="139264:35", meta={"clause_number": "2"})
    assert clause.citation == "Khoản 2 Điều 35 Bộ luật Lao động 45/2019/QH14"


def test_unknown_field_is_rejected_so_metadata_cannot_drift():
    with pytest.raises(ValidationError):
        make_chunk(meta={"linh_tinh": 1})
    with pytest.raises(ValidationError):
        make_chunk(level="paragraph")
