"""Bốn tool truy xuất trên Qdrant giả và SQLite trong bộ nhớ."""

from __future__ import annotations

import pytest
from qdrant_client import QdrantClient
from sqlalchemy.orm import Session
from tests.retrieval.fakes import FakeEmbedder, FakeReranker, corpus, seed
from tests.tools.fakes import make_context

from lawrag.retrieval.filters import ToolFilters
from lawrag.retrieval.keyword import SparseSearch
from lawrag.retrieval.retriever import Retriever
from lawrag.retrieval.semantic import SemanticSearch
from lawrag.storage.models import DocRelation
from lawrag.tools.base import ToolContext, ToolUnavailableError
from lawrag.tools.get_related_documents import (
    GetRelatedDocumentsInput,
    get_related_documents,
)
from lawrag.tools.keyword_search import KeywordSearchInput, keyword_search
from lawrag.tools.lookup_definition import LookupDefinitionInput, lookup_definition
from lawrag.tools.search_legal import SearchLegalInput, search_legal


@pytest.fixture
def ctx() -> ToolContext:
    client = QdrantClient(":memory:")
    embedder = FakeEmbedder()
    collection = "tool_search"
    seed(client, collection, corpus(), embedder)
    retriever = Retriever(
        SemanticSearch(client, collection, embedder),
        SparseSearch(client, collection, embedder),
        FakeReranker(),
        top_k=10,
        keep=8,
    )
    db = make_context()
    return ToolContext(engine=db.engine, retriever=retriever)


def test_search_legal_returns_passages_and_expands_labor_abbreviations(ctx):
    result = search_legal(ctx, SearchLegalInput(query="TCTV tính theo tiền lương"))

    assert result.passages
    assert not ctx.retriever._reranker.calls
    assert "trợ cấp thôi việc" in result.expanded_query
    assert all(passage.doc_id and passage.citation and passage.text for passage in result.passages)


def test_search_legal_respects_top_k(ctx):
    result = search_legal(ctx, SearchLegalInput(query="tiền lương", top_k=1))
    assert len(result.passages) <= 1


def test_keyword_search_returns_sparse_passages(ctx):
    result = keyword_search(ctx, KeywordSearchInput(query="145/2020/NĐ-CP", top_k=5))

    assert result.passages
    assert any(passage.doc_num == "145/2020/NĐ-CP" for passage in result.passages)


def test_search_tools_warn_when_a_named_expired_document_is_filtered(ctx):
    search = search_legal(ctx, SearchLegalInput(query="tiền lương 58/2014/QH13"))
    keyword = keyword_search(ctx, KeywordSearchInput(query="tiền lương 58/2014/QH13"))

    assert search.hidden_doc_nums == ["58/2014/QH13"]
    assert keyword.hidden_doc_nums == ["58/2014/QH13"]
    assert "get_document_status" in search.message
    assert all(p.doc_num != "58/2014/QH13" for p in search.passages)


def test_related_documents_returns_in_and_out_edges_with_source_direction(ctx):
    result = get_related_documents(
        ctx,
        GetRelatedDocumentsInput(ref="45/2019/QH14", relation="guidance", direction="in"),
    )

    assert result.found and result.document.doc_id == "139264"
    assert len(result.related) == 1
    assert result.related[0].doc_id == "152668"
    assert result.related[0].direction == "in"
    assert result.related[0].in_corpus


def test_related_documents_nhan_passage_id_va_quy_ve_van_ban(ctx):
    """Lượt 26/10: mô hình truyền passage_id lấy từ Observation (`139264:98`) vào `ref`."""
    for ref in ("139264:25", "139264:25:1"):
        result = get_related_documents(
            ctx, GetRelatedDocumentsInput(ref=ref, relation="guidance", direction="in")
        )
        assert result.found and result.document.doc_id == "139264"
        assert [r.doc_id for r in result.related] == ["152668"]
    missing = get_related_documents(
        ctx, GetRelatedDocumentsInput(ref="139264:9999", relation="guidance", direction="in")
    )
    assert not missing.found and "truyền số hiệu" in missing.message


def test_related_documents_reports_external_documents_and_filters_relation(ctx):
    result = get_related_documents(
        ctx,
        GetRelatedDocumentsInput(ref="45/2019/QH14", relation="amendment", direction="in"),
    )

    assert len(result.related) == 1
    assert not result.related[0].in_corpus
    assert result.related[0].source_url.endswith("179262")
    assert result.related[0].doc_num == "28/2018/QH14"
    assert result.related[0].title.startswith("Luật số 28/2018/QH14")
    assert "chưa nạp" in result.message and "get_document không đọc được" in result.message


