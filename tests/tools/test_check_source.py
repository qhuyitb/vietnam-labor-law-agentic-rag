"""Tool check_source: chỉ tra nguồn khi chưa có trong kho và không tải văn bản."""

from __future__ import annotations

from sqlalchemy.orm import Session
from tests.tools.fakes import make_context
from tests.vbpl.fakes import FakeClient

from lawrag.storage.models import Document
from lawrag.tools.base import ToolContext, ToolUnavailableError
from lawrag.tools.check_source import CheckSourceInput, check_source


def source_item(doc_id: str, doc_num: str, title: str) -> dict:
    return {"id": doc_id, "docNum": doc_num, "title": title}


def test_document_already_in_corpus_does_not_call_vbpl():
    ctx = make_context()
    ctx.gateway = FakeClient({})

    result = check_source(ctx, CheckSourceInput(ref="45/2019/QH14"))

    assert result.status == "in_corpus"
    assert result.document is not None and result.document.doc_id == "139264"
    assert ctx.gateway.calls == []


def test_document_on_vbpl_but_not_in_corpus_returns_link_without_importing():
    ctx = make_context()
    gateway = FakeClient({})
    gateway.catalog = [source_item("99123", "999/2020/NĐ-CP", "Nghị định 999/2020/NĐ-CP")]
    ctx.gateway = gateway

    result = check_source(ctx, CheckSourceInput(ref="Nghị định 999/2020/NĐ-CP"))

    assert result.status == "exists_not_loaded"
    assert len(result.matches) == 1
    assert result.matches[0].doc_id == "99123"
    assert result.matches[0].url.endswith("x--99123")
    assert "không tải" in result.message


def test_number_not_found_on_vbpl_is_reported():
    ctx = make_context()
    ctx.gateway = FakeClient({})

    result = check_source(ctx, CheckSourceInput(ref="99/2031/TT-BNV"))

    assert result.status == "not_found"


def test_title_found_on_vbpl_returns_source_link():
    ctx = make_context()
    gateway = FakeClient({})
    gateway.catalog = [source_item("77", "1/2020/L-CTN", "Luật Sở hữu trí tuệ")]
    ctx.gateway = gateway

    result = check_source(ctx, CheckSourceInput(ref="luat so huu tri tue"))

    assert result.status == "exists_not_loaded"
    assert len(result.matches) == 1 and result.matches[0].doc_id == "77"


def test_gateway_error_is_reported_without_retrying_in_the_tool():
    class BrokenGateway:
        def list_documents(self, **kwargs):
            from lawrag.vbpl.client import GatewayError

            raise GatewayError("HTTP 503")

    ctx = make_context()
    ctx.gateway = BrokenGateway()

    result = check_source(ctx, CheckSourceInput(ref="99/2031/TT-BNV"))

    assert result.status == "unavailable"
    assert "HTTP 503" in result.message


def test_full_number_does_not_fall_back_to_a_different_number_with_same_prefix():
    ctx = make_context()
    gateway = FakeClient({})
    ctx.gateway = gateway

    result = check_source(ctx, CheckSourceInput(ref="45/2019/QĐ-TTg"))

    assert result.status == "not_found"
    assert gateway.calls == [("list", "1")]


def test_partial_number_returns_local_candidates_instead_of_not_found():
    ctx = make_context()
    ctx.gateway = FakeClient({})

    result = check_source(ctx, CheckSourceInput(ref="145/2020"))

    assert result.status == "in_corpus"
    assert {candidate.doc_num for candidate in result.candidates} == {
        "145/2020/NĐ-CP",
        "145/2020/QĐ-TTg",
    }
    assert ctx.gateway.calls == []


def test_partial_number_looks_up_gateway_by_prefix_when_not_in_corpus():
    ctx = make_context()
    gateway = FakeClient({})
    gateway.catalog = [
        source_item("1", "145/2020/NĐ-CP", "Nghị định 145"),
        source_item("2", "145/2020/QĐ-TTg", "Quyết định 145"),
        source_item("3", "145/2021/NĐ-CP", "Nghị định khác năm"),
    ]
    ctx.gateway = gateway

    result = check_source(ctx, CheckSourceInput(ref="145/2021"))

    assert result.status == "exists_not_loaded"
    assert [match.doc_num for match in result.matches] == ["145/2021/NĐ-CP"]


def test_missing_gateway_returns_unavailable_without_creating_a_client():
    ctx = make_context()
    ctx.gateway = None

    result = check_source(ctx, CheckSourceInput(ref="99/2031/TT-BNV"))

    assert result.status == "unavailable"
    assert "chưa cấu hình gateway" in result.message


def test_missing_engine_is_reported_instead_of_skipping_corpus_check():
    ctx = ToolContext()

    try:
        check_source(ctx, CheckSourceInput(ref="99/2031/TT-BNV"))
    except ToolUnavailableError as exc:
        assert "POSTGRES_DSN" in str(exc)
    else:
        raise AssertionError(
            "check_source phải yêu cầu kho trước khi kết luận văn bản chưa được nạp"
        )


def test_substring_only_title_match_goes_to_gateway_instead_of_in_corpus():
    ctx = make_context()
    gateway = FakeClient({})
    gateway.catalog = [source_item("55", "10/2012/QH13", "Luật Việc làm")]
    ctx.gateway = gateway

    # "lao động là người giúp việc" chỉ nằm giữa tên Nghị định 27/2014, không phải tên bắt đầu
    result = check_source(ctx, CheckSourceInput(ref="lao động là người giúp việc"))

    assert result.status == "not_found"
    assert result.candidates == [] and result.document is None
    assert gateway.calls != []


def test_ambiguous_prefix_title_returns_local_candidates():
    ctx = make_context()
    ctx.gateway = FakeClient({})
    # Thêm một văn bản cùng tiền tố tên, cùng còn hiệu lực, để không chọn được bản duy nhất
    with Session(ctx.engine) as session, session.begin():
        session.add(
            Document(
                doc_id="9002",
                doc_num="146/2020/QĐ-TTg",
                title="Quyết định 146/2020",
                eff_effect="in_force",
            )
        )
        session.get(Document, "9001").eff_effect = "in_force"

    result = check_source(ctx, CheckSourceInput(ref="Quyết định"))

    assert result.status == "in_corpus"
    assert {c.doc_num for c in result.candidates} == {"145/2020/QĐ-TTg", "146/2020/QĐ-TTg"}
    assert ctx.gateway.calls == []


def test_exact_title_is_in_corpus():
    ctx = make_context()
    ctx.gateway = FakeClient({})

    result = check_source(ctx, CheckSourceInput(ref="Bộ luật Lao động"))

    assert result.status == "in_corpus"
    assert result.document is not None and result.document.doc_id == "139264"
    assert ctx.gateway.calls == []


def test_each_full_number_resolves_only_to_its_own_document():
    ctx = make_context()
    ctx.gateway = FakeClient({})

    nd = check_source(ctx, CheckSourceInput(ref="145/2020/NĐ-CP"))
    qd = check_source(ctx, CheckSourceInput(ref="145/2020/QĐ-TTg"))

    assert nd.status == qd.status == "in_corpus"
    assert nd.document is not None and nd.document.doc_id == "152668"
    assert qd.document is not None and qd.document.doc_id == "9001"
    assert nd.candidates == [] and qd.candidates == []
    assert ctx.gateway.calls == []
