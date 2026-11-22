"""Bộ 8 tool mà node `agent_retrieve` cho LLM gọi, và cách biến kết quả tool thành Observation.

Tool vẫn là hàm thuần trong `tools/` (`tool(ctx, input) -> output`); module này chỉ:

- khai báo tên, mô tả, schema đầu vào cho tool calling (`tool_specs`, dạng OpenAI mà vLLM parser
  hermes đọc được);
- chạy một lượt gọi theo tên với tham số mô hình đưa (`run_tool`), lỗi tham số hay lỗi tool thành
  chữ trả lại cho mô hình chứ không làm hỏng graph; chỗ đặt sai hay gặp mà sửa không đổi nghĩa
  (`filters.top_k`) thì sửa luôn, `filters.doc_types` đã gỡ khỏi schema thì bỏ (`repair_args`);
- rút gọn kết quả thành Observation đủ ngắn để vòng ReAct không tràn context 16k, và tách các
  `Passage` để cộng vào `retrieved`.

Danh sách tool cố định theo đề cương 3.3, không thêm tool mới nếu chưa hỏi.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from lawrag.config import Settings
from lawrag.tools.base import Passage, ToolContext, ToolUnavailableError
from lawrag.tools.calculate import CalculateInput, calculate
from lawrag.tools.check_source import CheckSourceInput, check_source
from lawrag.tools.get_document import GetDocumentInput, get_document
from lawrag.tools.get_document_status import GetDocumentStatusInput, get_document_status
from lawrag.tools.get_related_documents import GetRelatedDocumentsInput, get_related_documents
from lawrag.tools.keyword_search import KeywordSearchInput, keyword_search
from lawrag.tools.lookup_definition import LookupDefinitionInput, lookup_definition
from lawrag.tools.search_legal import SearchLegalInput, search_legal

log = logging.getLogger(__name__)

# Observation: tối đa bao nhiêu đoạn, mỗi đoạn bao nhiêu ký tự, phần JSON còn lại bao nhiêu ký tự.
# Bốn lượt tool cỡ này cộng system prompt và schema 8 tool (~4k token) vẫn dưới context 16k.
OBS_MAX_PASSAGES = 6
OBS_PASSAGE_CHARS = 400
OBS_JSON_CHARS = 2500
SEARCH_TOOLS = frozenset({"search_legal", "keyword_search"})
NO_VALIDITY_ARG_TOOLS = frozenset({"get_document", "get_document_status", "get_related_documents"})


@dataclass(frozen=True)
class AgentTool:
    name: str
    description: str
    input_model: type[BaseModel]
    run: Callable[[ToolContext, Any], BaseModel]


TOOLS: tuple[AgentTool, ...] = (
    AgentTool(
        "search_legal",
        "Tìm đoạn điều luật theo tình huống, quyền, nghĩa vụ, điều kiện (hybrid dense + sparse). "
        "Mặc định khi chưa biết văn bản hay số Điều.",
        SearchLegalInput,
        search_legal,
    ),
    AgentTool(
        "keyword_search",
        "Tìm theo từ khóa chính xác, số hiệu văn bản hoặc số Điều (sparse).",
        KeywordSearchInput,
        keyword_search,
    ),
    AgentTool(
        "get_document",
        "Đọc nguyên văn một văn bản, Điều hoặc Khoản đã biết theo số hiệu hoặc tên.",
        GetDocumentInput,
        get_document,
    ),
    AgentTool(
        "get_document_status",
        "Kiểm hiệu lực văn bản hoặc Điều/Khoản: còn hiệu lực không, bị sửa đổi, thay thế, bãi bỏ bởi "
        "văn bản nào.",
        GetDocumentStatusInput,
        get_document_status,
    ),
    AgentTool(
        "get_related_documents",
        "Đi theo quan hệ văn bản (multi-hop): văn bản hướng dẫn, sửa đổi, thay thế, bãi bỏ, dẫn chiếu.",
        GetRelatedDocumentsInput,
        get_related_documents,
    ),
    AgentTool(
        "lookup_definition",
        "Tra định nghĩa thuật ngữ trong Điều giải thích từ ngữ.",
        LookupDefinitionInput,
        lookup_definition,
    ),
    AgentTool(
        "check_source",
        "Chỉ gọi khi get_document vừa báo không thấy văn bản: kiểm văn bản có trên vbpl.vn mà kho "
        "chưa nạp hay không tồn tại.",
        CheckSourceInput,
        check_source,
    ),
    AgentTool(
        "calculate",
        "Tính số theo công thức trích từ điều luật (không tự tính nhẩm). Bắt buộc passage_id của "
        "đoạn chứa công thức.",
        CalculateInput,
        calculate,
    ),
)
TOOLS_BY_NAME = {t.name: t for t in TOOLS}


def disabled_tools(settings: Settings) -> frozenset[str]:
    """Tool bị gỡ theo cờ ablation trong config (deviation #62); cấu hình đầy đủ thì rỗng."""
    off: set[str] = set()
    if not settings.multihop_enabled:
        off.add("get_related_documents")
    if not settings.calculate_enabled:
        off.add("calculate")
    return frozenset(off)


def strip_disabled_tools(prompt: str, disabled: frozenset[str]) -> str:
    """Bỏ khỏi prompt các mục chỉ dạy cách dùng tool đã gỡ, để mô hình không gọi tool không có.

    Một mục là dòng bắt đầu bằng `- ` cùng các dòng thụt lề hai dấu cách ngay sau nó. Bỏ mục mô tả
    tool (`` - `tên`: ``) và mục ví dụ (`- VIỆC CẦN TRA: ...`) có nhắc `` `tên` ``; quy tắc chung
    khác giữ nguyên. Không có tool nào bị gỡ thì trả lại đúng chuỗi cũ.
    """
    if not disabled:
        return prompt
    blocks: list[list[str]] = []
    for line in prompt.split("\n"):
        if line.startswith("  ") and blocks and blocks[-1][0].startswith("- "):
            blocks[-1].append(line)
        else:
            blocks.append([line])

    def dropped(block: list[str]) -> bool:
        head, text = block[0], "\n".join(block)
        return any(
            head.startswith(f"- `{name}`")
            or (head.startswith("- VIỆC CẦN TRA") and f"`{name}`" in text)
            for name in disabled
        )

    return "\n".join(line for block in blocks if not dropped(block) for line in block)


def tool_specs(disabled: frozenset[str] = frozenset()) -> list[dict[str, Any]]:
    """Mô tả 8 tool theo định dạng tool calling của OpenAI (vLLM `--tool-call-parser hermes`),
    trừ tool bị gỡ theo cờ ablation (`disabled`)."""
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description,
                "parameters": t.input_model.model_json_schema(),
            },
        }
        for t in TOOLS
        if t.name not in disabled
    ]