def test_related_documents_prioritizes_genealogy_and_reports_both_directions_and_limit(ctx):
    with Session(ctx.engine) as session, session.begin():
        session.add_all(
            [
                DocRelation(
                    source_doc_id="139264",
                    target_doc_id="external-out",
                    reference_type=12,
                    label_vi="x",
                    group="genealogy",
                ),
                DocRelation(
                    source_doc_id="external-in",
                    target_doc_id="139264",
                    reference_type=3,
                    label_vi="x",
                    group="open_citation",
                ),
                DocRelation(
                    source_doc_id="139264",
                    target_doc_id="external-citation",
                    reference_type=4,
                    label_vi="x",
                    group="open_citation",
                ),
            ]
        )

    result = get_related_documents(
        ctx,
        GetRelatedDocumentsInput(ref="45/2019/QH14", direction="both", limit=3),
    )

    assert result.found and len(result.related) == 3
    assert result.total == 5 and result.truncated
    assert {item.direction for item in result.related} == {"in", "out"}
    assert all(item.reference_type in {9, 10, 12} for item in result.related)
    assert "3/5" in result.message and "\u0111\u00e3 c\u1eaft" in result.message


def test_related_documents_returns_candidates_for_ambiguous_reference(ctx):
    result = get_related_documents(ctx, GetRelatedDocumentsInput(ref="145/2020"))
    assert not result.found and len(result.candidates) == 2 and not result.related


def test_lookup_definition_prefers_exact_normalized_term_and_returns_source_passage(ctx):
    result = lookup_definition(ctx, LookupDefinitionInput(term="NGƯỜI LAO ĐỘNG"))

    assert result.found and len(result.definitions) == 1
    definition = result.definitions[0]
    assert definition.exact
    assert definition.passage.passage_id == "139264:24:idx1"
    assert definition.passage.doc_num == "45/2019/QH14"


def test_lookup_definition_uses_substring_only_when_no_exact_term_exists(ctx):
    result = lookup_definition(ctx, LookupDefinitionInput(term="lao động"))
    assert result.found and not any(item.exact for item in result.definitions)


def test_lookup_definition_can_be_scoped_to_a_document(ctx):
    result = lookup_definition(
        ctx,
        LookupDefinitionInput(term="người lao động", scope="45/2019/QH14"),
    )
    assert result.found and all(item.passage.doc_id == "139264" for item in result.definitions)


def test_lookup_definition_returns_candidates_for_unresolved_scope(ctx):
    result = lookup_definition(
        ctx,
        LookupDefinitionInput(term="nguoi lao dong", scope="145/2020"),
    )
    assert not result.found and not result.definitions
    assert len(result.candidates) == 2
    assert "Nhi\u1ec1u v\u0103n b\u1ea3n kh\u1edbp" in result.message


def test_retrieval_tools_report_missing_dependencies():
    with pytest.raises(ToolUnavailableError, match="retriever"):
        search_legal(ToolContext(), SearchLegalInput(query="thời gian thử việc"))
    with pytest.raises(ToolUnavailableError, match="cơ sở dữ liệu"):
        get_related_documents(ToolContext(), GetRelatedDocumentsInput(ref="45/2019/QH14"))


@pytest.mark.parametrize("name", ["search_legal", "keyword_search"])
def test_search_tools_reject_unknown_filter_fields(name):
    from lawrag.agent.toolbox import parse_args

    with pytest.raises(ValueError, match="domain"):
        parse_args(name, {"query": "tiền lương", "filters": {"domain": "social_insurance"}})
    with pytest.raises(ValueError, match="foo"):
        parse_args(name, {"query": "tiền lương", "filters": {"foo": 1}})


@pytest.mark.parametrize("name", ["search_legal", "keyword_search"])
def test_top_k_dat_nham_trong_filters_duoc_chuyen_ra_ngoai(name):
    """Buổi đo 25/10: 36/47 lượt LỖI là `filters.top_k`; sửa luôn thay vì tốn một lượt tool."""
    from lawrag.agent.toolbox import parse_args

    params = parse_args(name, {"query": "tiền lương", "filters": {"top_k": 5, "level": "article"}})
    assert params.top_k == 5 and params.filters.level == "article"
    # top_k ngoài đã có thì giữ giá trị ngoài
    params = parse_args(name, {"query": "tiền lương", "top_k": 3, "filters": {"top_k": 7}})
    assert params.top_k == 3


@pytest.mark.parametrize("name", ["search_legal", "keyword_search"])
def test_doc_types_mo_hinh_van_gui_thi_bo_de_tim_moi_loai_van_ban(name):
    """Buổi đo 26/10: 25/64 lượt lọc chỉ chọn Luật và Nghị định, tự loại Thông tư (deviation #57)."""
    from lawrag.agent.toolbox import parse_args

    params = parse_args(
        name,
        {
            "query": "giới hạn giờ làm việc trong tuần",
            "filters": {"doc_types": ["Luật", "Nghị định"], "validity": "all", "top_k": 4},
        },
    )
    assert params.filters == ToolFilters(validity="all")
    assert params.top_k == 4
    assert parse_args(name, {"query": "tiền lương", "filters": {"doc_types": []}}).filters == (
        ToolFilters()
    )


@pytest.mark.parametrize("name", ["search_legal", "keyword_search"])
def test_search_tool_schema_hides_domain_and_doc_types(name):
    from lawrag.agent.toolbox import tool_specs

    spec = next(s for s in tool_specs() if s["function"]["name"] == name)
    filters = str(spec["function"]["parameters"]["$defs"]["ToolFilters"])

    assert "doc_nums" in filters and "validity" in filters
    assert "domain" not in filters
    assert "doc_types" not in filters and "Thông tư" not in filters
    assert "loại văn bản" not in str(spec)  # mô tả cũng không gợi ý lọc theo loại văn bản


