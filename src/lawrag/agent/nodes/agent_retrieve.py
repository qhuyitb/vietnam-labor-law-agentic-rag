"""Node `agent_retrieve` (lõi ReAct, đề cương 3.3 node 4): LLM tự chọn và gọi tool.

Mỗi việc truy xuất là một lần chạy ReAct riêng (Thought – Action – Observation): vòng đầu mỗi câu hỏi
con một lần (đề cương node 3), không có câu con thì câu độc lập; vòng sau là các việc do
`expand_or_rewrite` giao, hay câu hỏi đã bổ sung chi tiết sau HITL. Lượt LLM không gọi tool là kết
thúc lần chạy.

Ngân sách ba mức (`config.py`, đề cương "Ngân sách gọi tool"):
- tối đa `max_tool_calls_per_run` lượt tool một lần chạy; chạm giới hạn thì dừng, đánh dấu
  `truncated` để `grade_context` biết, đoạn đã lấy vẫn đi tiếp;
- tối đa `max_tool_calls_total` lượt cho cả câu hỏi, gộp mọi câu con và mọi vòng; chạm giới hạn thì
  dừng mọi lần chạy còn lại (graph coi như hết vòng, deviation #44);
- số vòng ngoài do `grade_context` / `expand_or_rewrite` đếm (`iteration`).

Lượt gọi trùng (cùng tool, cùng tham số, kể cả ở vòng trước) trả Observation từ `tool_cache`, không
tốn ngân sách tổng, và là dấu hiệu Agent đang lặp nên kết thúc lần chạy ngay (CLAUDE.md, đề cương
"Ngân sách gọi tool").
`check_source` chỉ chạy khi một lượt `get_document` trước đó với cùng `ref` không thấy văn bản.

Mô hình không gọi tool nào trong cả lần chạy thì node tự chạy `search_legal` với việc cần tra: câu
hỏi pháp lý bắt buộc truy xuất, không có đường trả lời bằng kiến thức nội tại.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage

from lawrag.agent.deps import AgentDeps
from lawrag.agent.llm import load_prompt, strip_thinking
from lawrag.agent.nodes.retrieve import query_of
from lawrag.agent.state import Calculation, MissingDoc, State, ToolCallRecord
from lawrag.agent.toolbox import (
    SEARCH_TOOLS,
    ToolOutcome,
    cache_key,
    parse_args,
    run_tool,
    tool_specs,
)
from lawrag.docnum import normalize_doc_num
from lawrag.tools.base import Passage
from lawrag.tools.calculate import CalculateResult
from lawrag.tools.check_source import CheckSourceResult
from lawrag.tools.get_document import GetDocumentResult
from lawrag.tools.search_legal import SearchLegalInput

log = logging.getLogger(__name__)

MAX_KNOWN = 12  # số đoạn đã có liệt kê cho mô hình ở vòng sau
MAX_MISSING_MATCHES = 3

# Gợi ý chiến lược theo nguyên nhân thiếu ngữ cảnh mà expand_or_rewrite xác định
_HINTS = {
    "cross_reference": (
        "GỢI Ý: ngữ cảnh thiếu do điều luật dẫn chiếu văn bản khác; đi theo quan hệ văn bản "
        "(get_related_documents) rồi đọc văn bản đó, đừng chỉ viết lại truy vấn."
    ),
    "phrasing": "GỢI Ý: ngữ cảnh thiếu do cách diễn đạt; tìm lại bằng cách nói khác hoặc từ khóa.",
    "scope": (
        "GỢI Ý: ngữ cảnh cũ không dùng được; đổi chiến lược: đổi tool (keyword_search, "
        "lookup_definition, get_document), nới bộ lọc hoặc mở rộng sang văn bản khác."
    ),
}


def _norm_ref(ref: str) -> str:
    return normalize_doc_num(ref.strip()) if "/" in ref else " ".join(ref.casefold().split())


class _Run:
    """Trạng thái tích lũy qua các lần chạy ReAct trong một lượt node."""

    def __init__(self, state: State, deps: AgentDeps) -> None:
        self.state = state
        self.deps = deps
        self.settings = deps.settings
        self.ctx = deps.tool_context()
        self.iteration = state.get("iteration", 0)
        self.total = state.get("tool_call_count", 0)
        self.cache = dict(state.get("tool_cache") or {})
        self.records: list[ToolCallRecord] = []
        self.passages: list[Passage] = []
        self.seen = {p.passage_id for p in state.get("retrieved") or []}
        self.first_query: dict[str, int] = {}
        self.calculations = list(state.get("calculations") or [])
        self.missing = list(state.get("missing_docs") or [])
        self.warnings: list[str] = []
        self.truncated = False
        self.not_found_refs = {
            _norm_ref(str(r.args.get("ref", "")))
            for r in state.get("tool_trace") or []
            if r.name == "get_document" and r.found is False
        }

    @property
    def total_left(self) -> int:
        return self.settings.max_tool_calls_total - self.total

    def add_passages(self, passages: list[Passage], query_index: int | None) -> int:
        new = 0
        for p in passages:
            if p.passage_id in self.seen:
                continue
            self.seen.add(p.passage_id)
            self.passages.append(p)
            if query_index is not None:
                self.first_query[p.passage_id] = query_index
            new += 1
        return new


def _tasks(state: State) -> list[tuple[str, int | None]]:
    """Việc cần tra kèm chỉ số truy vấn cho `passage_query` (0 = câu độc lập, ≥ 1 = câu hỏi con)."""
    tasks = [t.strip() for t in state.get("retrieval_tasks") or [] if t.strip()]
    if tasks:
        return [(t, None) for t in tasks]
    subs = [s.strip() for s in state.get("sub_questions") or [] if s.strip()]
    if subs:
        return [(s, i) for i, s in enumerate(subs, start=1)]
    return [(query_of(state), 0)]


def _known_block(state: State) -> str:
    context = state.get("context") or []
    if not context:
        return ""
    lines = [f"- [passage_id={p.passage_id}] {p.citation}" for p in context[:MAX_KNOWN]]
    return "ĐOẠN ĐÃ CÓ (không cần lấy lại):\n" + "\n".join(lines) + "\n"


def build_messages(state: State, task: str, budget: int) -> list[BaseMessage]:
    """Prompt một lần chạy: câu hỏi gốc, việc cần tra, thời điểm, gợi ý chiến lược, đoạn đã có."""
    system, user = load_prompt("agent_retrieve")
    as_of: date | None = state.get("as_of")
    as_of_line = (
        f"THỜI ĐIỂM ÁP DỤNG: {as_of:%d/%m/%Y} (tìm cả văn bản nay đã hết hiệu lực)\n"
        if as_of
        else ""
    )
    hint = ""
    if state.get("iteration", 0) > 0:
        hint = _HINTS.get(state.get("missing_kind") or "", "")
        hint = f"{hint}\n" if hint else ""
    return [
        SystemMessage(content=system),
        HumanMessage(
            content=user.format(
                question=query_of(state),
                task=task,
                as_of=as_of_line,
                hint=hint,
                known=_known_block(state) if state.get("iteration", 0) > 0 else "",
                budget=budget,
            )
        ),
    ]


def _prepare(run: _Run, name: str, args: dict[str, Any]) -> tuple[Any, str | None]:
    """Kiểm tham số và luật riêng của graph; trả (params, lỗi)."""
    try:
        params = parse_args(name, args)
    except ValueError as exc:
        return None, f"LỖI: {exc}"
    if name in SEARCH_TOOLS and run.state.get("as_of") is not None:
        # Có thời điểm áp dụng: filter_validity lọc theo ngày, tool phải trả cả văn bản đã hết hiệu lực
        params = params.model_copy(
            update={"filters": params.filters.model_copy(update={"validity": "all"})}
        )
    if name == "check_source" and _norm_ref(params.ref) not in run.not_found_refs:
        return None, (
            "LỖI: check_source chỉ được gọi sau khi get_document với cùng ref báo không thấy văn "
            "bản; hãy gọi get_document trước."
        )
    return params, None


def _record_effects(run: _Run, name: str, params: Any, outcome: ToolOutcome) -> bool | None:
    """Ghi phép tính, văn bản thiếu, ref không thấy; trả `found` của get_document."""
    result = outcome.result
    if isinstance(result, GetDocumentResult):
        if not result.found and not result.candidates:
            run.not_found_refs.add(_norm_ref(params.ref))
        return result.found
    if isinstance(result, CheckSourceResult) and result.status == "exists_not_loaded":
        known = {m.url for m in run.missing}
        for match in result.matches[:MAX_MISSING_MATCHES]:
            if match.url not in known:
                run.missing.append(
                    MissingDoc(
                        ref=params.ref, doc_num=match.doc_num, title=match.title, url=match.url
                    )
                )
    if isinstance(result, CalculateResult) and result.error is None and result.result_text:
        if result.passage_id not in run.seen:
            run.warnings.append(
                f"calculate dùng passage_id {result.passage_id} không có trong kết quả truy xuất"
            )
        run.calculations.append(
            Calculation(
                expression=result.expression,
                variables=result.variables,
                passage_id=result.passage_id,
                doc_id=result.doc_id,
                result_text=result.result_text,
                steps=result.steps,
            )
        )
    return None


def _call(run: _Run, call: dict[str, Any], query_index: int | None) -> tuple[str, bool]:
    """Thực hiện một tool call; trả (Observation, có phải lượt trùng)."""
    name = call.get("name") or ""
    args = call.get("args") or {}
    params, error = _prepare(run, name, args)
    if error is not None:
        run.total += 1
        run.records.append(
            ToolCallRecord(name=name, args=args, iteration=run.iteration, summary=error[:200])
        )
        return error, False
    key = cache_key(name, params.model_dump(mode="json"))
    if key in run.cache:
        run.records.append(
            ToolCallRecord(
                name=name,
                args=args,
                iteration=run.iteration,
                cached=True,
                summary="trùng, từ cache",
            )
        )
        return run.cache[key], True
    outcome = run_tool(run.ctx, name, params)
    run.total += 1
    new = run.add_passages(outcome.passages, query_index)
    found = _record_effects(run, name, params, outcome)
    run.cache[key] = outcome.observation
    summary = outcome.error or f"{len(outcome.passages)} đoạn ({new} mới)"
    run.records.append(
        ToolCallRecord(
            name=name,
            args=params.model_dump(mode="json", exclude_defaults=True),
            iteration=run.iteration,
            passages=len(outcome.passages),
            summary=summary[:200],
            found=found,
        )
    )
    return outcome.observation, False


def _fallback_search(run: _Run, task: str, query_index: int | None) -> None:
    """Mô hình không gọi tool nào: tự chạy search_legal với việc cần tra."""
    params = SearchLegalInput(query=task)
    _call(run, {"name": "search_legal", "args": params.model_dump(mode="json")}, query_index)
    run.warnings.append(
        f"agent_retrieve: mô hình không gọi tool, tự chạy search_legal: {task[:80]}"
    )


def _react(run: _Run, task: str, query_index: int | None) -> None:
    """Một lần chạy ReAct cho một việc cần tra."""
    per_run = run.settings.max_tool_calls_per_run
    budget = min(per_run, run.total_left)
    llm = run.deps.llm.bind_tools(tool_specs())
    messages = build_messages(run.state, task, budget)
    used = 0
    called = False
    while used < budget:
        reply = llm.invoke(messages)
        calls = list(getattr(reply, "tool_calls", None) or [])
        if not calls:
            break
        called = True
        content = reply.content if isinstance(reply.content, str) else ""
        messages.append(AIMessage(content=strip_thinking(content), tool_calls=calls))
        stop = False
        for call in calls:
            if used >= budget:
                messages.append(
                    ToolMessage(content="bỏ qua: hết ngân sách gọi tool", tool_call_id=call["id"])
                )
                run.truncated = stop = True
                continue
            observation, duplicate = _call(run, call, query_index)
            used += 1
            stop = stop or duplicate
            messages.append(ToolMessage(content=observation, tool_call_id=call["id"]))
        if stop:
            break
    else:
        # Thoát vì hết ngân sách chứ không phải vì mô hình báo xong
        run.truncated = True
    if not called and run.total_left > 0:
        _fallback_search(run, task, query_index)


def agent_retrieve(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Chạy ReAct cho từng việc cần tra; cộng đoạn mới vào `retrieved`, ghi dấu vết và bộ đếm."""
    run = _Run(state, deps)
    for task, query_index in _tasks(state):
        if run.total_left <= 0:
            run.truncated = True
            run.warnings.append("agent_retrieve: chạm giới hạn tổng số lượt gọi tool")
            break
        _react(run, task, query_index)
    if not run.passages and not state.get("retrieved"):
        run.warnings.append("không tìm thấy đoạn nào cho câu hỏi")
    return {
        "retrieved": run.passages,
        "tool_trace": run.records,
        "tool_cache": run.cache,
        "tool_call_count": run.total,
        "truncated": run.truncated,
        "passage_query": {**(state.get("passage_query") or {}), **run.first_query},
        "calculations": run.calculations,
        "missing_docs": run.missing,
        "retrieval_tasks": [],
        "warnings": run.warnings,
    }
