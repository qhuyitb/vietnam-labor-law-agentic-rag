"""Node `agent_retrieve`: vòng ReAct Thought – Action – Observation, tối đa 4 lượt tool mỗi lần chạy.

Ngân sách ba mức (đề cương mục 3.3) được thi hành ở đây và ở graph:
- mỗi lần chạy node: `max_tool_calls_per_run` (4);
- cả câu hỏi: `max_tool_calls_total` (12), trừ dần qua `tool_call_count` trong state;
- số vòng ngoài: `max_iterations` (3), graph đếm bằng `iteration`.

Tool call trùng (cùng tool, cùng tham số) trả từ cache và **kết thúc vòng trong ngay**: đó là
dấu hiệu Agent đang lặp, gọi tiếp chỉ tốn lượt. Mỗi lượt chỉ thi hành một tool; nếu LLM gọi
nhiều tool trong một lượt thì các lời gọi sau được trả lời "bỏ qua" để nó gọi lại lượt sau (API
OpenAI bắt buộc mỗi tool_call phải có ToolMessage).

Kết quả tool đưa lại cho LLM ở dạng JSON đã cắt ngắn nguyên văn (giữ ngữ cảnh 16k), còn
`Passage` đầy đủ được gom vào `retrieved` cho các node sau.
"""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import AIMessage, ToolMessage
from pydantic import BaseModel, ValidationError

from lawrag.agent.deps import AgentDeps
from lawrag.agent.prompts import react as prompt
from lawrag.agent.state import State, ToolCallRecord
from lawrag.tools.base import Passage, ToolUnavailableError
from lawrag.tools.get_document import GetDocumentResult
from lawrag.tools.lookup_definition import LookupDefinitionResult
from lawrag.tools.registry import build_tools, run_tool
from lawrag.tools.search_legal import SearchResult

MAX_TEXT_IN_OBSERVATION = 800
# Tool tìm kiếm nhận as_of; câu hỏi có thời điểm thì node tự điền nếu LLM quên
AS_OF_TOOLS = frozenset({"search_legal", "keyword_search"})


def cache_key(name: str, args: dict[str, Any]) -> str:
    return json.dumps({"name": name, "args": args}, sort_keys=True, ensure_ascii=False)


def passages_from(result: BaseModel | None) -> list[Passage]:
    """Đoạn điều luật mà một kết quả tool mang theo; tool trạng thái / quan hệ / tính toán không có."""
    if isinstance(result, SearchResult | GetDocumentResult):
        return list(result.passages)
    if isinstance(result, LookupDefinitionResult):
        out = []
        for d in result.definitions:
            if not d.doc_title:
                continue
            chunk_id = f"{d.doc_id}:{d.article_number}" if d.article_number else d.doc_id
            if d.clause_number:
                chunk_id += f":{d.clause_number}"
            out.append(
                Passage(
                    chunk_id=chunk_id,
                    doc_id=d.doc_id,
                    doc_num=d.doc_num,
                    doc_title=d.doc_title,
                    article_number=d.article_number,
                    clause_number=d.clause_number,
                    level="clause" if d.clause_number else "article",
                    citation=d.citation or d.doc_title,
                    text=f"{d.term} là {d.definition}",
                    eff_effect=d.eff_effect,
                )
            )
        return out
    return []


def observation(result: BaseModel | None, error: str | None = None) -> str:
    """JSON đưa lại cho LLM: cắt ngắn `text` của từng passage, bỏ trường rỗng."""
    if error:
        return json.dumps({"error": error}, ensure_ascii=False)
    assert result is not None
    data = result.model_dump(mode="json", exclude_none=True)
    for p in data.get("passages", []) or []:
        text = p.get("text") or ""
        if len(text) > MAX_TEXT_IN_OBSERVATION:
            p["text"] = text[:MAX_TEXT_IN_OBSERVATION] + " […]"
    return json.dumps(data, ensure_ascii=False)


def summarize(name: str, result: BaseModel | None, error: str | None) -> str:
    if error:
        return f"{name}: lỗi {error}"
    passages = passages_from(result)
    if passages:
        return f"{name}: {len(passages)} đoạn, đầu tiên {passages[0].citation}"
    message = getattr(result, "message", None) or getattr(result, "status", None) or "ok"
    return f"{name}: {message}"


def agent_retrieve(state: State, deps: AgentDeps) -> State:
    settings = deps.settings
    remaining = settings.max_tool_calls_total - state.get("tool_call_count", 0)
    budget = min(settings.max_tool_calls_per_run, remaining)
    if budget <= 0:
        return State(truncated=True, warnings=["hết ngân sách gọi tool cho câu hỏi này"])

    known = [p.citation for p in state.get("retrieved", [])]
    as_of = state.get("as_of")
    hint = state.get("retrieval_hint")
    if as_of is not None:
        note = f"Câu hỏi hỏi quy định tại ngày {as_of.isoformat()}; tool tìm kiếm tự lọc theo ngày này."
        hint = f"{hint} {note}" if hint else note
    messages: list = prompt.build_messages(
        state["standalone_question"],
        state.get("sub_questions", []),
        hint=hint,
        known_context=known,
    )
    llm = deps.llm.bind_tools(build_tools(deps.tools, exclude=deps.disabled_tools))
    cache = dict(state.get("tool_cache", {}))
    iteration = state.get("iteration", 0)
    seen = {p.chunk_id for p in state.get("retrieved", [])}

    new_passages: list[Passage] = []
    trace: list[ToolCallRecord] = []
    calls = 0
    truncated = False

    for _ in range(budget):
        ai: AIMessage = llm.invoke(messages)
        messages.append(ai)
        tool_calls = list(getattr(ai, "tool_calls", None) or [])
        if not tool_calls:
            break  # LLM nói ĐỦ / DỪNG

        first, *extra = tool_calls
        name, args = first["name"], dict(first.get("args") or {})
        if as_of is not None and name in AS_OF_TOOLS and not args.get("as_of"):
            args["as_of"] = as_of.isoformat()
        key = cache_key(name, args)
        if key in cache:
            messages.append(ToolMessage(content=cache[key], tool_call_id=first["id"]))
            trace.append(
                ToolCallRecord(
                    name=name,
                    args=args,
                    cached=True,
                    iteration=iteration,
                    summary="trùng, trả từ cache",
                )
            )
            break  # Agent đang lặp

        result: BaseModel | None = None
        error: str | None = None
        try:
            if name in deps.disabled_tools:
                raise KeyError(f"tool {name!r} đã bị tắt trong cấu hình này")
            result = run_tool(deps.tools, name, args)
        except (ValidationError, KeyError, ToolUnavailableError) as exc:
            error = str(exc)
        calls += 1
        content = observation(result, error)
        cache[key] = content
        messages.append(ToolMessage(content=content, tool_call_id=first["id"]))

        passages = [p for p in passages_from(result) if p.chunk_id not in seen]
        seen.update(p.chunk_id for p in passages)
        new_passages.extend(passages)
        trace.append(
            ToolCallRecord(
                name=name,
                args=args,
                iteration=iteration,
                summary=summarize(name, result, error),
                passages=len(passages),
            )
        )
        for skipped in extra:
            messages.append(
                ToolMessage(
                    content=json.dumps({"skipped": "mỗi lượt một tool; gọi lại ở lượt sau"}),
                    tool_call_id=skipped["id"],
                )
            )
    else:
        truncated = True

    return State(
        retrieved=new_passages,
        tool_trace=trace,
        tool_call_count=calls,
        tool_cache=cache,
        truncated=truncated,
    )