def test_search_tools_apply_valid_filters_through_to_retrieval(ctx):
    filters = ToolFilters(doc_nums=["145/2020/NĐ-CP"])

    legal = search_legal(ctx, SearchLegalInput(query="tiền lương", filters=filters))
    keyword = keyword_search(ctx, KeywordSearchInput(query="tiền lương", filters=filters))

    for result in (legal, keyword):
        assert result.passages
        assert {passage.doc_num for passage in result.passages} == {"145/2020/NĐ-CP"}


@pytest.mark.parametrize("tool", ["search_legal", "keyword_search"])
def test_loc_so_hieu_doan_sai_ra_0_doan_thi_tim_lai_khong_loc(ctx, tool):
    """Buổi đo 25/10, q5-28: mô hình lọc `14/2014/QH13` (không có trong kho) và nhận 0 đoạn."""
    filters = ToolFilters(doc_nums=["14/2014/QH13"])
    if tool == "search_legal":
        result = search_legal(ctx, SearchLegalInput(query="tiền lương", filters=filters))
    else:
        result = keyword_search(ctx, KeywordSearchInput(query="tiền lương", filters=filters))

    assert result.passages
    assert result.relaxed_filters == ["doc_nums=['14/2014/QH13']"]
    assert "đã tìm lại không có các bộ lọc đó" in result.message
    assert "Không đoán số hiệu" in result.message


def test_loc_dung_van_ban_co_ket_qua_thi_khong_noi_loc(ctx):
    filters = ToolFilters(doc_nums=["145/2020/NĐ-CP"])
    result = search_legal(ctx, SearchLegalInput(query="tiền lương", filters=filters))

    assert result.passages and all(p.doc_num == "145/2020/NĐ-CP" for p in result.passages)
    assert result.relaxed_filters == [] and result.message == ""


def test_relaxed_giu_validity_va_level():
    filters = ToolFilters(validity="all", level="clause", doc_ids=["1"], doc_nums=["x"])
    relaxed, dropped = filters.relaxed()
    assert relaxed == ToolFilters(validity="all", level="clause")
    assert dropped == ["doc_nums=['x']", "doc_ids=['1']"]
    assert ToolFilters().relaxed() == (ToolFilters(), [])


@pytest.mark.parametrize("name", ["get_document", "get_document_status", "get_related_documents"])
def test_validity_thua_o_tool_tra_cuu_duoc_bo(name):
    """26/10 tối: 3 lượt LỖI vì mô hình chép `validity` của tool tìm kiếm sang get_document_status."""
    from lawrag.agent.toolbox import parse_args

    params = parse_args(name, {"ref": "45/2019/QH14", "validity": "all"})
    assert params.ref == "45/2019/QH14"


@pytest.mark.parametrize("direction", ["in", "out", "both"])
def test_related_documents_tra_thang_van_ban_thay_truc_tiep(ctx, direction):
    """Trace q3-12 (26/10 tối): mô hình hỏi văn bản thay 90/2019 bằng `direction="out"` và nhận về
    văn bản 90/2019 đã thay. Văn bản thay trực tiếp trả riêng, không phụ thuộc chiều cạnh."""
    result = get_related_documents(
        ctx,
        GetRelatedDocumentsInput(ref="27/2014/NĐ-CP", relation="replacement", direction=direction),
    )

    replacer = result.direct_replacement
    assert replacer is not None and replacer.doc_id == "152668"
    assert replacer.doc_num == "145/2020/NĐ-CP" and replacer.in_corpus
    assert replacer.eff_from == "2021-02-01"
    assert "văn bản thay thế trực tiếp: 145/2020/NĐ-CP" in result.message
    assert result.document.replaced_directly_by_doc_id == "152668"


def test_related_documents_khong_hoi_thay_the_thi_khong_tra_van_ban_thay(ctx):
    result = get_related_documents(
        ctx, GetRelatedDocumentsInput(ref="27/2014/NĐ-CP", relation="guidance")
    )
    assert result.direct_replacement is None
    all_rel = get_related_documents(ctx, GetRelatedDocumentsInput(ref="27/2014/NĐ-CP"))
    assert all_rel.direct_replacement is not None
    alive = get_related_documents(
        ctx, GetRelatedDocumentsInput(ref="45/2019/QH14", relation="replacement")
    )
    assert alive.direct_replacement is None


@pytest.mark.parametrize("name", ["get_document", "get_document_status", "get_related_documents"])
def test_lookup_tools_drop_validity_and_as_of_copied_from_search_filters(name):
    from lawrag.agent.toolbox import parse_args

    args = {"ref": "45/2019/QH14", "validity": "all", "as_of": "2026-09-09"}
    params = parse_args(name, args)
    dumped = params.model_dump()
    assert dumped["ref"] == "45/2019/QH14"
    assert "as_of" not in dumped and "validity" not in dumped