def cache_key(name: str, args: dict[str, Any]) -> str:
    """Khóa phát hiện lượt gọi trùng: cùng tool, cùng tham số (thứ tự khóa không quan trọng)."""
    return f"{name}:{json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)}"


@dataclass
class ToolOutcome:
    """Kết quả một lượt gọi: Observation cho mô hình, đoạn văn mới, và kết quả gốc (nếu chạy được)."""

    observation: str
    passages: list[Passage]
    result: BaseModel | None = None
    error: str | None = None


def repair_args(name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Sửa chỗ đặt tham số sai mà mô hình hay mắc, khi việc sửa không đổi nghĩa lời gọi.

    Qwen3-14B hay đặt `top_k` vào trong `filters` của tool tìm kiếm (36/47 lượt `LỖI:` ở buổi đo
    25/10), dù schema đã ghi "Không chứa top_k". Chuyển nó ra ngoài; `top_k` ngoài đã có thì giữ
    giá trị ngoài.

    `filters.doc_types` đã gỡ khỏi schema (deviation #57) nhưng mô hình có thể vẫn gửi theo thói
    quen; bỏ đi để tìm trên mọi loại văn bản, thay vì báo lỗi và tốn một lượt tool. Các tham số thừa
    khác vẫn báo lỗi để mô hình tự sửa.
    """
    if name in NO_VALIDITY_ARG_TOOLS and ("validity" in args or "as_of" in args):
        # Tool tra cứu luôn trả đủ thông tin hiệu lực (kể cả ngày bắt đầu, hết hiệu lực); mô hình chép
        # `validity` / `as_of` từ bộ lọc của tool tìm kiếm (3 lượt `LỖI:` ở buổi đo 26/10 tối; buổi đo
        # 01/11, q3-22 mất 4/12 lượt vì `as_of`), bỏ đi không đổi nghĩa lời gọi
        args = {k: v for k, v in args.items() if k not in ("validity", "as_of")}
    filters = args.get("filters")
    if name not in SEARCH_TOOLS or not isinstance(filters, dict):
        return args
    if "top_k" not in filters and "doc_types" not in filters:
        return args
    inner = dict(filters)
    inner.pop("doc_types", None)
    if "top_k" not in inner:
        return {**args, "filters": inner}
    top_k = inner.pop("top_k")
    return {"top_k": top_k, **args, "filters": inner}


def parse_args(name: str, args: dict[str, Any]) -> BaseModel:
    """Kiểm tham số theo schema của tool; tên lạ hay tham số sai thì ném `ValueError`."""
    tool = TOOLS_BY_NAME.get(name)
    if tool is None:
        raise ValueError(f"không có tool tên {name!r}; chỉ dùng: {', '.join(TOOLS_BY_NAME)}")
    try:
        return tool.input_model.model_validate(repair_args(name, args))
    except ValidationError as exc:
        raise ValueError(
            f"tham số của {name} không hợp lệ: {exc.errors(include_url=False)}"
        ) from exc


def run_tool(ctx: ToolContext, name: str, params: BaseModel) -> ToolOutcome:
    """Chạy tool đã kiểm tham số; lỗi của tool thành Observation báo lỗi, không ném ra ngoài."""
    tool = TOOLS_BY_NAME[name]
    try:
        result = tool.run(ctx, params)
    except ToolUnavailableError as exc:
        return ToolOutcome(f"LỖI: tool {name} chưa dùng được: {exc}", [], error=str(exc))
    except Exception as exc:  # lỗi một tool không được làm hỏng cả vòng ReAct
        log.warning("tool %s lỗi", name, exc_info=True)
        return ToolOutcome(f"LỖI: {name} gặp lỗi {type(exc).__name__}", [], error=str(exc))
    passages = result_passages(result)
    return ToolOutcome(observation(result), passages, result=result)


def result_passages(result: BaseModel) -> list[Passage]:
    """Các đoạn điều luật trong kết quả tool (kể cả đoạn nguồn của định nghĩa)."""
    passages = list(getattr(result, "passages", None) or [])
    for item in getattr(result, "definitions", None) or []:
        passages.append(item.passage)
    return passages


def _passage_line(p: Passage) -> str:
    text = " ".join(p.text.split())
    if len(text) > OBS_PASSAGE_CHARS:
        text = text[:OBS_PASSAGE_CHARS] + "…"
    status = p.effective_status or "chưa rõ"
    if p.superseded_by_doc_id:
        status = "đã bị thay thế"
    return f"[passage_id={p.passage_id}] {p.citation} (hiệu lực: {status})\n{text}"


def observation(result: BaseModel) -> str:
    """Observation rút gọn: phần thông tin dạng JSON (bỏ trường rỗng) và danh sách đoạn văn."""
    data = result.model_dump(mode="json", exclude_none=True, exclude_defaults=True)
    data.pop("passages", None)
    for item in data.get("definitions", []):
        passage = item.pop("passage", {}) or {}
        item["passage_id"] = passage.get("passage_id")
    if "outline" in data:
        data["outline"] = data["outline"][:30]
    head = json.dumps(data, ensure_ascii=False)
    if len(head) > OBS_JSON_CHARS:
        head = head[:OBS_JSON_CHARS] + "…"
    passages = list(getattr(result, "passages", None) or [])
    if not passages:
        return head
    lines = [_passage_line(p) for p in passages[:OBS_MAX_PASSAGES]]
    more = len(passages) - OBS_MAX_PASSAGES
    if more > 0:
        lines.append(f"(còn {more} đoạn nữa không hiện)")
    return head + "\nĐOẠN VĂN:\n" + "\n\n".join(lines)
