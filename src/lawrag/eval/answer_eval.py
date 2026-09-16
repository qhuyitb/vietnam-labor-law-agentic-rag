"""Chấm câu trả lời bằng LLM-as-judge (Qwen3-32B tự host): bám ngữ cảnh, liên quan, đúng đáp án mẫu.

Ba độ đo, mỗi độ đo một lượt judge với structured output, thang 1–5 quy về 0–1:

- **faithfulness**: mọi khẳng định trong câu trả lời có trong ngữ cảnh đã dùng không (RAGAS
  Faithfulness). Chỉ chấm câu `answered` có ngữ cảnh.
- **answer_relevancy**: câu trả lời có nhắm đúng câu hỏi không.
- **answer_correctness**: so với `expected_answer` do người gán (Answer Correctness).

Judge là bản Qwen3-32B tự host, khác và lớn hơn mô hình của hệ thống; không dùng API thương mại.
RAGAS không được gọi trực tiếp (xem `docs/notes/deviations.md`): ba prompt ở đây làm cùng việc,
chạy được trên endpoint OpenAI-compatible bất kỳ, và không kéo thêm phụ thuộc `datasets`.
Trước khi chạy cả bộ, chấm thử 20 câu có nhãn tay để chắc judge chấm hợp lý (TODO GĐ 6).

    .venv/bin/python -m lawrag.eval.answer_eval --run docs/results/run-agentic-test.jsonl
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict, Field

from lawrag.agent.llm import invoke_structured, make_judge
from lawrag.config import get_settings
from lawrag.eval.run_agent import RunRow, read_rows
from lawrag.eval.testset import GROUP_NAMES, Question, load_questions

Metric = Literal["faithfulness", "answer_relevancy", "answer_correctness"]
METRICS: tuple[Metric, ...] = ("faithfulness", "answer_relevancy", "answer_correctness")


class JudgeScore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    score: int = Field(ge=1, le=5)
    reason: str = ""


SYSTEM = (
    "Bạn là giám khảo chấm câu trả lời của hệ thống hỏi đáp pháp luật lao động Việt Nam. Chấm "
    "khách quan theo đúng tiêu chí được giao, thang 1 (rất kém) đến 5 (rất tốt), trả về JSON "
    '{"score": <1-5>, "reason": "<một câu>"}. Không tự bổ sung kiến thức pháp luật ngoài tài liệu được đưa.'
)

RUBRICS: dict[Metric, str] = {
    "faithfulness": (
        "Tiêu chí BÁM NGỮ CẢNH: mọi khẳng định pháp lý trong câu trả lời phải có trong các đoạn ngữ "
        "cảnh. 5 = tất cả đều có căn cứ trong ngữ cảnh; 3 = phần lớn có, một ý ngoài ngữ cảnh; "
        "1 = nhiều ý bịa hoặc trái ngữ cảnh."
    ),
    "answer_relevancy": (
        "Tiêu chí LIÊN QUAN: câu trả lời có nhắm đúng và đủ các ý câu hỏi đặt ra không, không lan "
        "man. 5 = trả lời thẳng, đủ ý; 3 = đúng chủ đề nhưng thiếu ý hoặc dài dòng; 1 = lạc đề."
    ),
    "answer_correctness": (
        "Tiêu chí ĐÚNG SO VỚI ĐÁP ÁN MẪU: so nội dung câu trả lời với đáp án mẫu do người soạn. "
        "5 = trùng ý và số liệu; 3 = đúng một phần hoặc thiếu điều kiện; 1 = sai hoặc trái đáp án."
    ),
}


def build_messages(metric: Metric, row: RunRow, q: Question | None) -> list:
    parts = [RUBRICS[metric], f"Câu hỏi: {row.question}"]
    if metric == "faithfulness":
        ctx = "\n\n".join(
            f"[{i}] {c['citation']}\n{c['text']}" for i, c in enumerate(row.context, 1)
        )
        parts.append("Ngữ cảnh:\n" + (ctx or "(không có)"))
    if metric == "answer_correctness":
        parts.append(f"Đáp án mẫu: {(q.expected_answer if q else None) or '(không có)'}")
    parts.append(f"Câu trả lời cần chấm:\n{row.answer}")
    return [SystemMessage(content=SYSTEM), HumanMessage(content="\n\n".join(parts))]


def applicable(metric: Metric, row: RunRow, q: Question | None) -> bool:
    """Câu nào chấm được độ đo nào: không chấm câu lỗi, câu từ chối / hỏi lại, thiếu dữ liệu."""
    if row.error or row.outcome != "answered" or not row.answer:
        return False
    if metric == "faithfulness":
        return bool(row.context)
    if metric == "answer_correctness":
        return bool(q and q.expected_answer)
    return True


def judge_rows(
    llm: BaseChatModel,
    rows: list[RunRow],
    questions: list[Question],
    *,
    metrics: tuple[Metric, ...] = METRICS,
) -> list[dict]:
    """Mỗi dòng: id, group, và điểm 0–1 cho từng độ đo (None nếu không áp dụng)."""
    by_id = {q.id: q for q in questions}
    out = []
    for row in rows:
        q = by_id.get(row.id)
        scores: dict[str, float | None] = {}
        reasons: dict[str, str] = {}
        for metric in metrics:
            if not applicable(metric, row, q):
                scores[metric] = None
                continue
            result = invoke_structured(llm, JudgeScore, build_messages(metric, row, q))
            scores[metric] = round((result.score - 1) / 4, 3)
            reasons[metric] = result.reason
        out.append({"id": row.id, "group": row.group, "scores": scores, "reasons": reasons})
    return out


def aggregate(
    scored: list[dict], metrics: tuple[Metric, ...] = METRICS
) -> dict[str, dict[str, float | None]]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for item in scored:
        groups[str(item["group"])].append(item)
        groups["all"].append(item)

    def mean(items: list[dict], metric: str) -> float | None:
        values = [i["scores"][metric] for i in items if i["scores"].get(metric) is not None]
        return round(statistics.mean(values), 3) if values else None

    report = {}
    for key in [k for k in sorted(groups) if k != "all"] + ["all"]:
        items = groups[key]
        report[key] = {"n": len(items), **{m: mean(items, m) for m in metrics}}
    return report


def render_markdown(report: dict[str, dict[str, float | None]], config: str) -> str:
    lines = [
        f"### LLM-as-judge · cấu hình `{config}`",
        "",
        "| Nhóm | n | faithfulness | relevancy | correctness |",
        "|---|---|---|---|---|",
    ]
    for key, agg in report.items():
        label = "**Tổng**" if key == "all" else f"{key}. {GROUP_NAMES.get(int(key), '')}"
        vals = [agg.get(m) for m in METRICS]
        lines.append(
            f"| {label} | {agg['n']} | "
            + " | ".join("–" if v is None else f"{v:.3f}" for v in vals)
            + " |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument(
        "--questions", type=Path, default=settings.data_dir / "testset" / "questions.jsonl"
    )
    parser.add_argument("--limit", type=int, default=0, help="chỉ chấm N câu đầu (kiểm judge)")
    parser.add_argument("--out-dir", type=Path, default=Path("docs/results"))
    args = parser.parse_args(argv)

    rows = read_rows(args.run)
    if args.limit:
        rows = rows[: args.limit]
    questions = load_questions(args.questions)
    scored = judge_rows(make_judge(settings), rows, questions)
    report = aggregate(scored)
    config = rows[0].config if rows else args.run.stem
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"{args.run.stem.replace('run-', 'judge-')}.json"
    out.write_text(
        json.dumps({"report": report, "scored": scored}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(render_markdown(report, config))
    print(f"chi tiết -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
