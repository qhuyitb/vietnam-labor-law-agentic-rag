"""Vị từ thuần và bộ lọc Qdrant phải cho cùng kết quả trên mọi tổ hợp hiệu lực."""

from __future__ import annotations

import pytest
from qdrant_client import QdrantClient, models
from tests.retrieval.fakes import FakeEmbedder, corpus, make_chunk, seed

from lawrag.retrieval.filters import RetrievalFilters, is_live, matches, to_qdrant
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


# --- lọc theo thời điểm áp dụng (as_of) ---------------------------------------------------

from datetime import date  # noqa: E402

from lawrag.retrieval.filters import valid_on  # noqa: E402


@pytest.fixture
def dated_store():
    """Luật cũ hết hiệu lực 01/01/2021, luật mới có hiệu lực từ ngày đó, và một văn bản không có ngày."""
    client = QdrantClient(":memory:")
    chunks = [
        make_chunk(
            "old",
            "114",
            "Nghỉ hằng năm 12 ngày theo luật cũ",
            doc_num="10/2012/QH13",
            eff_effect="expired_total",
            eff_from=date(2013, 5, 1),
            eff_to=date(2021, 1, 1),
        ),
        make_chunk(
            "new",
            "113",
            "Nghỉ hằng năm 12 ngày theo luật mới",
            doc_num="45/2019/QH14",
            eff_effect="in_force",
            eff_from=date(2021, 1, 1),
        ),
        make_chunk("undated", "1", "Văn bản không ghi ngày hiệu lực", eff_effect="in_force"),
    ]
    seed(client, COLLECTION, chunks, FakeEmbedder())
    return client, chunks


@pytest.mark.parametrize(
    ("as_of", "expected"),
    [
        (date(2018, 6, 1), {"old:114", "undated:1"}),
        (date(2020, 12, 31), {"old:114", "undated:1"}),
        (date(2021, 1, 1), {"new:113", "undated:1"}),  # ngày hết hiệu lực không còn áp dụng
        (date(2012, 1, 1), {"undated:1"}),  # trước khi luật cũ có hiệu lực
    ],
)
def test_as_of_giu_van_ban_co_hieu_luc_vao_ngay_do(dated_store, as_of, expected):
    client, chunks = dated_store
    filters = RetrievalFilters(as_of=as_of)
    assert python_ids(chunks, filters) == expected
    assert qdrant_ids(client, filters) == expected


def test_as_of_bo_qua_quy_tac_hieu_luc_hien_hanh(dated_store):
    """Không có as_of thì luật cũ bị loại vì đã hết hiệu lực; có as_of thì theo ngày."""
    client, chunks = dated_store
    assert "old:114" not in qdrant_ids(client, RetrievalFilters())
    assert "old:114" in qdrant_ids(client, RetrievalFilters(as_of=date(2019, 1, 1)))


def test_valid_on_khoang_ngay_mo():
    assert valid_on(None, None, date(2000, 1, 1))
    assert valid_on(date(2021, 1, 1), None, date(2021, 1, 1))
    assert not valid_on(None, date(2021, 1, 1), date(2021, 1, 1))
