"""Tool check_source: chỉ tra nguồn khi chưa có trong kho và không tải văn bản."""

from __future__ import annotations

from tests.tools.fakes import make_context
from tests.vbpl.fakes import FakeClient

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
