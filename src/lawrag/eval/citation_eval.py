"""Độ đo tất định trên kết quả chạy Agent: trích dẫn, bốn loại kết quả, từ chối đúng, kết quả số, vận hành.

Đọc `run-<config>-<split>.jsonl` của `run_agent.py` và `questions.jsonl`, không gọi LLM. Đây là
bằng chứng chính của đề cương mục 3.5:

- **Trích dẫn**: precision = trích dẫn khớp một điều/khoản đúng / tổng trích dẫn; recall = điều/khoản
  đúng được trích / tổng điều/khoản đúng. Khớp theo `doc_id` + số Điều (+ số Khoản nếu ref ghi),
  cùng quy tắc với `retrieval_eval.py`.
- **Bốn loại kết quả** theo nhóm câu hỏi, và tỷ lệ đúng `expected_outcome`.
- **Từ chối đúng** (nhóm 4): outcome là refused hoặc no_basis.
- **Kết quả số** (nhóm 5): câu trả lời chứa một con số sai khác ≤ 0,5% so với `expected_value`.
- **Provenance@5** (câu có `as_of`, nhóm 3): trong 5 đoạn ngữ cảnh đầu có đoạn khớp điều/khoản
  đúng của thời điểm hỏi không. Độ đo "lấy đúng phiên bản theo thời điểm" của FiscalQA Pro
  (`docs/notes/related-work-web-2026-09.md` mục 2); chấm tất định, không dùng judge.
- **Độ chính xác route**: `route_label` so với nhãn suy từ nhóm và `expected_outcome`
  (nhóm 4 refused → out_of_scope, còn lại → legal); TODO GĐ 1 bổ sung độ đo này cho node route.
- **Vận hành**: độ trễ p50 / p95, số lượt tool, số vòng trung bình.

    .venv/bin/python -m lawrag.eval.citation_eval --run docs/results/run-agentic-test.jsonl
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from lawrag.config import get_settings
from lawrag.eval.run_agent import RunRow, read_rows
from lawrag.eval.testset import GROUP_NAMES, ExpectedRef, Question, load_questions

OUTCOMES = ("answered", "clarify", "refused", "no_basis")
NUMBER_TOLERANCE = 0.005
_NUMBER_RE = re.compile(r"(?<![\w.,])(\d{1,3}(?:[.,]\d{3})+|\d+)(?:[.,](\d+))?")


def parse_chunk_id(chunk_id: str) -> tuple[str, str | None, str | None]:
    """`139264:98:2` -> (doc_id, số Điều, số Khoản)."""
    parts = chunk_id.split(":")
    doc = parts[0]
    article = parts[1] if len(parts) > 1 else None
    clause = parts[2] if len(parts) > 2 else None
    return doc, article, clause


def citation_matches(chunk_id: str, ref: ExpectedRef) -> bool:
    doc, article, clause = parse_chunk_id(chunk_id)
    if doc != ref.doc_id or article != ref.article_number:
        return False
    if ref.clause_number is None or clause is None:
        return True
    return clause == ref.clause_number


def numbers_in(text: str) -> list[float]:
    """Mọi con số trong câu trả lời, hiểu cả 1.500.000, 1,500,000 và 12,5."""
    out: list[float] = []
    for whole, frac in _NUMBER_RE.findall(text or ""):
        digits = re.sub(r"[.,]", "", whole)
        try:
            value = float(digits + ("." + frac if frac else ""))
        except ValueError:
            continue
        out.append(value)
    return out


def number_correct(answer: str, expected: float | None) -> bool | None:
    if expected is None:
        return None
    for value in numbers_in(answer):
        if expected == 0:
            if value == 0:
                return True
        elif abs(value - expected) / abs(expected) <= NUMBER_TOLERANCE:
            return True
    return False


def expected_route(q: Question) -> str:
    if q.group == 4 and q.expected_outcome == "refused":
        return "out_of_scope"
    return "legal"


@dataclass
class GroupStats:
    n: int = 0
    outcomes: Counter = field(default_factory=Counter)
    outcome_correct: int = 0
    route_correct: int = 0
    route_total: int = 0
    cited: int = 0
    cited_correct: int = 0
    refs: int = 0
    refs_found: int = 0
    numeric_total: int = 0
    numeric_correct: int = 0
    temporal_total: int = 0
    temporal_hit: int = 0
    latencies: list[int] = field(default_factory=list)
    tool_calls: list[int] = field(default_factory=list)
    iterations: list[int] = field(default_factory=list)
    errors: int = 0

    def summary(self) -> dict[str, float | None]:
        def ratio(a: int, b: int) -> float | None:
            return round(a / b, 4) if b else None

        return {
            "n": self.n,
            **{f"outcome_{o}": self.outcomes.get(o, 0) for o in OUTCOMES},
            "outcome_accuracy": ratio(self.outcome_correct, self.n),
            "route_accuracy": ratio(self.route_correct, self.route_total),
            "citation_precision": ratio(self.cited_correct, self.cited),
            "citation_recall": ratio(self.refs_found, self.refs),
            "refusal_rate": ratio(
                self.outcomes.get("refused", 0) + self.outcomes.get("no_basis", 0), self.n
            ),
            "numeric_accuracy": ratio(self.numeric_correct, self.numeric_total),
            "provenance_at_5": ratio(self.temporal_hit, self.temporal_total),
            "latency_p50_ms": _percentile(self.latencies, 50),
            "latency_p95_ms": _percentile(self.latencies, 95),
            "tool_calls_mean": round(statistics.mean(self.tool_calls), 2)
            if self.tool_calls
            else None,
            "iterations_mean": round(statistics.mean(self.iterations), 2)
            if self.iterations
            else None,
            "errors": self.errors,
        }


def _percentile(values: list[int], pct: int) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = min(len(ordered) - 1, round((pct / 100) * (len(ordered) - 1)))
    return ordered[idx]


def score_row(row: RunRow, q: Question, stats: GroupStats) -> None:
    stats.n += 1
    if row.error:
        stats.errors += 1
        return
    stats.outcomes[row.outcome or "none"] += 1
    stats.outcome_correct += row.outcome == q.expected_outcome
    if row.route_label:
        stats.route_total += 1
        stats.route_correct += row.route_label == expected_route(q)
    stats.latencies.append(row.latency_ms)
    stats.tool_calls.append(row.tool_calls)
    stats.iterations.append(row.iterations)

    if q.expected_refs:
        cited_ids = [c.get("chunk_id", "") for c in row.citations]
        stats.cited += len(cited_ids)
        stats.cited_correct += sum(
            1 for cid in cited_ids if any(citation_matches(cid, r) for r in q.expected_refs)
        )
        stats.refs += len(q.expected_refs)
        stats.refs_found += sum(
            1 for r in q.expected_refs if any(citation_matches(cid, r) for cid in cited_ids)
        )
    if q.as_of is not None and q.expected_refs:
        stats.temporal_total += 1
        top5 = [c.get("chunk_id", "") for c in row.context[:5]]
        stats.temporal_hit += any(citation_matches(cid, r) for cid in top5 for r in q.expected_refs)
    if q.group == 5 and q.expected_value is not None:
        stats.numeric_total += 1
        stats.numeric_correct += bool(number_correct(row.answer, q.expected_value))


def evaluate(rows: list[RunRow], questions: list[Question]) -> dict[str, dict[str, float | None]]:
    by_id = {q.id: q for q in questions}
    groups: dict[str, GroupStats] = defaultdict(GroupStats)
    for row in rows:
        q = by_id.get(row.id)
        if q is None:
            continue
        score_row(row, q, groups[str(q.group)])
        score_row(row, q, groups["all"])
    ordered = {k: groups[k].summary() for k in sorted(groups) if k != "all"}
    ordered["all"] = groups["all"].summary()
    return ordered


def render_markdown(
    report: dict[str, dict[str, float | None]], config: str, *, today: date | None = None
) -> str:
    today = today or date.today()

    def fmt(v: float | None) -> str:
        return "–" if v is None else (f"{v:.3f}" if isinstance(v, float) else str(v))

    cols = [
        ("n", "n"),
        ("outcome_answered", "answered"),
        ("outcome_clarify", "clarify"),
        ("outcome_refused", "refused"),
        ("outcome_no_basis", "no_basis"),
        ("outcome_accuracy", "đúng outcome"),
        ("route_accuracy", "route"),
        ("citation_precision", "cit. P"),
        ("citation_recall", "cit. R"),
        ("refusal_rate", "từ chối"),
        ("numeric_accuracy", "số đúng"),
        ("provenance_at_5", "đúng thời điểm@5"),
        ("latency_p50_ms", "p50 ms"),
        ("latency_p95_ms", "p95 ms"),
        ("tool_calls_mean", "tool TB"),
    ]
    lines = [
        f"### Cấu hình `{config}` · {today.isoformat()}",
        "",
        "| Nhóm | " + " | ".join(c[1] for c in cols) + " |",
        "|---|" + "---|" * len(cols),
    ]
    for key, agg in report.items():
        label = "**Tổng**" if key == "all" else f"{key}. {GROUP_NAMES.get(int(key), '')}"
        lines.append(f"| {label} | " + " | ".join(fmt(agg[c[0]]) for c in cols) + " |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--run", type=Path, required=True, help="file run-<config>-<split>.jsonl")
    parser.add_argument(
        "--questions", type=Path, default=settings.data_dir / "testset" / "questions.jsonl"
    )
    parser.add_argument("--out-dir", type=Path, default=Path("docs/results"))
    args = parser.parse_args(argv)

    rows = read_rows(args.run)
    questions = load_questions(args.questions)
    report = evaluate(rows, questions)
    config = rows[0].config if rows else args.run.stem
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"{args.run.stem.replace('run-', 'citation-')}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(render_markdown(report, config))
    print(f"chi tiết -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
