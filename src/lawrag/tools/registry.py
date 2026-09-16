"""Bảng 8 tool: tên, mô tả cho LLM, schema đầu vào, hàm chạy. Bọc thành `StructuredTool` cho ReAct.

Mô tả tool là phần prompt duy nhất nằm ngoài `agent/prompts/`, vì nó gắn với schema của tool
(LLM đọc mô tả cùng schema JSON). Viết ngắn, nói rõ **khi nào dùng** và **khi nào không**, vì với
mô hình 14B thì chọn nhầm tool là lỗi thường gặp nhất. Ví dụ few-shot về cách gọi tool nằm trong
prompt của node `agent_retrieve`, không nằm ở đây.

`run_tool(ctx, name, args)` là đường gọi chung: node ReAct, cache tool call và test đều đi qua nó,
nên ngân sách và cache đếm được ở một chỗ.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel

from lawrag.tools.base import ToolContext
from lawrag.tools.calculate import CalculateInput, calculate
from lawrag.tools.check_source import CheckSourceInput, check_source
from lawrag.tools.get_document import GetDocumentInput, get_document
from lawrag.tools.get_document_status import GetDocumentStatusInput, get_document_status
from lawrag.tools.get_related_documents import GetRelatedDocumentsInput, get_related_documents
from lawrag.tools.keyword_search import KeywordSearchInput, keyword_search
from lawrag.tools.lookup_definition import LookupDefinitionInput, lookup_definition
from lawrag.tools.search_legal import SearchLegalInput, search_legal


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_model: type[BaseModel]
    run: Callable[[ToolContext, Any], BaseModel]


SPECS: tuple[ToolSpec, ...] = (
    ToolSpec(
        "search_legal",
        "Tìm điều khoản pháp luật lao động theo nghĩa của câu hỏi (hybrid + rerank). Dùng đầu "
        "tiên cho hầu hết câu hỏi. Mặc định chỉ trả điều khoản còn hiệu lực; hỏi về thời điểm "
        "trong quá khứ thì đặt validity='all'. Không dùng khi đã biết đúng số hiệu và số Điều "
        "(dùng get_document).",
        SearchLegalInput,
        search_legal,
    ),
    ToolSpec(
        "keyword_search",
        "Tìm theo từ khóa chính xác: số hiệu văn bản, số Điều, thuật ngữ đặc thù. Dùng khi "
        "search_legal trả về không đúng văn bản người dùng nhắc, hoặc câu hỏi có số hiệu / mã "
        "cụ thể. Không rerank, kết quả thô hơn search_legal.",
        KeywordSearchInput,
        keyword_search,
    ),
    ToolSpec(
        "get_document",
        "Lấy nguyên văn một Điều hoặc Khoản của một văn bản đã biết (id, số hiệu hoặc tên). "
        "Dùng khi cần đọc đúng điều luật để trích dẫn, lấy Điều cha của một Khoản, hoặc Điều "
        "liền kề. Không nêu article_number thì chỉ trả mục lục. Không thấy văn bản thì mới gọi "
        "check_source.",
        GetDocumentInput,
        get_document,
    ),
    ToolSpec(
        "get_document_status",
        "Hiệu lực của văn bản và của từng Điều: còn / hết một phần / hết toàn bộ, từ ngày nào, "
        "bị văn bản nào sửa đổi, thay thế, bãi bỏ. Dùng cho câu hỏi 'còn áp dụng không', 'có "
        "hiệu lực từ khi nào', và trước khi trích dẫn một Điều của văn bản hết hiệu lực một phần.",
        GetDocumentStatusInput,
        get_document_status,
    ),
    ToolSpec(
        "get_related_documents",
        "Văn bản liên quan theo quan hệ: nghị định / thông tư hướng dẫn (guidance, direction='in' "
        "với luật), văn bản sửa đổi (amendment), thay thế (replacement), bãi bỏ (repeal). Dùng "
        "cho câu hỏi nhiều bước: luật quy định nguyên tắc, chi tiết nằm ở nghị định hướng dẫn.",
        GetRelatedDocumentsInput,
        get_related_documents,
    ),
    ToolSpec(
        "lookup_definition",
        "Tra định nghĩa thuật ngữ trong điều 'Giải thích từ ngữ' của các văn bản trong kho. Dùng "
        "khi câu hỏi xoay quanh nghĩa của một khái niệm (người lao động, hợp đồng lao động, tiền "
        "lương...). Không dùng để tìm quy định.",
        LookupDefinitionInput,
        lookup_definition,
    ),
    ToolSpec(
        "check_source",
        "CHỈ gọi khi get_document không thấy văn bản người dùng nhắc. Kiểm tra trên vbpl.vn xem "
        "văn bản có tồn tại không và trả về link; không tải, không nạp. Kết quả "
        "exists_not_loaded nghĩa là kho còn thiếu, phải nói rõ với người dùng.",
        CheckSourceInput,
        check_source,
    ),
    ToolSpec(
        "calculate",
        "Tính toán số học theo công thức trích từ điều luật (lương làm thêm, trợ cấp, số ngày "
        "phép...). Truyền biểu thức với tên biến và giá trị từng biến, kèm doc_id và citation của "
        "điều luật chứa công thức. Không tự nhẩm số; mọi phép tính phải qua tool này.",
        CalculateInput,
        lambda _ctx, inp: calculate(inp),
    ),
)

TOOL_NAMES: tuple[str, ...] = tuple(s.name for s in SPECS)
_BY_NAME: dict[str, ToolSpec] = {s.name: s for s in SPECS}


def spec(name: str) -> ToolSpec:
    if name not in _BY_NAME:
        raise KeyError(f"không có tool {name!r}; 8 tool là {', '.join(TOOL_NAMES)}")
    return _BY_NAME[name]


def run_tool(ctx: ToolContext, name: str, args: dict[str, Any]) -> BaseModel:
    """Chạy một tool theo tên với tham số thô (dict từ tool call của LLM)."""
    s = spec(name)
    return s.run(ctx, s.input_model.model_validate(args))


def build_tools(ctx: ToolContext, *, exclude: frozenset[str] = frozenset()) -> list[StructuredTool]:
    """8 `StructuredTool` gắn với `ctx`, để `llm.bind_tools(...)` trong vòng ReAct.

    `exclude` bỏ tool khỏi danh sách cho cấu hình ablation (ví dụ bỏ `calculate`)."""
    tools: list[StructuredTool] = []
    for s in SPECS:
        if s.name in exclude:
            continue

        def _make(spec_: ToolSpec) -> Callable[..., dict[str, Any]]:
            def _run(**kwargs: Any) -> dict[str, Any]:
                return run_tool(ctx, spec_.name, kwargs).model_dump(mode="json")

            return _run

        tools.append(
            StructuredTool.from_function(
                func=_make(s), name=s.name, description=s.description, args_schema=s.input_model
            )
        )
    return tools
