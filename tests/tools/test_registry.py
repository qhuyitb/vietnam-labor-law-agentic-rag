"""Bảng 8 tool: đủ tên, chạy qua run_tool, và bọc thành StructuredTool cho LLM."""

from __future__ import annotations

import pytest

from lawrag.tools.registry import TOOL_NAMES, build_tools, run_tool, spec


def test_dung_tam_tool_theo_claude_md() -> None:
    assert TOOL_NAMES == (
        "search_legal",
        "keyword_search",
        "get_document",
        "get_document_status",
        "get_related_documents",
        "lookup_definition",
        "check_source",
        "calculate",
    )
    with pytest.raises(KeyError, match="8 tool"):
        spec("web_search")


def test_run_tool_kiem_tham_so_theo_schema(ctx) -> None:
    out = run_tool(ctx, "calculate", {"expression": "a * 2", "variables": {"a": 3}})
    assert out.result == 6.0
    with pytest.raises(ValueError):
        run_tool(ctx, "calculate", {"expression": "1", "unknown": 1})


def test_structured_tool_tra_dict_json(ctx) -> None:
    tools = {t.name: t for t in build_tools(ctx)}
    assert set(tools) == set(TOOL_NAMES)
    result = tools["get_document"].invoke({"ref": "45/2019/QH14", "article_number": "3"})
    assert result["found"] is True and result["passages"][0]["chunk_id"] == "139264:3"
    # Mô tả phải nói khi nào dùng, và schema đầu vào đi kèm để LLM đọc
    assert "Dùng" in tools["search_legal"].description
    assert "query" in tools["search_legal"].args
