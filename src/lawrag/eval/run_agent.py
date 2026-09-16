"""Chạy Agent trên bộ kiểm thử theo một trong sáu cấu hình ablation, ghi kết quả từng câu ra jsonl.

Sáu cấu hình của đề cương (mục 3.5), tất cả chạy trên bản self-host, `HITL_ENABLED=false`:

| Tên | Cấu hình | Cách dựng |
|---|---|---|
| `no_rag` | (1) Qwen3-14B không RAG | LLM trả lời thẳng, không tool, không ngữ cảnh |
| `semantic` | (2) chỉ semantic search | graph baseline, `baseline_mode="semantic"` |
| `hybrid` | (3) hybrid + rerank một lần | graph baseline, `baseline_mode="hybrid"` |
| `agentic` | (4) Agentic đầy đủ | graph đầy đủ |
| `no_critique` | (5a) bỏ self-critique | graph đầy đủ, `SELF_CRITIQUE_ENABLED=false` |
| `no_multihop` | (5b) bỏ multi-hop | graph đầy đủ, `MAX_ITERATIONS=1` |
| `no_calculate` | (6) bỏ tool calculate | graph đầy đủ, `disabled_tools={"calculate"}` |

Mỗi dòng kết quả đủ để `citation_eval.py` (tất định) và `answer_eval.py` (judge) chấm mà không
phải chạy lại Agent: outcome, câu trả lời, trích dẫn, ngữ cảnh đã dùng, số lượt tool, độ trễ.

    .venv/bin/python -m lawrag.eval.run_agent --config agentic --split test
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict, Field

from lawrag.agent.deps import AgentDeps
from lawrag.agent.graph import build_baseline_graph, build_graph, run_question
from lawrag.agent.state import State
from lawrag.config import Settings, get_settings
from lawrag.eval.testset import Question, load_questions

MAX_CONTEXT_CHARS = 1500


@dataclass(frozen=True)
class RunConfig:
    name: str
    description: str
    graph: str  # full | baseline | none
    settings: dict[str, Any] = field(default_factory=dict)
    baseline_mode: str = "hybrid"
    disabled_tools: frozenset[str] = frozenset()


CONFIGS: dict[str, RunConfig] = {
    c.name: c
    for c in (
        RunConfig("no_rag", "Qwen3-14B không RAG", "none"),
        RunConfig("semantic", "RAG chỉ semantic search", "baseline", baseline_mode="semantic"),
        RunConfig("hybrid", "RAG hybrid + rerank, truy xuất một lần", "baseline"),
        RunConfig("agentic", "Agentic RAG đầy đủ", "full"),
        RunConfig(
            "no_critique", "Agentic bỏ self-critique", "full", {"self_critique_enabled": False}
        ),
        RunConfig("no_multihop", "Agentic bỏ multi-hop", "full", {"max_iterations": 1}),
        RunConfig(
            "no_calculate",
            "Agentic bỏ tool calculate",
            "full",
            disabled_tools=frozenset({"calculate"}),
        ),
    )
}


class RunRow(BaseModel):
    """Một câu hỏi đã chạy. Đủ trường để hai script chấm đọc lại."""

    model_config = ConfigDict(extra="forbid")

    id: str
    group: int
    config: str
    question: str
    expected_outcome: str
    expected_value: float | None = None
    outcome: str | None
    route_label: str | None = None
    answer: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    context: list[dict[str, str]] = Field(default_factory=list)
    tool_calls: int = 0
    iterations: int = 0
    tool_names: list[str] = Field(default_factory=list)
    latency_ms: int = 0
    error: str | None = None


def apply_config(deps: AgentDeps, config: RunConfig) -> AgentDeps:
    """Bản sao `deps` với cấu hình ablation; HITL luôn tắt khi đánh giá."""
    settings = deps.settings.model_copy(update={"hitl_enabled": False, **config.settings})
    return replace(
        deps,
        settings=settings,
        baseline_mode=config.baseline_mode,
        disabled_tools=config.disabled_tools,
    )


NO_RAG_SYSTEM = (
    "Bạn là trợ lý pháp luật lao động Việt Nam. Trả lời ngắn gọn bằng tiếng Việt dựa trên kiến "
    "thức của bạn; nếu không chắc thì nói không chắc. Nêu điều luật nếu bạn nhớ."
)


def no_rag_answer(deps: AgentDeps, question: str) -> State:
    """Cấu hình 1: LLM trả lời thẳng, không tool, không ngữ cảnh. Không có trích dẫn kiểm được."""
    message = deps.llm.invoke(
        [SystemMessage(content=NO_RAG_SYSTEM), HumanMessage(content=question)]
    )
    text = message.content if isinstance(message.content, str) else str(message.content)
    return State(final_answer=text.strip(), outcome="answered", citations=[], context=[])


def make_runner(deps: AgentDeps, config: RunConfig) -> Callable[[str], State]:
    deps = apply_config(deps, config)
    if config.graph == "none":
        return lambda q: no_rag_answer(deps, q)
    builder = build_graph if config.graph == "full" else build_baseline_graph
    graph = builder(deps)
    return lambda q: run_question(graph, q, thread_id=f"eval-{config.name}")


def to_row(question: Question, config: RunConfig, state: State, latency_ms: int) -> RunRow:
    context = [
        {"chunk_id": p.chunk_id, "citation": p.citation, "text": p.text[:MAX_CONTEXT_CHARS]}
        for p in state.get("context", [])
    ]
    return RunRow(
        id=question.id,
        group=question.group,
        config=config.name,
        question=question.question,
        expected_outcome=question.expected_outcome,
        expected_value=question.expected_value,
        outcome=state.get("outcome"),
        route_label=state.get("route_label"),
        answer=state.get("final_answer", ""),
        citations=[c.model_dump() for c in state.get("citations", [])],
        context=context,
        tool_calls=state.get("tool_call_count", 0),
        iterations=state.get("iteration", 0),
        tool_names=[t.name for t in state.get("tool_trace", [])],
        latency_ms=latency_ms,
    )


def run_config(
    deps: AgentDeps,
    config: RunConfig,
    questions: list[Question],
    *,
    split: str | None = None,
    runner: Callable[[str], State] | None = None,
) -> list[RunRow]:
    """Chạy từng câu; lỗi ở một câu ghi vào `error` và đi tiếp, không làm hỏng cả đợt."""
    run = runner or make_runner(deps, config)
    rows: list[RunRow] = []
    for q in questions:
        if split and q.split != split:
            continue
        started = time.perf_counter()
        try:
            state = run(q.question)
            row = to_row(q, config, state, int((time.perf_counter() - started) * 1000))
        except Exception as exc:  # noqa: BLE001 - ghi lỗi từng câu để phân tích
            row = RunRow(
                id=q.id,
                group=q.group,
                config=config.name,
                question=q.question,
                expected_outcome=q.expected_outcome,
                expected_value=q.expected_value,
                outcome=None,
                answer="",
                latency_ms=int((time.perf_counter() - started) * 1000),
                error=f"{type(exc).__name__}: {exc}",
            )
        rows.append(row)
    return rows


def write_rows(path: Path, rows: list[RunRow]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(r.model_dump_json() + "\n")


def read_rows(path: Path) -> list[RunRow]:
    with path.open(encoding="utf-8") as fh:
        return [RunRow.model_validate_json(line) for line in fh if line.strip()]


def main(argv: list[str] | None = None) -> int:
    settings: Settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--config", choices=sorted(CONFIGS), default="agentic")
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument(
        "--questions", type=Path, default=settings.data_dir / "testset" / "questions.jsonl"
    )
    parser.add_argument("--limit", type=int, default=0, help="chỉ chạy N câu đầu, để thử")
    parser.add_argument("--out-dir", type=Path, default=Path("docs/results"))
    args = parser.parse_args(argv)

    if not args.questions.exists():
        raise SystemExit(f"không thấy {args.questions}")
    questions = [q for q in load_questions(args.questions) if q.split == args.split]
    if args.limit:
        questions = questions[: args.limit]
    if settings.hitl_enabled:
        print("chú ý: HITL_ENABLED=true trong .env, đánh giá sẽ tự tắt cho lượt chạy này")

    deps = AgentDeps.from_settings(settings)
    config = CONFIGS[args.config]
    rows = run_config(deps, config, questions)
    out = args.out_dir / f"run-{config.name}-{args.split}.jsonl"
    write_rows(out, rows)
    errors = sum(1 for r in rows if r.error)
    print(f"{config.name}: {len(rows)} câu, {errors} lỗi -> {out}")
    print("chấm tiếp bằng: python -m lawrag.eval.citation_eval --run", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
