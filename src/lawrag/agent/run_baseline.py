"""Chạy graph bản cơ sở hoặc graph agent trên bộ kiểm thử, in bảng, ghi jsonl (`make baseline-dev`).

Graph agent chạy `--limit` câu truy xuất rồi thêm mọi câu kỳ vọng từ chối của split để đo route.
Không tính độ đo chính thức (việc của `eval/`, GĐ 6); `gold_hit` chỉ để soát nhanh: có trích dẫn
nào trùng số hiệu và số Điều của nhãn không. Cần vLLM đang chạy ở `LLM_BASE_URL` (deviation #38).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

import psycopg
from openai import APIConnectionError, APITimeoutError

from lawrag.agent.deps import AgentDeps
from lawrag.agent.graph import (
    build_agent_graph,
    build_baseline_graph,
    flush_langfuse,
    langfuse_callbacks,
    postgres_checkpointer,
    run_question,
)
from lawrag.agent.state import Citation, State
from lawrag.config import get_settings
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
) -> list[Question]:
    """Câu của `split` theo thứ tự file. Bản cơ sở không có route nên chỉ lấy câu cần truy xuất;
    graph agentic lấy thêm mọi câu kỳ vọng từ chối của split (khớp `ids` nếu có) sau các câu truy
    xuất, để đo route. `limit` chỉ áp lên câu truy xuất."""
    pool = [x for x in questions if x.split == split and (ids is None or x.id in ids)]
    chosen = [x for x in pool if x.expected_route == "retrieve"]
    chosen = chosen[:limit] if limit else chosen
    if include_refuse:
        chosen += [x for x in pool if x.expected_route == "refuse"]
    return chosen


def gold_hit(question: Question, citations: list[Citation], context: list[Passage]) -> bool:
    """Có trích dẫn nào trùng số hiệu + số Điều của nhãn. `Citation.doc_num` thường đã được
    `generate` điền; tra theo `passage_id` trong `context` chỉ là đường dự phòng khi còn rỗng."""
    gold = {(norm_doc_num(g.doc_num), g.article) for g in question.gold}
    doc_num_of = {p.passage_id: p.doc_num for p in context}
    return any(
        (norm_doc_num(c.doc_num or doc_num_of.get(c.passage_id)), c.article_number) in gold
        for c in citations
    )


def record(
    question: Question,
    state: State | None,
    *,
    latency_s: float,
    error: str | None,
    config: dict[str, Any],
) -> dict[str, Any]:
    """Một dòng jsonl kết quả của một câu."""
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
            }
        )
    return row


def main(argv: list[str] | None = None, *, deps: AgentDeps | None = None) -> int:
    """CLI: chọn câu, chạy graph, in bảng, ghi jsonl. Trả 0 nếu xong, 1 nếu không chọn được câu
    nào, 2 nếu LLM hoặc PostgreSQL không kết nối được."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, default=Path("data/testset/questions.jsonl"))
    parser.add_argument("--split", default="dev", choices=["dev", "test"])
    parser.add_argument("--limit", type=int, default=10, help="0 là chạy hết")
    parser.add_argument("--ids", default="", help="danh sách id, phân cách bằng dấu phẩy")
    parser.add_argument(
        "--graph",
        default="baseline",
        choices=["baseline", "agent"],
        help="baseline = cấu hình 3; agent = graph agentic đang dựng",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="bật verify_citations + sinh lại (với --graph agent thì verify luôn bật)",
    )
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--no-checkpoint", action="store_true", help="không dùng PostgreSQL")
    args = parser.parse_args(argv)

    deps = deps or AgentDeps.from_settings(get_settings())
    settings = deps.settings
    ids = {x.strip() for x in args.ids.split(",") if x.strip()} or None
    questions = select_questions(
        read_questions(args.file),
        split=args.split,
        limit=args.limit,
        ids=ids,
        include_refuse=args.graph == "agent",
    )
    if not questions:
        print("không có câu nào khớp --split/--ids", file=sys.stderr)
        return 1
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    prefix = "agent-" if args.graph == "agent" else ""
    out = args.out or Path("docs/results/baseline") / f"{prefix}{args.split}-{stamp}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    verify = True if args.graph == "agent" else args.verify
    config = {
        "graph": args.graph,
        "model": settings.llm_model,
        "verify": verify,
        "top_k": settings.retrieval_top_k,
        "rerank_keep": settings.rerank_keep,
        "context_budget_tokens": settings.generate_context_budget_tokens,
        "reranker_backend": settings.reranker_backend if deps.reranker else None,
    }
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
        graph = (
            build_agent_graph(deps, checkpointer=saver)
            if args.graph == "agent"
            else build_baseline_graph(deps, verify=args.verify, checkpointer=saver)
        )
        try:
            for question in questions:
                start = time.perf_counter()
                state, error = None, None
                try:
                    state = run_question(
                        graph,
                        question.question,
                        thread_id=f"{args.graph}-{stamp}-{question.id}",
                        callbacks=callbacks,
                        tags=tags,
                        session_id=f"{args.graph}-{stamp}",
                    )
                except APITimeoutError as exc:  # quá hạn một câu là lỗi của câu đó
                    error = f"{type(exc).__name__}: {exc}"
                except APIConnectionError as exc:
                    print(
                        f"không gọi được LLM ({exc}); kiểm LLM_BASE_URL rồi chạy make llm-check",
                        file=sys.stderr,
                    )
                    code = 2
                    break
                except Exception as exc:  # lỗi một câu không dừng cả lượt
                    error = f"{type(exc).__name__}: {exc}"
                row = record(
                    question,
                    state,
                    latency_s=time.perf_counter() - start,
                    error=error,
                    config=config,
                )
                rows.append(row)
                stream.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
                stream.flush()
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
    # answered / gold_hit chỉ tính trên câu cần truy xuất; câu kỳ vọng từ chối đếm riêng
    retrieve = [r for r in rows if r.get("expected_route", "retrieve") == "retrieve"]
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


if __name__ == "__main__":
    sys.exit(main())
