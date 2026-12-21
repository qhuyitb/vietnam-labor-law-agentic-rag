"""Chạy graph bản cơ sở hoặc graph agent trên bộ kiểm thử, in bảng, ghi jsonl (`make baseline-dev`).

Graph agent chạy `--limit` câu truy xuất rồi thêm mọi câu kỳ vọng từ chối của split để đo route;
luôn chạy với HITL tắt (`hitl_enabled=False`, đề cương 3.3), câu mơ hồ sau vòng cuối ra `clarify`.
Không tính độ đo chính thức (việc của `eval/`, GĐ 6); `gold_hit` chỉ để soát nhanh: có trích dẫn
nào trùng số hiệu và số Điều của nhãn không. Cần vLLM đang chạy ở `LLM_BASE_URL` (deviation #38).

Trước khi chạy, kiểm collection Qdrant có payload `eff_to_inferred` (index từ v10): buổi đo 30/10
chạy trên index cũ không có trường này, `filter_validity` không loại được nghị định lương tối thiểu đã
bị thay, nhóm 3 ra `clarify` hàng loạt và số đo không so được với các buổi khác. Số điểm của
collection, số điểm có `eff_to_inferred` và chế độ thinking ghi vào `config` của jsonl.

`--hitl` chạy bộ câu hỏi lại (`questions_hitl.jsonl`) với HITL bật: hệ thống hỏi lại thì tự trả lời
bằng `tra_loi_bo_sung` của câu đó, ở cả hai chỗ hỏi lại của graph: `intake` (outcome `clarify`, câu
trả lời đi vào như lượt mới trên cùng thread) và `ask_user` sau `grade_context` (graph dừng bằng
`interrupt()`, chạy tiếp bằng `resume_question`). Dòng jsonl có thêm `hitl` (có hỏi lại không, ở
bước nào, câu hỏi lại, câu đã trả lời); các trường còn lại là của câu trả lời cuối.

`--graph semantic` (cấu hình 2: chỉ dense, không rerank) và `--graph no-rag` (cấu hình 1: Qwen3-14B
trả lời không ngữ cảnh, tự nêu căn cứ; không kiểm index) chạy như bản cơ sở, file kết quả có tiền tố
`semantic-`, `no-rag-`.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

import psycopg
from openai import APIConnectionError, APITimeoutError

from lawrag.agent.deps import AgentDeps
from lawrag.agent.graph import (
    build_agent_graph,
    build_baseline_graph,
    build_no_rag_graph,
    flush_langfuse,
    langfuse_callbacks,
    postgres_checkpointer,
    resume_question,
    run_question,
)
from lawrag.agent.state import Citation, State
from lawrag.agent.timing import NodeTimer, aggregate
from lawrag.config import Settings, get_settings
from lawrag.eval.testset import Question, norm_doc_num, read_questions
from lawrag.tools.base import Passage

# Số ký tự nguyên văn mỗi đoạn ngữ cảnh được giữ trong jsonl kết quả.
MAX_CONTEXT_CHARS = 1500


def select_questions(
    questions: list[Question],
    *,
    split: str,
    limit: int,
    ids: set[str] | None,
    include_refuse: bool = False,
    hitl: bool = False,
) -> list[Question]:
    """Câu của `split` theo thứ tự file. Mặc định bản cơ sở chỉ lấy câu cần truy xuất (không có
    route); graph agentic, hoặc bản cơ sở với `--include-refuse`, lấy thêm mọi câu kỳ vọng từ chối
    của split (khớp `ids` nếu có) sau các câu truy xuất. `limit` chỉ áp lên câu truy xuất."""
    pool = [
        x
        for x in questions
        if (split == "all" or x.split == split) and (ids is None or x.id in ids)
    ]
    if hitl:
        chosen = [x for x in pool if x.expected_route == "clarify"]
        return chosen[:limit] if limit else chosen
    chosen = [x for x in pool if x.expected_route == "retrieve"]
    chosen = chosen[:limit] if limit else chosen
    if include_refuse:
        chosen += [x for x in pool if x.expected_route == "refuse"]
    return chosen


# Thứ tự nộp câu khi chạy song song: nhóm chạy lâu trước, để cuối lượt không còn vài câu dài chạy lẻ
# khi GPU đã rảnh. Lấy từ lượt test 18/11 (`--workers 4`), giây trung bình mỗi câu: nhóm 5 112,
# nhóm 2 81, nhóm 3 67, nhóm 1 59, nhóm 4 41
_LONG_GROUPS_FIRST = (5, 2, 3, 1, 4)


def submit_order(questions: list[Question]) -> list[Question]:
    """Câu hỏi theo thứ tự nộp vào pool: nhóm lâu trước, trong nhóm giữ thứ tự file. Chỉ đổi thứ tự
    chạy, không đổi câu trả lời; bảng in cuối vẫn sắp theo thứ tự câu hỏi."""
    rank = {group: i for i, group in enumerate(_LONG_GROUPS_FIRST)}
    return sorted(questions, key=lambda q: rank.get(q.group, len(rank)))


def gold_hit(question: Question, citations: list[Citation], context: list[Passage]) -> bool:
    """Có trích dẫn nào trùng số hiệu + số Điều của nhãn. `Citation.doc_num` thường đã được
    `generate` điền; tra theo `passage_id` trong `context` chỉ là đường dự phòng khi còn rỗng."""
    gold = {(norm_doc_num(g.doc_num), g.article) for g in question.gold}
    doc_num_of = {p.passage_id: p.doc_num for p in context}
    return any(
        (norm_doc_num(c.doc_num or doc_num_of.get(c.passage_id)), c.article_number) in gold
        for c in citations
    )


def run_with_reply(
    graph: Any,
    question: Question,
    *,
    thread_id: str,
    callbacks: Any,
    tags: list[str],
    session_id: str,
) -> tuple[State, dict[str, Any]]:
    """Chạy một câu của bộ hỏi lại; hệ thống hỏi lại thì trả lời bằng `clarify_reply` một lần."""
    reply = question.clarify_reply or ""
    state = run_question(
        graph,
        question.question,
        thread_id=thread_id,
        callbacks=callbacks,
        tags=tags,
        session_id=session_id,
    )
    info: dict[str, Any] = {"asked": False, "stage": None, "question": None, "reply": reply}
    interrupts = state.get("__interrupt__") if isinstance(state, dict) else None
    if interrupts:
        payload = interrupts[0].value if hasattr(interrupts[0], "value") else interrupts[0]
        info.update(asked=True, stage="grade", question=(payload or {}).get("question"))
        state = resume_question(graph, reply, thread_id=thread_id, callbacks=callbacks)
    elif state.get("outcome") == "clarify":
        info.update(asked=True, stage="intake", question=state.get("final_answer"))
        state = run_question(
            graph,
            reply,
            thread_id=thread_id,
            callbacks=callbacks,
            tags=tags,
            session_id=session_id,
        )
    return state, info


def record(
    question: Question,
    state: State | None,
    *,
    latency_s: float,
    error: str | None,
    config: dict[str, Any],
    hitl: dict[str, Any] | None = None,
    timing: dict[str, dict[str, float]] | None = None,
) -> dict[str, Any]:
    """Một dòng jsonl kết quả của một câu; `timing` là bảng theo node của `NodeTimer`."""
    state = state or {}
    citations = state.get("citations") or []
    context_ids = {p.passage_id for p in state.get("context") or []}
    row = {
        "id": question.id,
        "group": question.group,
        "question": question.question,
        "outcome": state.get("outcome"),
        "final_answer": state.get("final_answer"),
        "citations": [c.model_dump() for c in citations],
        "rejected_citations": [c.model_dump() for c in state.get("rejected_citations") or []],
        # Giữ nguyên văn (cắt ở MAX_CONTEXT_CHARS) để judge ở GĐ 6 chấm bám ngữ cảnh từ file,
        # không phải chạy lại graph trên GPU.
        "context": [
            {
                "passage_id": p.passage_id,
                "doc_num": p.doc_num,
                "citation": p.citation,
                "score": p.score,
                "text": p.text[:MAX_CONTEXT_CHARS],
            }
            for p in state.get("context") or []
        ],
        "citations_in_context": sum(c.passage_id in context_ids for c in citations),
        "warnings": state.get("warnings") or [],
        "validity_notes": state.get("validity_notes") or {},
        "regenerations": state.get("regenerations", 0),
        "has_basis": state.get("has_basis"),
        "as_of": state["as_of"].isoformat() if state.get("as_of") else None,
        "gold": [g.model_dump() for g in question.gold],
        "numeric_answer": (
            question.numeric_answer.model_dump() if question.numeric_answer else None
        ),
        "gold_hit": gold_hit(question, citations, state.get("context") or []),
        "latency_s": round(latency_s, 2),
        "timing": timing or {},
        "error": error,
        "config": config,
    }
    if config.get("graph") == "agent":
        first_query = state.get("passage_query") or {}
        for item in row["context"]:
            item["query_index"] = first_query.get(item["passage_id"])
        row.update(
            {
                "expected_route": question.expected_route,
                "route_label": state.get("route_label"),
                "refuse_kind": state.get("refuse_kind"),
                "standalone_question": state.get("standalone_question"),
                "sub_questions": state.get("sub_questions") or [],
                "retrieval_eval": state.get("retrieval_eval"),
                "grade_skipped": state.get("grade_skipped"),
                "grade_log": [g.model_dump() for g in state.get("grade_log") or []],
                "missing_kind": state.get("missing_kind"),
                "iteration": state.get("iteration", 0),
                "tool_call_count": state.get("tool_call_count", 0),
                "truncated": state.get("truncated", False),
                "tool_trace": [r.model_dump(mode="json") for r in state.get("tool_trace") or []],
                "critique": c.model_dump() if (c := state.get("critique")) else None,
                "critique_rounds": state.get("critique_rounds", 0),
                "calculations": [x.model_dump() for x in state.get("calculations") or []],
                "calc_table": ct.model_dump() if (ct := state.get("calc_table")) else None,
                "missing_docs": [m.model_dump() for m in state.get("missing_docs") or []],
                "escalation_reason": state.get("escalation_reason"),
            }
        )
    if hitl is not None:
        row["hitl"] = hitl
    return row


def index_stats(settings: Settings) -> tuple[int, int]:
    """(Số điểm của collection, số điểm có `eff_to_inferred`) của index Qdrant đang dùng."""
    from qdrant_client import models

    from lawrag.storage.qdrant import make_client

    client = make_client(settings.qdrant_url)
    collection = settings.qdrant_collection
    total = client.count(collection, exact=True).count
    inferred = client.count(
        collection,
        count_filter=models.Filter(
            must_not=[models.IsEmptyCondition(is_empty=models.PayloadField(key="eff_to_inferred"))]
        ),
        exact=True,
    ).count
    return total, inferred


def index_problem(total: int, inferred: int) -> str | None:
    """Lý do index không dùng để đo được; None nếu được."""
    if total == 0:
        return "collection Qdrant rỗng; chạy make index-pull"
    if inferred == 0:
        return (
            "index Qdrant không có payload eff_to_inferred (index cũ hơn v10), lọc theo thời điểm sẽ "
            "sai; chạy make index-pull rồi đo lại"
        )
    return None


def ablation_tag(settings: Settings) -> str:
    """Tên cấu hình ablation đang bật để gắn vào tên file kết quả, ví dụ `no-crag`; đủ thì rỗng."""
    off = [
        name
        for name, enabled in (
            ("adaptive", settings.adaptive_enabled),
            ("crag", settings.crag_enabled),
            ("selfrag", settings.self_critique_enabled),
            ("multihop", settings.multihop_enabled),
            ("calculate", settings.calculate_enabled),
        )
        if not enabled
    ]
    tags = [f"no-{name}" for name in off]
    if settings.agent_retrieve_thinking:
        tags.append("think-retrieve")
    if settings.calc_table_enabled:
        tags.append("calc-table")  # bảng trường hợp cho câu tính toán (deviation #78)
    if settings.calc_table_enabled and settings.formula_cards_enabled:
        tags.append("cards")  # thẻ công thức (deviation #90)
    return "-".join(tags)


class _LLMUnreachableError(Exception):
    """Mất kết nối LLM: dừng cả lượt (các câu sau cũng sẽ hỏng), khác lỗi riêng một câu."""


def main(argv: list[str] | None = None, *, deps: AgentDeps | None = None) -> int:
    """CLI: chọn câu, chạy graph, in bảng, ghi jsonl. Trả 0 nếu xong, 1 nếu không chọn được câu
    nào, 2 nếu LLM hoặc PostgreSQL không kết nối được hoặc index Qdrant không dùng để đo được."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--file",
        type=Path,
        nargs="+",
        default=None,
        help="một hoặc nhiều file; mặc định questions.jsonl",
    )
    parser.add_argument(
        "--split", default="dev", choices=["dev", "test", "all"], help="all: cả hai split"
    )
    parser.add_argument(
        "--split-file",
        type=Path,
        default=None,
        help="file chia dev/test dạng {dev: [id], test: [id]}; --split lấy id từ file này thay cho "
        "trường split của từng câu",
    )
    parser.add_argument("--limit", type=int, default=10, help="0 là chạy hết")
    parser.add_argument("--ids", default="", help="danh sách id, phân cách bằng dấu phẩy")
    parser.add_argument(
        "--graph",
        default="baseline",
        choices=["baseline", "semantic", "no-rag", "agent"],
        help="no-rag = cấu hình 1; semantic = cấu hình 2; baseline = cấu hình 3; agent = cấu hình 4",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="bật verify_citations + sinh lại (--graph agent luôn bật, --graph no-rag không có)",
    )
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--no-checkpoint", action="store_true", help="không dùng PostgreSQL")
    parser.add_argument(
        "--hitl",
        action="store_true",
        help="bộ câu hỏi lại (questions_hitl.jsonl), HITL bật, tự trả lời câu hỏi lại; luôn graph agent",
    )
    parser.add_argument(
        "--disabled-docs",
        action="store_true",
        help="áp danh sách văn bản đã ngừng sử dụng trên trang quản trị (mặc định bỏ qua để số đo "
        "không phụ thuộc thao tác quản trị); danh sách đang áp dụng được ghi vào config",
    )
    parser.add_argument(
        "--include-refuse",
        action="store_true",
        help="bản cơ sở chạy cả câu kỳ vọng từ chối (không có route nên đo xem nó trả lời bừa hay "
        "ra no_basis); graph agent luôn chạy các câu này",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="số câu chạy song song (vLLM gộp lô); >1 thì độ trễ từng câu không dùng để báo cáo",
    )
    args = parser.parse_args(argv)
    if args.workers < 1:
        parser.error("--workers phải từ 1 trở lên")
    if args.hitl:
        if args.no_checkpoint:
            print("--hitl cần PostgreSQL (checkpointer cho interrupt)", file=sys.stderr)
            return 2
        args.graph = "agent"
    if args.file is None:
        name = "questions_hitl.jsonl" if args.hitl else "questions.jsonl"
        args.file = [Path("data/testset") / name]
    all_questions: list[Question] = []
    for path in args.file:
        all_questions.extend(read_questions(path))
    dup = sorted(i for i, n in Counter(x.id for x in all_questions).items() if n > 1)
    if dup:
        print(f"id trùng giữa các file: {', '.join(dup[:5])}", file=sys.stderr)
        return 1
    ids = {x.strip() for x in args.ids.split(",") if x.strip()} or None
    split = args.split
    if args.split_file:
        if split == "all":
            parser.error("--split-file cần --split dev hoặc test")
        # Tập chia riêng (balanced/multihop) có thể khác trường split trong jsonl: lấy id theo file
        split_ids = set(json.loads(args.split_file.read_text(encoding="utf-8"))[split])
        missing = sorted(split_ids - {x.id for x in all_questions})
        if missing:
            print(
                f"{len(missing)} id trong {args.split_file} không có trong --file: "
                f"{', '.join(missing[:5])}",
                file=sys.stderr,
            )
            return 1
        ids = split_ids if ids is None else ids & split_ids
        split = "all"

    index: dict[str, int] = {}
    if deps is None:
        # Đánh giá luôn tắt cache truy xuất (CLAUDE.md), không phụ thuộc .env của máy chạy
        settings = get_settings().model_copy(update={"cache_enabled": False})
        if args.graph != "no-rag":  # cấu hình 1 không truy xuất nên không phụ thuộc index
            total, inferred = index_stats(settings)
            problem = index_problem(total, inferred)
            if problem:
                print(problem, file=sys.stderr)
                return 2
            index = {"index_points": total, "index_points_eff_to_inferred": inferred}
        if not settings.index_id:
            print(
                "cảnh báo: INDEX_ID rỗng, chạy qua make để ghi index vào kết quả", file=sys.stderr
            )
        deps = AgentDeps.from_settings(settings)
    if args.graph == "agent" and deps.settings.hitl_enabled != args.hitl:
        # Đánh giá tự động không có người trả lời câu hỏi lại (đề cương 3.3); bộ hỏi lại thì bật để
        # đo, câu trả lời bổ sung lấy từ testset
        deps.settings = deps.settings.model_copy(update={"hitl_enabled": args.hitl})
    # Lượt đo không ghi hàng đợi leo thang thật: câu testset sẽ lẫn vào trang quản trị (lượt 22/11
    # để lại 313 câu). outcome và escalation_reason đã có trong file kết quả.
    deps.escalation_engine = None
    if deps.settings.disabled_docs_enabled != args.disabled_docs:
        deps.settings = deps.settings.model_copy(
            update={"disabled_docs_enabled": args.disabled_docs}
        )
    settings = deps.settings
    questions = select_questions(
        all_questions,
        split=split,
        limit=args.limit,
        ids=ids,
        include_refuse=(args.graph == "agent" or args.include_refuse) and not args.hitl,
        hitl=args.hitl,
    )
    if not questions:
        print("không có câu nào khớp --split/--ids", file=sys.stderr)
        return 1
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    prefix = "agent-hitl-" if args.hitl else ("" if args.graph == "baseline" else f"{args.graph}-")
    if args.graph == "agent" and (tag := ablation_tag(settings)):
        prefix += f"{tag}-"
    out = args.out or Path("docs/results/baseline") / f"{prefix}{args.split}-{stamp}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    verify = {"agent": True, "no-rag": False}.get(args.graph, args.verify)
    config = {
        "graph": args.graph,
        "model": settings.llm_model,
        "llm_provider_kind": settings.llm_provider_kind,
        "llm_temperature": settings.llm_temperature,
        "llm_seed": settings.llm_seed,
        "llm_max_tokens": settings.llm_max_tokens,
        "index_id": settings.index_id or None,
        **index,
        "thinking": settings.llm_thinking,
        "agent_retrieve_thinking": settings.agent_retrieve_thinking,
        "verify": verify,
        "top_k": settings.retrieval_top_k,
        "rerank_keep": settings.rerank_keep,
        "context_budget_tokens": settings.generate_context_budget_tokens,
        "generate_passage_max_tokens": settings.generate_passage_max_tokens,
        # Cấu hình 1, 2 không rerank dù reranker đã nạp
        "reranker_backend": (
            settings.reranker_backend
            if deps.reranker and args.graph in ("baseline", "agent")
            else None
        ),
        # Văn bản ngừng sử dụng chỉ áp khi chạy với --disabled-docs; khi đó ghi đúng danh sách đã áp
        "disabled_docs_enabled": settings.disabled_docs_enabled,
        "disabled_doc_ids": (
            sorted(deps.disabled_doc_ids()) if settings.disabled_docs_enabled else []
        ),
        # Chạy song song thì các câu tranh GPU: độ trễ là độ trễ lúc tải, không so với lượt tuần tự
        "workers": args.workers,
        "cache_enabled": settings.cache_enabled,
    }
    if args.graph == "agent":
        config.update(
            {
                "hitl_enabled": settings.hitl_enabled,
                "adaptive_enabled": settings.adaptive_enabled,
                "crag_enabled": settings.crag_enabled,
                "self_critique_enabled": settings.self_critique_enabled,
                "multihop_enabled": settings.multihop_enabled,
                "calculate_enabled": settings.calculate_enabled,
                "calc_table_enabled": settings.calc_table_enabled,
                "formula_cards_enabled": settings.formula_cards_enabled,
                "max_iterations": settings.max_iterations,
                "max_tool_calls_per_run": settings.max_tool_calls_per_run,
                "max_tool_calls_total": settings.max_tool_calls_total,
                "max_unproductive_calls": settings.max_unproductive_calls,
                "max_metadata_calls_per_run": settings.max_metadata_calls_per_run,
                "grade_skip_high": settings.grade_skip_high,
                "grade_skip_low": settings.grade_skip_low,
            }
        )
    tags = [args.graph, *(["verify"] if verify else [])]
    callbacks = langfuse_callbacks(settings)
    saver_cm = (
        contextlib.nullcontext(None) if args.no_checkpoint else postgres_checkpointer(settings)
    )
    rows: list[dict[str, Any]] = []
    code = 0
    with contextlib.ExitStack() as stack:
        try:
            saver = stack.enter_context(saver_cm)
        except psycopg.OperationalError:
            print(
                "không kết nối được PostgreSQL; chạy make up hoặc thêm --no-checkpoint",
                file=sys.stderr,
            )
            return 2
        stream = stack.enter_context(out.open("w", encoding="utf-8"))
        if args.graph == "agent":
            graph = build_agent_graph(deps, checkpointer=saver)
        elif args.graph == "no-rag":
            graph = build_no_rag_graph(deps, checkpointer=saver)
        else:
            graph = build_baseline_graph(
                deps,
                verify=verify,
                checkpointer=saver,
                retrieval="semantic" if args.graph == "semantic" else "hybrid",
            )

        def run_one(question: Question) -> dict[str, Any]:
            """Chạy một câu, trả dòng jsonl; mất kết nối LLM thì ném `_LLMUnreachableError`."""
            start = time.perf_counter()
            state, error, hitl_info = None, None, None
            thread_id = f"{args.graph}-{stamp}-{question.id}"
            timer = NodeTimer()  # mỗi câu một bộ đo, chạy song song không lẫn nhau
            run_callbacks = [*callbacks, timer]
            try:
                if args.hitl:
                    state, hitl_info = run_with_reply(
                        graph,
                        question,
                        thread_id=thread_id,
                        callbacks=run_callbacks,
                        tags=tags,
                        session_id=f"{args.graph}-{stamp}",
                    )
                else:
                    state = run_question(
                        graph,
                        question.question,
                        thread_id=thread_id,
                        callbacks=run_callbacks,
                        tags=tags,
                        session_id=f"{args.graph}-{stamp}",
                    )
            except APITimeoutError as exc:  # quá hạn một câu là lỗi của câu đó
                error = f"{type(exc).__name__}: {exc}"
            except APIConnectionError as exc:
                raise _LLMUnreachableError(str(exc)) from exc
            except Exception as exc:  # lỗi một câu không dừng cả lượt
                error = f"{type(exc).__name__}: {exc}"
            return record(
                question,
                state,
                latency_s=time.perf_counter() - start,
                error=error,
                config=config,
                hitl=hitl_info,
                timing=timer.summary(),
            )

        def write(row: dict[str, Any]) -> None:
            rows.append(row)
            stream.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
            stream.flush()

        try:
            if args.workers == 1:
                for question in questions:
                    write(run_one(question))
            else:
                # Ghi theo thứ tự xong trước; bảng in cuối sắp lại theo thứ tự câu hỏi
                unreachable: _LLMUnreachableError | None = None
                with ThreadPoolExecutor(max_workers=args.workers) as pool:
                    futures = [pool.submit(run_one, q) for q in submit_order(questions)]
                    try:
                        for future in as_completed(futures):
                            write(future.result())
                    except _LLMUnreachableError as exc:
                        unreachable = exc
                        for future in futures:
                            future.cancel()
                if unreachable is not None:
                    # Pool đã chờ các câu đang chạy xong: ghi nốt các câu xong mà chưa ghi
                    written = {r["id"] for r in rows}
                    for future in futures:
                        if future.cancelled() or future.exception() is not None:
                            continue
                        if future.result()["id"] not in written:
                            write(future.result())
                order = {q.id: i for i, q in enumerate(questions)}
                rows.sort(key=lambda r: order[r["id"]])
                if unreachable is not None:
                    raise unreachable
        except _LLMUnreachableError as exc:
            print(
                f"không gọi được LLM ({exc}); kiểm LLM_BASE_URL rồi chạy make llm-check",
                file=sys.stderr,
            )
            code = 2
        finally:
            flush_langfuse()
            _print_table(rows)
    print(f"kết quả: {out}")
    return code


