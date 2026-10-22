"""Chạy graph bản cơ sở trên câu của bộ kiểm thử, in bảng và ghi jsonl (`make baseline-dev`).

Không tính độ đo chính thức (việc của `eval/`, GĐ 6); `gold_hit` chỉ để soát nhanh: có trích dẫn
nào trùng số hiệu và số Điều của nhãn không. Cần vLLM đang chạy ở `LLM_BASE_URL` (deviation #38).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from openai import APIConnectionError, APITimeoutError

from lawrag.agent.deps import AgentDeps
from lawrag.agent.graph import (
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


def select_questions(
    questions: list[Question], *, split: str, limit: int, ids: set[str] | None
) -> list[Question]:
    """Câu cần truy xuất của `split` (bản cơ sở không có route), theo thứ tự file."""
    chosen = [
        x
        for x in questions
        if x.split == split and x.expected_route == "retrieve" and (ids is None or x.id in ids)
    ]
    return chosen[:limit] if limit else chosen


def gold_hit(question: Question, citations: list[Citation], context: list[Passage]) -> bool:
    """Có trích dẫn nào trùng số hiệu + số Điều của nhãn. `verify=False` thì `Citation.doc_num`
    còn rỗng (chỉ verify điền trường hiển thị), nên tra số hiệu theo `passage_id` trong `context`."""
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
    return {
        "id": question.id,
        "group": question.group,
        "question": question.question,
        "outcome": state.get("outcome"),
        "final_answer": state.get("final_answer"),
        "citations": [c.model_dump() for c in citations],
        "rejected_citations": [c.model_dump() for c in state.get("rejected_citations") or []],
        "context": [
            {"passage_id": p.passage_id, "citation": p.citation, "score": p.score}
            for p in state.get("context") or []
        ],
        "warnings": state.get("warnings") or [],
        "regenerations": state.get("regenerations", 0),
        "gold": [g.model_dump() for g in question.gold],
        "gold_hit": gold_hit(question, citations, state.get("context") or []),
        "latency_s": round(latency_s, 2),
        "error": error,
        "config": config,
    }


def main(argv: list[str] | None = None, *, deps: AgentDeps | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, default=Path("data/testset/questions.jsonl"))
    parser.add_argument("--split", default="dev", choices=["dev", "test"])
    parser.add_argument("--limit", type=int, default=10, help="0 là chạy hết")
    parser.add_argument("--ids", default="", help="danh sách id, phân cách bằng dấu phẩy")
    parser.add_argument("--verify", action="store_true", help="bật verify_citations + sinh lại")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--no-checkpoint", action="store_true", help="không dùng PostgreSQL")
    args = parser.parse_args(argv)

    deps = deps or AgentDeps.from_settings(get_settings())
    settings = deps.settings
    ids = {x.strip() for x in args.ids.split(",") if x.strip()} or None
    questions = select_questions(
        read_questions(args.file), split=args.split, limit=args.limit, ids=ids
    )
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = args.out or Path("docs/results/baseline") / f"{args.split}-{stamp}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    config = {
        "model": settings.llm_model,
        "verify": args.verify,
        "top_k": settings.retrieval_top_k,
        "rerank_keep": settings.rerank_keep,
        "context_budget_tokens": settings.generate_context_budget_tokens,
        "reranker_backend": settings.reranker_backend if deps.reranker else None,
    }
    tags = ["baseline", *(["verify"] if args.verify else [])]
    callbacks = langfuse_callbacks(settings)
    saver_cm = (
        contextlib.nullcontext(None) if args.no_checkpoint else postgres_checkpointer(settings)
    )
    rows: list[dict[str, Any]] = []
    code = 0
    with saver_cm as saver, out.open("w", encoding="utf-8") as stream:
        graph = build_baseline_graph(deps, verify=args.verify, checkpointer=saver)
        try:
            for question in questions:
                start = time.perf_counter()
                state, error = None, None
                try:
                    state = run_question(
                        graph,
                        question.question,
                        thread_id=f"baseline-{stamp}-{question.id}",
                        callbacks=callbacks,
                        tags=tags,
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
    answered = sum(r["outcome"] == "answered" for r in rows)
    hits = sum(r["gold_hit"] for r in rows)
    print(f"tổng {len(rows)} câu: answered {answered}, gold_hit {hits}")


if __name__ == "__main__":
    sys.exit(main())
