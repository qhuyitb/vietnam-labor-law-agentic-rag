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

Dừng sớm (deviation #55): `max_unproductive_calls` lượt tool liền nhau không đem về đoạn mới thì kết
thúc lần chạy, vì đó là dấu hiệu Agent đang dò quanh (buổi đo 25/10: q3-22 gọi `get_document_status`
9 lần, đổi dần `clause_number`). `calculate` và `check_source` không tính vào, cũng không xóa bộ
đếm: chúng không có nhiệm vụ đem đoạn về. Lượt sai tham số cũng không tính.

Tool tra hiệu lực và quan hệ (`get_document_status`, `get_related_documents`) trả thông tin chứ không
trả đoạn, nên cũng không tính vào luật dừng sớm: buổi đo 26/10, q3-18 và q3-22 bị dừng sau hai lượt
`get_document_status` trước khi kịp gọi `get_document`. Thay vào đó mỗi tool này chạy tối đa
`max_metadata_calls_per_run` lượt một lần chạy; lượt vượt không chạy, Observation nhắc chuyển sang
lấy nguyên văn, và lượt đó tính là không có đoạn mới (deviation #58).

Có câu hỏi con thì trước các lần chạy, node tự tìm một lần (`search_legal`) bằng câu độc lập đầy đủ,
như bản cơ sở. Buổi đo 01/11: câu con thay hẳn câu gốc nên truy vấn hẹp hơn bản cơ sở (nhóm 2 test lấy
thiếu 13 Điều gold, bản cơ sở 10), và câu con có thể đổi nghĩa hay mất dữ kiện của câu gốc ("tiền làm
thêm tối thiểu" thành "Mức lương tối thiểu…", q5-03, q5-09). Chỉ ở lần vào đầu tiên (chưa có lượt tool
nào), không ở vòng sau.

Prompt mỗi lần chạy liệt kê các lời gọi đã chạy ở lần chạy trước (câu con trước, vòng trước) kèm tóm
tắt kết quả, để mô hình không gọi lại y hệt: buổi đo 26/10, q2-38 gọi
`get_related_documents(45/2019/QH14, guidance, in)` 4 lần qua các lần chạy.

Mô hình không gọi tool nào trong cả lần chạy thì node tự chạy `search_legal` với việc cần tra: câu
hỏi pháp lý bắt buộc truy xuất, không có đường trả lời bằng kiến thức nội tại. Cùng lý do, mô hình có
gọi tool mà cả lượt node không đem về đoạn nào (chỉ tra hiệu lực, quan hệ; buổi đo 26/10 tối: q3-10
cả ba vòng không có ngữ cảnh) thì node cũng tự chạy `search_legal` với việc đầu tiên, trừ khi đã biết
văn bản người dùng hỏi chưa được nạp (`missing_docs`, để nhánh "thiếu văn bản" giữ nguyên). Cảnh báo ghi kèm đầu
câu trả lời của mô hình để soát vì sao không gọi. Lời gọi nằm trong phần chữ dạng
`<tool_call>{...}</tool_call>` (parser hermes của vLLM không nhận) thì đọc ra và chạy như lời gọi
thường, kèm cảnh báo.

Sau mỗi lượt `calculate`, `calc_check` soát biểu thức (bỏ sót số của câu hỏi, tỷ lệ không có trong
mọi đoạn đã truy xuất tới lúc đó, không chỉ đoạn mang `passage_id`) và gắn lời nhắc vào Observation
để mô hình tự gọi lại.
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import date
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from pydantic import ValidationError

from lawrag.agent.calc_check import calculation_notes
from lawrag.agent.deps import AgentDeps
from lawrag.agent.llm import load_prompt, strip_thinking
from lawrag.agent.nodes.retrieve import query_of
from lawrag.agent.state import Calculation, MissingDoc, State, ToolCallRecord, passage_id_prefixes
from lawrag.agent.toolbox import (
    SEARCH_TOOLS,
    ToolOutcome,
    cache_key,
    disabled_tools,
    parse_args,
    run_tool,
    strip_disabled_tools,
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
REPLY_SNIPPET_CHARS = 300  # đầu câu trả lời ghi vào cảnh báo khi mô hình không gọi tool
MAX_CALLED = 10  # số lời gọi đã chạy liệt kê cho mô hình ở lần chạy sau
# Tool không có nhiệm vụ đem đoạn về: không tính vào luật dừng sớm
NO_PASSAGE_TOOLS = frozenset({"calculate", "check_source"})
CALC_PASSAGE_UNKNOWN = (
    "LỖI: passage_id {pid} không có trong các đoạn đã truy xuất ở câu hỏi này; chép passage_id của "
    "đoạn chứa công thức từ kết quả tìm kiếm rồi gọi lại calculate"
)
# Tool trả thông tin hiệu lực, quan hệ: không tính vào luật dừng sớm, nhưng giới hạn số lượt mỗi lần chạy
METADATA_TOOLS = frozenset({"get_document_status", "get_related_documents"})
_TEXT_TOOL_CALL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)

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
        self.disabled = disabled_tools(deps.settings)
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
        self.seeded_from_session = False
        # Số lượt từng tool metadata trong lần chạy hiện tại, đặt lại ở đầu mỗi lần chạy
        self.metadata_calls: dict[str, int] = {}
        self.not_found_refs = {
            _norm_ref(str(r.args.get("ref", "")))
            for r in state.get("tool_trace") or []
            if r.name == "get_document" and r.found is False
        }

    def retrieved_text(self) -> str | None:
        """Nguyên văn mọi đoạn đã truy xuất (vòng trước và lần chạy này) ghép lại; None nếu chưa có."""
        passages = [*(self.state.get("retrieved") or []), *self.passages]
        return "\n".join(p.text for p in passages) if passages else None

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
    if state.get("iteration", 0) > 0:
        passages = state.get("context") or []
        header = "ĐOẠN ĐÃ CÓ (không cần lấy lại):\n"
    elif state.get("is_followup"):
        passages = state.get("session_context") or []
        header = (
            "ĐOẠN ĐÃ CÓ TỪ LƯỢT TRƯỚC (không cần lấy lại; nếu đã đủ để trả lời câu mới thì trả "
            "lời XONG, nếu thiếu quy định bổ sung thì chỉ tìm phần còn thiếu):\n"
        )
    else:
        return ""
    if not passages:
        return ""
    lines = [f"- [passage_id={p.passage_id}] {p.citation}" for p in passages[:MAX_KNOWN]]
    return header + "\n".join(lines) + "\n"


def _format_args(args: dict[str, Any]) -> str:
    parts = []
    for key, value in args.items():
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        parts.append(f"{key}={text}")
    return ", ".join(parts)


def _called_block(records: list[ToolCallRecord]) -> str:
    """Các lời gọi đã chạy được (không tính lượt trùng, lượt lỗi), mới nhất trước, không lặp."""
    lines: list[str] = []
    seen: set[str] = set()
    for record in reversed(records):
        if record.cached or record.summary.startswith(("LỖI", "bỏ qua")):
            continue
        line = f"- {record.name}({_format_args(record.args)}): {record.summary}"
        if line in seen:
            continue
        seen.add(line)
        lines.append(line)
        if len(lines) == MAX_CALLED:
            break
    if not lines:
        return ""
    return "LỜI GỌI ĐÃ CHẠY (gọi lại y hệt chỉ nhận lại kết quả cũ):\n" + "\n".join(lines) + "\n"


def build_messages(
    state: State,
    task: str,
    budget: int,
    called: list[ToolCallRecord] | None = None,
    disabled: frozenset[str] = frozenset(),
) -> list[BaseMessage]:
    """Prompt một lần chạy: câu hỏi gốc, việc cần tra, thời điểm, gợi ý chiến lược, đoạn đã có, và
    lời gọi đã chạy ở các lần chạy trước (`called`). Tool bị gỡ theo cờ ablation (`disabled`) không
    còn mục mô tả, ví dụ hay tên trong gợi ý."""
    system, user = load_prompt("agent_retrieve")
    system = strip_disabled_tools(system, disabled)
    as_of: date | None = state.get("as_of")
    as_of_line = (
        f"THỜI ĐIỂM ÁP DỤNG: {as_of:%d/%m/%Y} (tìm cả văn bản nay đã hết hiệu lực)\n"
        if as_of
        else ""
    )
    hint = ""
    if state.get("iteration", 0) > 0:
        hint = _HINTS.get(state.get("missing_kind") or "", "")
        for name in disabled:
            hint = hint.replace(f" ({name})", "")
        hint = f"{hint}\n" if hint else ""
    return [
        SystemMessage(content=system),
        HumanMessage(
            content=user.format(
                question=query_of(state),
                task=task,
                as_of=as_of_line,
                hint=hint,
                known=_known_block(state) + _called_block(called or []),
                budget=budget,
            )
        ),
    ]


def _retrieved(run: _Run, passage_id: str) -> bool:
    """Đoạn đã truy xuất ở câu hỏi này: chính nó, Điều chứa nó (id cấp Khoản của Điều đã có), hoặc
    Điều mà các Khoản con đã được truy xuất (id cấp Điều khi chỉ có đoạn cấp Khoản). Mã văn bản trơn
    không phải một đoạn."""
    if ":" not in passage_id:
        return False
    if any(pid in run.seen for pid in passage_id_prefixes(passage_id)):
        return True
    return any(seen.startswith(passage_id + ":") for seen in run.seen)


def _prepare(run: _Run, name: str, args: dict[str, Any]) -> tuple[Any, str | None]:
    """Kiểm tham số và luật riêng của graph; trả (params, lỗi)."""
    if name in run.disabled:
        # Cấu hình ablation: tool đã gỡ khỏi schema mà mô hình vẫn gọi (ví dụ viết thành chữ)
        return None, f"LỖI: không có tool tên {name!r} trong cấu hình này"
    try:
        params = parse_args(name, args)
    except ValueError as exc:
        return None, f"LỖI: {exc}"
    if name in SEARCH_TOOLS:
        # Thời điểm áp dụng lấy từ câu hỏi, không lấy từ mô hình. Có thì tìm cả văn bản đã hết hiệu
        # lực nhưng chỉ văn bản có hiệu lực vào ngày đó, ngay trong truy vấn (deviation #61);
        # filter_validity vẫn chạy sau làm lớp thứ hai.
        as_of = run.state.get("as_of")
        update: dict[str, Any] = {"as_of": as_of}
        if as_of is not None:
            update["validity"] = "all"
        params = params.model_copy(update={"filters": params.filters.model_copy(update=update)})
    if name == "calculate" and not _retrieved(run, params.passage_id):
        # Buổi đo 07/11: 14B chép mã đoạn của ví dụ trong prompt (q2-22, q5-05, q5-20, q5-23); trước
        # đây chỉ cảnh báo nên phép tính trỏ một đoạn không có trong ngữ cảnh vẫn vào câu trả lời.
        return None, CALC_PASSAGE_UNKNOWN.format(pid=params.passage_id)
    if name == "check_source" and _norm_ref(params.ref) not in run.not_found_refs:
        return None, (
            "LỖI: check_source chỉ được gọi sau khi get_document với cùng ref báo không thấy văn "
            "bản; hãy gọi get_document trước."
        )
    return params, None


def _record_effects(run: _Run, name: str, params: Any, outcome: ToolOutcome) -> bool | None:
    """Ghi phép tính, văn bản thiếu, ref không thấy; trả get_document có thấy **văn bản** không.

    `GetDocumentResult.found` cũng là False khi văn bản có trong kho mà không có Điều/Khoản được hỏi
    (kèm `document`), ví dụ 90/2019/NĐ-CP Điều 3 không có Khoản 3 ở lượt q3-12 ngày 26/10. Khi đó văn bản
    không thiếu, nên không được mở đường cho `check_source` hay ghi nhận là không thấy văn bản.
    """
    result = outcome.result
    if isinstance(result, GetDocumentResult):
        doc_found = result.found or result.document is not None
        if not doc_found and not result.candidates:
            run.not_found_refs.add(_norm_ref(params.ref))
        return doc_found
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
        # `_prepare` đã chặn passage_id chưa truy xuất (id cấp Khoản của Điều đã có vẫn hợp lệ)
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


def _call(run: _Run, call: dict[str, Any], query_index: int | None) -> tuple[str, bool, int | None]:
    """Thực hiện một tool call; trả (Observation, có phải lượt trùng, số đoạn mới).

    Số đoạn mới là None khi lượt này không xét cho luật dừng sớm: sai tham số, lỗi tool, hoặc tool
    không có nhiệm vụ đem đoạn về (`NO_PASSAGE_TOOLS`, `METADATA_TOOLS`). Lượt tool metadata vượt
    `max_metadata_calls_per_run` không chạy và trả 0 đoạn mới.
    """
    name = call.get("name") or ""
    args = call.get("args") or {}
    params, error = _prepare(run, name, args)
    if error is not None:
        run.total += 1
        run.records.append(
            ToolCallRecord(name=name, args=args, iteration=run.iteration, summary=error[:200])
        )
        return error, False, None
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
        return run.cache[key], True, None
    limit = run.settings.max_metadata_calls_per_run
    if name in METADATA_TOOLS and limit and run.metadata_calls.get(name, 0) >= limit:
        run.total += 1
        skipped = (
            f"bỏ qua: {name} đã chạy {limit} lượt ở lần này, thông tin hiệu lực và quan hệ đã đủ; "
            "lấy nguyên văn bằng get_document (đã biết số Điều) hoặc search_legal"
        )
        run.records.append(
            ToolCallRecord(name=name, args=args, iteration=run.iteration, summary=skipped[:200])
        )
        return skipped, False, 0
    if name in METADATA_TOOLS:
        run.metadata_calls[name] = run.metadata_calls.get(name, 0) + 1
    outcome = run_tool(run.ctx, name, params)
    run.total += 1
    new = run.add_passages(outcome.passages, query_index)
    found = _record_effects(run, name, params, outcome)
    observation = outcome.observation
    summary = outcome.error or f"{len(outcome.passages)} đoạn ({new} mới)"
    if isinstance(outcome.result, CalculateResult) and outcome.result.error is None:
        notes = calculation_notes(query_of(run.state), params, run.retrieved_text())
        if notes:
            observation += "\n" + "\n".join(notes)
            summary += f"; {len(notes)} lưu ý phép tính"
            if run.calculations and run.calculations[-1].expression == outcome.result.expression:
                run.calculations[-1] = run.calculations[-1].model_copy(update={"notes": notes})
    run.cache[key] = observation
    run.records.append(
        ToolCallRecord(
            name=name,
            args=params.model_dump(mode="json", exclude_defaults=True),
            iteration=run.iteration,
            passages=len(outcome.passages),
            passage_ids=[p.passage_id for p in outcome.passages],
            summary=summary[:200],
            found=found,
        )
    )
    counted = outcome.error is None and name not in NO_PASSAGE_TOOLS | METADATA_TOOLS
    return observation, False, new if counted else None


def _fallback_search(run: _Run, task: str, query_index: int | None, reply: str) -> None:
    """Mô hình không gọi tool nào: tự chạy search_legal với việc cần tra.

    Cảnh báo ghi kèm đầu câu trả lời của mô hình (`reply`) để soát vì sao không gọi tool mà không
    cần mở trace trên Langfuse.
    """
    params = SearchLegalInput(query=task)
    _call(run, {"name": "search_legal", "args": params.model_dump(mode="json")}, query_index)
    snippet = " ".join(reply.split())[:REPLY_SNIPPET_CHARS]
    problem = text_tool_call_problem(reply)
    run.warnings.append(
        f"agent_retrieve: mô hình không gọi tool, tự chạy search_legal: {task[:80]}"
        f" | mô hình trả lời: {snippet!r}"
        + (f" | lời gọi dạng chữ không đọc được: {problem}" if problem else "")
    )


def text_tool_call_problem(content: str) -> str | None:
    """Vì sao khối `<tool_call>` trong phần chữ không đọc được; None nếu không có khối nào.

    Buổi đo 26/10: 9–10 câu mỗi lượt mô hình viết `<tool_call>{"name": "search_legal", ...` vào phần
    chữ mà cả parser hermes lẫn `text_tool_calls` đều không đọc ra, còn cảnh báo chỉ giữ 300 ký tự đầu
    nên không biết JSON hỏng ở đâu. Ghi lý do và đoạn quanh chỗ hỏng để soát được từ jsonl.
    """
    start = content.find("<tool_call>")
    if start < 0:
        return None
    if "</tool_call>" not in content[start:]:
        return f"thiếu thẻ đóng </tool_call>; đuôi: {content[-120:]!r}"
    for raw in _TEXT_TOOL_CALL_RE.findall(content):
        try:
            json.loads(raw)
        except json.JSONDecodeError as exc:
            around = raw[max(0, exc.pos - 60) : exc.pos + 60]
            return f"JSON hỏng ({exc.msg}, ký tự {exc.pos}/{len(raw)}): {around!r}"
    return "JSON đọc được nhưng thiếu `name` hoặc `arguments` không phải object"


def text_tool_calls(content: str) -> list[dict[str, Any]]:
    """Lời gọi tool mô hình viết thành chữ dạng `<tool_call>{"name", "arguments"}</tool_call>`.

    Đây là định dạng của chat template Qwen3; parser hermes của vLLM bỏ sót khi JSON hỏng nhẹ hay
    khối nằm lẫn trong chữ. Khối nào không đọc được thành JSON có `name` thì bỏ qua.
    """
    calls: list[dict[str, Any]] = []
    for raw in _TEXT_TOOL_CALL_RE.findall(content):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict) or not isinstance(data.get("name"), str):
            continue
        args = data.get("arguments", data.get("args", {}))
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                continue
        if not isinstance(args, dict):
            continue
        calls.append(
            {
                "name": data["name"],
                "args": args,
                "id": f"text-{uuid.uuid4().hex[:8]}",
                "type": "tool_call",
            }
        )
    return calls


def _react(run: _Run, task: str, query_index: int | None) -> None:
    """Một lần chạy ReAct cho một việc cần tra."""
    per_run = run.settings.max_tool_calls_per_run
    idle_limit = run.settings.max_unproductive_calls
    budget = min(per_run, run.total_left)
    llm = run.deps.react_llm.bind_tools(tool_specs(run.disabled))
    run.metadata_calls = {}
    previous = [*(run.state.get("tool_trace") or []), *run.records]
    messages = build_messages(run.state, task, budget, previous, run.disabled)
    used = 0
    idle = 0  # số lượt tool liền nhau không đem về đoạn mới
    called = False
    last_reply = ""
    while used < budget:
        reply = llm.invoke(messages)
        content = strip_thinking(reply.content if isinstance(reply.content, str) else "")
        last_reply = content
        calls = list(getattr(reply, "tool_calls", None) or [])
        if not calls:
            calls = text_tool_calls(content)
            if calls:
                run.warnings.append(
                    f"agent_retrieve: đọc {len(calls)} lời gọi tool từ phần chữ của mô hình"
                )
                # Lời gọi đã nằm trong `tool_calls`, bỏ khỏi phần chữ để mô hình không thấy hai lần
                content = _TEXT_TOOL_CALL_RE.sub("", content).strip()
        if not calls:
            break
        called = True
        messages.append(AIMessage(content=content, tool_calls=calls))
        stop = halted = False
        for call in calls:
            if halted:
                messages.append(ToolMessage(content="bỏ qua: dừng sớm", tool_call_id=call["id"]))
                continue
            if used >= budget:
                messages.append(
                    ToolMessage(content="bỏ qua: hết ngân sách gọi tool", tool_call_id=call["id"])
                )
                run.truncated = stop = True
                continue
            observation, duplicate, new = _call(run, call, query_index)
            used += 1
            stop = stop or duplicate
            if new is not None:
                idle = 0 if new else idle + 1
            if idle_limit and idle >= idle_limit:
                run.warnings.append(
                    f"agent_retrieve: dừng lần chạy sau {idle} lượt tool liền không có đoạn mới"
                )
                halted = True
            messages.append(ToolMessage(content=observation, tool_call_id=call["id"]))
        if stop or halted:
            break
    else:
        # Thoát vì hết ngân sách chứ không phải vì mô hình báo xong
        run.truncated = True
    if not called and not run.seeded_from_session and run.total_left > 0:
        _fallback_search(run, task, query_index, last_reply)


def _ensure_passages(run: _Run, state: State) -> None:
    """Có gọi tool mà không đoạn nào về (kể cả vòng trước): tự chạy search_legal một lần."""
    if run.passages or state.get("retrieved") or run.missing or run.total_left <= 0:
        return
    if not run.records:
        return  # mô hình không gọi tool nào: `_fallback_search` đã lo trong từng lần chạy
    task, query_index = _tasks(state)[0]
    params = SearchLegalInput(query=task)
    if state.get("as_of") is not None:
        params = params.model_copy(
            update={"filters": params.filters.model_copy(update={"validity": "all"})}
        )
    _call(run, {"name": "search_legal", "args": params.model_dump(mode="json")}, query_index)
    run.warnings.append(
        f"agent_retrieve: {len(run.records) - 1} lượt tool không đem về đoạn nào, tự chạy "
        f"search_legal: {task[:80]}"
    )


def _anchor_search(run: _Run, state: State) -> None:
    """Có câu hỏi con, lần vào đầu tiên: tìm một lần bằng câu độc lập đầy đủ trước các câu con."""
    if state.get("retrieval_tasks") or not state.get("sub_questions"):
        return
    if state.get("iteration", 0) > 0 or run.total > 0 or run.total_left <= 1:
        return
    try:
        params = SearchLegalInput(query=query_of(state))
    except ValidationError:
        return  # câu quá ngắn để tìm; các câu con vẫn chạy như thường
    _call(run, {"name": "search_legal", "args": params.model_dump(mode="json")}, 0)


def _seed_session_context(run: _Run, state: State) -> None:
    """Câu nối tiếp cùng chủ đề (vòng đầu): nạp sẵn đoạn luật của lượt trước để không phải tìm lại.

    Các đoạn vẫn đi qua `filter_validity` (với `as_of` mới) và `rerank` (với câu hỏi mới) nên đoạn
    hết hiệu lực hoặc không còn liên quan sẽ tự bị loại."""
    if not state.get("is_followup") or state.get("iteration", 0) > 0 or state.get("retrieved"):
        return
    prior = state.get("session_context") or []
    if prior and run.add_passages(list(prior), 0) > 0:
        run.seeded_from_session = True


def agent_retrieve(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Chạy ReAct cho từng việc cần tra; cộng đoạn mới vào `retrieved`, ghi dấu vết và bộ đếm."""
    run = _Run(state, deps)
    _seed_session_context(run, state)
    _anchor_search(run, state)
    for task, query_index in _tasks(state):
        if run.total_left <= 0:
            run.truncated = True
            run.warnings.append("agent_retrieve: chạm giới hạn tổng số lượt gọi tool")
            break
        _react(run, task, query_index)
    _ensure_passages(run, state)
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