def _print_table(rows: list[dict[str, Any]]) -> None:
    print(f"{'id':<7} {'outcome':<9} {'giữ/loại':>8} {'gold':>5} {'giây':>6}")
    for r in rows:
        kept, dropped = len(r["citations"]), len(r["rejected_citations"])
        outcome = r["outcome"] or "LỖI"
        hit = "có" if r["gold_hit"] else "-"
        print(f"{r['id']:<7} {outcome:<9} {kept:>4}/{dropped:<3} {hit:>5} {r['latency_s']:>6}")
    # answered / gold_hit tính trên câu cần trả lời (cả câu kỳ vọng hỏi lại của `--hitl`, trước đây
    # bị bỏ nên bảng ra "answered 0"); câu kỳ vọng từ chối đếm riêng
    retrieve = [r for r in rows if r.get("expected_route", "retrieve") != "refuse"]
    answered = sum(r["outcome"] == "answered" for r in retrieve)
    hits = sum(r["gold_hit"] for r in retrieve)
    print(f"tổng {len(rows)} câu: answered {answered}, gold_hit {hits}")
    refuse = [r for r in rows if r.get("expected_route") == "refuse"]
    if refuse:
        print(f"refused {sum(r['outcome'] == 'refused' for r in refuse)}/{len(refuse)}")
    routed = [r for r in rows if "expected_route" in r]
    if routed:
        right = sum(r["route_label"] == r["expected_route"] for r in routed)
        print(f"route đúng: {right}/{len(routed)}")
        pairs = Counter((r["expected_route"], r["route_label"] or "LỖI") for r in routed)
        print(
            "route kỳ vọng→thực tế: "
            + ", ".join(f"{e}→{a} {n}" for (e, a), n in sorted(pairs.items()))
        )
        group2 = [r for r in routed if r["group"] == 2]
        if group2:
            split = sum(len(r["sub_questions"]) >= 2 for r in group2)
            print(f"nhóm 2 có ≥ 2 câu con: {split}/{len(group2)}")
        indexes = [c.get("query_index") for r in routed for c in r["context"]]
        from_sub = sum(i is not None and i >= 1 for i in indexes)
        print(f"đoạn từ câu con trong ngữ cảnh: {from_sub}/{len(indexes)}")
        _print_loop_stats([r for r in routed if r.get("route_label") == "retrieve"])
    _print_timing(rows)


