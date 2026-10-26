"""Vị từ thuần và bộ lọc Qdrant phải cho cùng kết quả trên mọi tổ hợp hiệu lực."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from qdrant_client import QdrantClient, models
from tests.retrieval.fakes import FakeEmbedder, corpus, make_chunk, seed

from lawrag.retrieval.filters import (
    DOC_TYPES,
    RetrievalFilters,
    ToolFilters,
    is_live,
    matches,
    to_qdrant,
)
from lawrag.storage.qdrant import DENSE_VECTOR, payload_to_chunk

COLLECTION = "test"


@pytest.fixture
def store():
    client = QdrantClient(":memory:")
    chunks = corpus()
    seed(client, COLLECTION, chunks, FakeEmbedder())
    return client, chunks


def qdrant_ids(client: QdrantClient, filters: RetrievalFilters) -> set[str]:
    """Quét toàn bộ collection với bộ lọc, không cần vector truy vấn."""
    points, _ = client.scroll(
        collection_name=COLLECTION, scroll_filter=to_qdrant(filters), limit=100, with_payload=True
    )
    return {payload_to_chunk(p.payload).chunk_id for p in points}


def python_ids(chunks, filters: RetrievalFilters) -> set[str]:
    return {c.chunk_id for c in chunks if matches(c.metadata, filters, c.level)}


@pytest.mark.parametrize(
    "filters",
    [
        RetrievalFilters(),
        RetrievalFilters(validity="all"),
        RetrievalFilters(validity="all", domain=None),
        RetrievalFilters(doc_types=["Nghị định"]),
        RetrievalFilters(doc_ids=["139264"]),
        RetrievalFilters(doc_nums=["58/2014/QH13"], validity="all"),
        RetrievalFilters(domain="land"),
        RetrievalFilters(level="article"),
    ],
)
def test_python_predicate_and_qdrant_filter_agree(store, filters):
    client, chunks = store
    assert qdrant_ids(client, filters) == python_ids(chunks, filters)


def test_default_filter_keeps_live_articles_and_drops_the_rest(store):
    client, _ = store
    ids = qdrant_ids(client, RetrievalFilters())
    assert "139264:98" in ids and "139264:46" in ids
    assert "152668:5" in ids  # văn bản hết hiệu lực một phần, Điều này vẫn sống
    assert "139264:60" not in ids  # Điều bị bãi bỏ dù văn bản còn hiệu lực
    assert "46744:1" not in ids  # văn bản hết hiệu lực toàn bộ
    assert "999:1" not in ids  # khác lĩnh vực


def test_article_level_status_overrides_document_level():
    dead_in_live_doc = make_chunk(
        "1", "9", "x", eff_effect="in_force", article_eff_effect="expired_total"
    )
    live_in_partial_doc = make_chunk("1", "10", "x", eff_effect="expired_partial")
    unknown_code = make_chunk("1", "11", "x", eff_effect=None)
    assert not is_live(dead_in_live_doc.metadata)
    assert is_live(live_in_partial_doc.metadata)
    assert not is_live(unknown_code.metadata)


def test_no_conditions_means_no_qdrant_filter():
    assert to_qdrant(RetrievalFilters(validity="all", domain=None)) is None
    assert isinstance(to_qdrant(RetrievalFilters()), models.Filter)


def test_filter_applies_inside_vector_search_not_after(store):
    """Lọc rồi mới lấy top-k: dù top-k nhỏ, chunk còn hiệu lực vẫn phải xuất hiện."""
    client, _ = store
    query = FakeEmbedder().embed_query("tiền lương")
    res = client.query_points(
        collection_name=COLLECTION,
        query=query.dense,
        using=DENSE_VECTOR,
        query_filter=to_qdrant(RetrievalFilters(doc_types=["Nghị định"])),
        limit=1,
        with_payload=True,
    )
    assert [payload_to_chunk(p.payload).chunk_id for p in res.points] == ["152668:5"]


def test_superseded_document_is_dropped_by_both_python_and_qdrant():
    client = QdrantClient(":memory:")
    live = make_chunk("34095", "1", "tiền lương", eff_effect="in_force")
    old = make_chunk("34095", "2", "tiền lương", eff_effect="in_force")
    old = old.model_copy(
        update={"metadata": old.metadata.model_copy(update={"superseded_by_doc_id": "152668"})}
    )
    seed(client, COLLECTION, [live, old], FakeEmbedder())

    assert not is_live(old.metadata) and is_live(live.metadata)
    assert qdrant_ids(client, RetrievalFilters()) == {live.chunk_id}
    assert qdrant_ids(client, RetrievalFilters(validity="all")) == {live.chunk_id, old.chunk_id}


def test_payload_without_the_superseded_key_still_counts_as_live():
    """Point nạp trước khi có trường này (chưa chạy make index-payload) không bị loại nhầm."""
    client = QdrantClient(":memory:")
    chunk = make_chunk("139264", "98", "tiền lương", eff_effect="in_force")
    seed(client, COLLECTION, [chunk], FakeEmbedder())
    point = client.scroll(COLLECTION, limit=1)[0][0]
    client.delete_payload(COLLECTION, keys=["superseded_by_doc_id"], points=[point.id])

    assert qdrant_ids(client, RetrievalFilters()) == {chunk.chunk_id}


def test_article_level_partial_does_not_revive_a_dead_document():
    """Điều "hết hiệu lực một phần" trong văn bản hết hiệu lực toàn bộ vẫn chết (92/2009/NĐ-CP):
    hiệu lực cấp Điều chỉ được làm chunk chết thêm, không làm văn bản đã chết sống lại."""
    client = QdrantClient(":memory:")
    revived = make_chunk(
        "113253",
        "5",
        "tiền lương",
        eff_effect="expired_total",
        article_eff_effect="expired_partial",
    )
    partial_in_live_doc = make_chunk(
        "1", "6", "tiền lương", eff_effect="in_force", article_eff_effect="expired_partial"
    )
    seed(client, COLLECTION, [revived, partial_in_live_doc], FakeEmbedder())

    assert not is_live(revived.metadata) and is_live(partial_in_live_doc.metadata)
    assert qdrant_ids(client, RetrievalFilters()) == {partial_in_live_doc.chunk_id}


def test_valid_on_bien_trai_dong_bien_phai_mo() -> None:
    from datetime import date

    from lawrag.retrieval.filters import valid_on

    d = date(2024, 7, 1)
    assert valid_on(date(2024, 7, 1), None, d)  # bắt đầu đúng ngày hỏi: còn
    assert not valid_on(date(2022, 7, 1), date(2024, 7, 1), d)  # hết đúng ngày hỏi: không
    assert not valid_on(date(2024, 7, 2), None, d)  # chưa có hiệu lực
    assert valid_on(None, None, d)  # thiếu ngày coi là mở


def test_doc_types_must_be_values_that_exist_in_the_corpus():
    with pytest.raises(ValidationError, match="doc_types"):
        RetrievalFilters(doc_types=["law", "decree"])
    with pytest.raises(ValidationError, match="Nghị định"):  # lỗi nêu giá trị hợp lệ
        RetrievalFilters(doc_types=["nghidinh"])


def test_tool_filters_have_no_domain_and_reject_top_k():
    schema = ToolFilters.model_json_schema()
    assert "domain" not in schema["properties"]
    assert set(schema["properties"]["doc_types"]["anyOf"][0]["items"]["enum"]) == set(DOC_TYPES)
    for bad in ({"domain": "labor"}, {"top_k": 5}):
        with pytest.raises(ValidationError):
            ToolFilters(**bad)


def test_tool_filters_convert_to_retrieval_filters_with_the_labor_default():
    converted = ToolFilters(validity="all", doc_types=["Thông tư"], doc_nums=["10/2020/TT-BLĐTBXH"])

    assert converted.to_retrieval() == RetrievalFilters(
        validity="all", doc_types=["Thông tư"], doc_nums=["10/2020/TT-BLĐTBXH"], domain="labor"
    )


CHUNKS = Path(__file__).resolve().parents[2] / "data" / "processed" / "chunks.jsonl"


@pytest.mark.skipif(not CHUNKS.is_file(), reason="chưa có data/processed/chunks.jsonl")
def test_doc_type_literal_matches_the_corpus():
    in_corpus = set()
    for line in CHUNKS.read_text(encoding="utf-8").splitlines():
        in_corpus.add(json.loads(line)["metadata"].get("doc_type"))

    assert in_corpus == set(DOC_TYPES)


def test_tool_filter_luat_also_matches_bo_luat_so_the_labor_code_is_not_filtered_out():
    # Bộ luật Lao động có doc_type "Bộ luật": mô hình chọn "Luật" không được làm mất nó
    bo_luat = make_chunk("bl", "1", "văn bản", doc_type="Bộ luật").metadata
    thong_tu = make_chunk("tt", "1", "văn bản", doc_type="Thông tư").metadata

    converted = ToolFilters(doc_types=["Luật"]).to_retrieval()

    assert converted.doc_types == ["Luật", "Bộ luật"]
    assert matches(bo_luat, converted) and not matches(thong_tu, converted)
    condition = next(c for c in to_qdrant(converted).must if getattr(c, "key", "") == "doc_type")
    assert set(condition.match.any) == {"Luật", "Bộ luật"}


def test_tool_filter_alias_keeps_other_types_and_has_no_duplicates():
    assert ToolFilters(doc_types=["Luật", "Nghị định"]).to_retrieval().doc_types == [
        "Luật",
        "Bộ luật",
        "Nghị định",
    ]
    assert ToolFilters(doc_types=["Luật", "Bộ luật"]).to_retrieval().doc_types == [
        "Luật",
        "Bộ luật",
    ]
    assert ToolFilters(doc_types=["Bộ luật"]).to_retrieval().doc_types == ["Bộ luật"]
    assert ToolFilters().to_retrieval().doc_types is None
    # RetrievalFilters bên trong không tự mở rộng
    assert RetrievalFilters(doc_types=["Luật"]).doc_types == ["Luật"]