def _print_timing(rows: list[dict[str, Any]]) -> None:
    """Thời gian theo node cộng trên mọi câu: phần trăm, giây trung bình mỗi câu, phần của LLM.

    Chỉ đúng nghĩa với lượt `--workers 1`; chạy song song thì các câu tranh GPU nên thời gian
    LLM bị đội lên.
    """
    timings = [r["timing"] for r in rows if r.get("timing")]
    if not timings:
        return
    total = aggregate(timings)
    node_s = sum(e["s"] for e in total.values())
    llm_s = sum(e["llm_s"] for e in total.values())
    n = len(timings)
    print(f"thời gian theo node ({n} câu, trung bình {node_s / n:.1f} s/câu, LLM {llm_s / n:.1f}):")
    print(f"  {'node':<20} {'%':>5} {'s/câu':>7} {'LLM %':>6} {'LLM/câu':>8} {'token ra/câu':>12}")
    for node, e in sorted(total.items(), key=lambda kv: -kv[1]["s"]):
        share = e["s"] / node_s * 100 if node_s else 0.0
        llm_share = e["llm_s"] / e["s"] * 100 if e["s"] else 0.0
        print(
            f"  {node:<20} {share:>5.1f} {e['s'] / n:>7.2f} {llm_share:>6.0f} "
            f"{e['llm_calls'] / n:>8.1f} {e['completion_tokens'] / n:>12.0f}"
        )


def percentile(values: list[int], q: float) -> int:
    """Phân vị kiểu nearest-rank (q trong 0..100); danh sách rỗng trả 0."""
    if not values:
        return 0
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100 * len(ordered)))
    return ordered[rank - 1]


def _print_loop_stats(rows: list[dict[str, Any]]) -> None:
    """Số liệu vòng lặp agent: lượt tool (trung bình, p95), số vòng, kết quả grade, outcome."""
    if not rows:
        return
    calls = [r.get("tool_call_count", 0) for r in rows]
    print(
        f"lượt tool/câu: trung bình {sum(calls) / len(calls):.1f}, p95 {percentile(calls, 95)}, "
        f"tối đa {max(calls)}; câu bị cắt ngân sách: {sum(bool(r.get('truncated')) for r in rows)}"
    )
    rounds = Counter(r.get("iteration", 0) + 1 for r in rows)
    print("số vòng truy xuất: " + ", ".join(f"{k} vòng {v}" for k, v in sorted(rounds.items())))
    grades = Counter(r.get("retrieval_eval") or "-" for r in rows)
    skipped = sum(bool(r.get("grade_skipped")) for r in rows)
    print(
        "grade_context lần cuối: "
        + ", ".join(f"{k} {v}" for k, v in sorted(grades.items()))
        + f"; bỏ qua LLM {skipped}/{len(rows)}"
    )
    outcomes = Counter(r.get("outcome") or "LỖI" for r in rows)
    print("outcome: " + ", ".join(f"{k} {v}" for k, v in sorted(outcomes.items())))
    tools = Counter(t["name"] for r in rows for t in r.get("tool_trace") or [])
    print("tool đã gọi: " + ", ".join(f"{k} {v}" for k, v in tools.most_common()))
    print(
        f"câu mô hình không gọi tool: {_rows_warned(rows, 'mô hình không gọi tool')}; "
        f"đọc lời gọi từ phần chữ: {_rows_warned(rows, 'lời gọi tool từ phần chữ')}; "
        f"dừng sớm vì không có đoạn mới: {_rows_warned(rows, 'liền không có đoạn mới')}"
    )


def _rows_warned(rows: list[dict[str, Any]], text: str) -> int:
    """Số câu có ít nhất một cảnh báo chứa `text`."""
    return sum(any(text in w for w in r.get("warnings") or []) for r in rows)


if __name__ == "__main__":
    sys.exit(main())
