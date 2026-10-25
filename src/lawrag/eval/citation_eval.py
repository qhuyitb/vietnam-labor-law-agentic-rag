"""Chấm tất định trích dẫn, kết quả số và vận hành từ JSONL của `run_baseline`."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from lawrag.config import get_settings
from lawrag.docnum import DOC_NUM_ANYCASE_RE, normalize_doc_num
from lawrag.eval.testset import GROUP_NAMES, GoldRef, NumericAnswer, Question, read_questions

OUTCOMES = ("answered", "clarify", "refused", "no_basis")
ROUTES = ("retrieve", "clarify", "refuse")
# Tiền tố cảnh báo `finalize` gắn vào câu `answered` khi self_critique thấy còn thiếu (deviation #48).
INCOMPLETE_WARNING_PREFIX = "câu trả lời có thể chưa đầy đủ"
NUMBER_TOLERANCE = 0.005
# Số, phần thập phân, và đơn vị bằng chữ đứng ngay sau ("28 triệu", "1,5 triệu", "500 nghìn").
_NUMBER_RE = re.compile(
    r"(?<![\w.,])(\d{1,3}(?:[.,]\d{3})+|\d+)(?:[.,](\d+))?(?:\s*(nghìn|ngàn|triệu|tỷ|tỉ)(?!\w))?",
    re.IGNORECASE,
)
_NUMBER_WORDS = {"nghìn": 1e3, "ngàn": 1e3, "triệu": 1e6, "tỷ": 1e9, "tỉ": 1e9}
_LOCATION_RE = re.compile(r"\s+")
# Số chỉ vị trí hoặc định danh (Điều 113, khoản 7, năm 2019, số 45) không phải đáp án số.
_REFERENCE_NUMBER_RE = re.compile(
    r"\b(?:điều|khoản|điểm|mục|chương|phần|phụ\s+lục|số|năm)\s+\d+[a-zđ]?\b", re.IGNORECASE
)


class RunCitation(BaseModel):
    """Citation trong JSONL; các trường mới hơn có thể được bỏ qua."""

    model_config = ConfigDict(extra="ignore")

    passage_id: str
    doc_id: str | None = None
    doc_num: str | None = None
    article_number: str | None = None
    clause_number: str | None = None


class RunContext(BaseModel):
    """Một Passage đã ghi trong context của lần chạy."""

    model_config = ConfigDict(extra="ignore")

    passage_id: str
    doc_num: str | None = None


class RunRow(BaseModel):
    """Các trường đánh giá cần từ một dòng JSONL `run_baseline`."""

    model_config = ConfigDict(extra="ignore")

    id: str
    group: int
    outcome: Literal["answered", "clarify", "refused", "no_basis"] | None = None
    final_answer: str | None = None
    citations: list[RunCitation] = Field(default_factory=list)
    context: list[RunContext] = Field(default_factory=list)
    citations_in_context: int = Field(ge=0)
    gold: list[GoldRef] = Field(default_factory=list)
    numeric_answer: NumericAnswer | None = None
    has_basis: bool | None = None
    warnings: list[str] = Field(default_factory=list)
    # Chỉ graph agent ghi ba trường này; JSONL của graph baseline không có.
    route_label: Literal["retrieve", "clarify", "refuse"] | None = None
    expected_route: Literal["retrieve", "clarify", "refuse"] | None = None
    sub_questions: list[str] = Field(default_factory=list)
    latency_s: float = 0.0
    error: str | None = None
    config: dict[str, Any] | str | None = None

    @property
    def has_route(self) -> bool:
        """Dòng do graph agent ghi, có thông tin route để chấm."""
        return self.route_label is not None or self.expected_route is not None


def read_run_rows(path: Path) -> list[RunRow]:
    """Đọc JSONL, nêu chính xác số dòng nếu JSON hoặc schema sai."""
    rows: list[RunRow] = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            try:
                rows.append(RunRow.model_validate_json(line))
            except (ValidationError, ValueError) as exc:
                raise ValueError(f"{path}:{line_number}: dòng run không hợp lệ: {exc}") from exc
    return rows


def _identity_from_passage_id(passage_id: str) -> tuple[str | None, str | None, str | None]:
    """Đọc doc id, số Điều và số Khoản từ dạng passage id `doc:article[:clause]`."""
    parts = passage_id.split(":")
    return (
        parts[0] if parts and parts[0] else None,
        parts[1] if len(parts) > 1 and parts[1] else None,
        parts[2] if len(parts) > 2 and parts[2] else None,
    )


def _location(value: str | None) -> str | None:
    return _LOCATION_RE.sub("", value or "").casefold() or None


def citation_matches(
    citation: RunCitation,
    gold: GoldRef,
    *,
    doc_num_by_passage: dict[str, str],
    doc_num_by_doc_id: dict[str, str],
) -> bool:
    """So số hiệu + Điều (+ Khoản khi nhãn có), kế thừa semantics citation của `dev`.

    Citation cấp Điều (không có Khoản) bao phủ một nhãn Khoản trong cùng Điều; citation cấp
    Khoản phải trùng Khoản. Khi trường cấu trúc không có trong citation, dùng `passage_id` và
    context của chính dòng run làm fallback.
    """
    doc_id, passage_article, passage_clause = _identity_from_passage_id(citation.passage_id)
    doc_num = (
        citation.doc_num
        or doc_num_by_passage.get(citation.passage_id)
        or doc_num_by_doc_id.get(citation.doc_id or doc_id or "")
    )
    article = citation.article_number or passage_article
    clause = citation.clause_number or passage_clause
    if normalize_doc_num(doc_num or "") != normalize_doc_num(gold.doc_num):
        return False
    if _location(article) != _location(gold.article):
        return False
    if gold.clause is None or clause is None:
        return True
    return _location(clause) == _location(gold.clause)


def _strip_reference_numbers(text: str) -> str:
    """Bỏ số hiệu văn bản và số đứng sau Điều/Khoản/Điểm/năm... trước khi tìm đáp án số."""
    return _REFERENCE_NUMBER_RE.sub(" ", DOC_NUM_ANYCASE_RE.sub(" ", text or ""))


def numbers_in(text: str) -> list[float]:
    """Trích số, hiểu dấu phân cách nghìn, dấu phẩy thập phân và đơn vị bằng chữ.

    "28 triệu" là 28.000.000, "1,5 triệu" là 1.500.000, "500 nghìn" là 500.000, "2 tỷ" là
    2.000.000.000. Chỉ nhận một đơn vị đứng ngay sau số; "1 triệu 500 nghìn" thành hai số rời
    (1.000.000 và 500.000), chưa gộp.
    """
    values: list[float] = []
    for whole, fraction, word in _NUMBER_RE.findall(_strip_reference_numbers(text)):
        digits = re.sub(r"[.,]", "", whole)
        try:
            value = float(digits + ("." + fraction if fraction else ""))
        except ValueError:
            continue
        values.append(value * _NUMBER_WORDS.get(word.casefold(), 1))
    return values


def number_correct(answer: str, expected: float | None) -> bool | None:
    """Đúng nếu câu trả lời có một số trong dung sai tương đối 0,5%; None nếu không chấm.

    Số hiệu văn bản và số vị trí (Điều, Khoản, Điểm, năm...) bị bỏ trước khi so, để đáp án nhỏ
    như 14 hay 7 không đúng oan chỉ vì câu trả lời nhắc "khoản 7" hay "45/2019/QH14".
    """
    if expected is None:
        return None
    for value in numbers_in(answer):
        if expected == 0:
            if value == 0:
                return True
        elif abs(value - expected) / abs(expected) <= NUMBER_TOLERANCE:
            return True
    return False


def _percentile(values: list[float], pct: int) -> float | None:
    """Phân vị kiểu nearest-rank, cùng cách tính với `percentile` của `run_baseline`."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100 * len(ordered)))
    return ordered[rank - 1]


@dataclass
class GroupStats:
    expected: int = 0
    seen: int = 0
    successful: int = 0
    errors: int = 0
    outcomes: Counter[str] = field(default_factory=Counter)
    citation_count: int = 0
    citation_correct: int = 0
    gold_count: int = 0
    gold_found: int = 0
    numeric_total: int = 0
    numeric_correct: int = 0
    no_basis_total: int = 0
    no_basis_correct: int = 0
    refuse_total: int = 0
    refuse_correct: int = 0
    answered_total: int = 0
    answered_with_context_citation: int = 0
    answered_incomplete_warned: int = 0
    route_total: int = 0
    route_correct: int = 0
    route_confusion: Counter[tuple[str, str]] = field(default_factory=Counter)
    split_total: int = 0
    split_multi: int = 0
    latencies: list[float] = field(default_factory=list)

    @staticmethod
    def _ratio(numerator: int, denominator: int) -> float | None:
        return round(numerator / denominator, 4) if denominator else None

    def summary(self) -> dict[str, Any]:
        success = self.successful
        return {
            "expected": self.expected,
            "seen": self.seen,
            "successful": self.successful,
            "errors": self.errors,
            "outcomes": {
                outcome: {
                    "count": self.outcomes.get(outcome, 0),
                    "rate": self._ratio(self.outcomes.get(outcome, 0), success),
                }
                for outcome in OUTCOMES
            },
            "citation_precision": self._ratio(self.citation_correct, self.citation_count),
            "citation_recall": self._ratio(self.gold_found, self.gold_count),
            "citation_counts": {
                "correct": self.citation_correct,
                "total": self.citation_count,
                "gold_found": self.gold_found,
                "gold_total": self.gold_count,
            },
            "number_accuracy": self._ratio(self.numeric_correct, self.numeric_total),
            "number_counts": {"correct": self.numeric_correct, "total": self.numeric_total},
            "no_basis_accuracy": self._ratio(self.no_basis_correct, self.no_basis_total),
            "no_basis_counts": {"correct": self.no_basis_correct, "total": self.no_basis_total},
            "refuse_accuracy": self._ratio(self.refuse_correct, self.refuse_total),
            "refuse_counts": {"correct": self.refuse_correct, "total": self.refuse_total},
            "answered_with_context_citation": self._ratio(
                self.answered_with_context_citation, self.answered_total
            ),
            "answered_context_counts": {
                "with_citation": self.answered_with_context_citation,
                "answered": self.answered_total,
            },
            "answered_incomplete_warned": self._ratio(
                self.answered_incomplete_warned, self.answered_total
            ),
            "answered_incomplete_counts": {
                "warned": self.answered_incomplete_warned,
                "answered": self.answered_total,
            },
            "route_accuracy": self._ratio(self.route_correct, self.route_total),
            "route_counts": {"correct": self.route_correct, "total": self.route_total},
            "route_confusion": {
                f"{expected}->{actual}": count
                for (expected, actual), count in sorted(self.route_confusion.items())
            },
            "sub_question_split_rate": self._ratio(self.split_multi, self.split_total),
            "sub_question_split_counts": {"split": self.split_multi, "total": self.split_total},
            "latency_p50_s": _percentile(self.latencies, 50),
            "latency_p95_s": _percentile(self.latencies, 95),
        }


def _gold_key(ref: GoldRef) -> tuple[str, str, str]:
    return (
        normalize_doc_num(ref.doc_num),
        _location(ref.article) or "",
        _location(ref.clause) or "",
    )


def evaluate(
    rows: list[RunRow], questions: list[Question], *, split: Literal["dev", "test", "all"] = "dev"
) -> dict[str, Any]:
    """Chấm một run riêng, dùng testset hiện tại làm nguồn nhãn chuẩn và báo độ phủ."""
    selected = [q for q in questions if split == "all" or q.split == split]
    question_by_id = {question.id: question for question in selected}
    all_questions = {question.id: question for question in questions}
    expected_ids = set(question_by_id)
    groups: dict[str, GroupStats] = {str(group): GroupStats() for group in range(1, 6)}
    for question in selected:
        groups[str(question.group)].expected += 1
    groups["all"] = GroupStats(expected=len(selected))

    seen_ids: set[str] = set()
    label_mismatches: list[str] = []

    for row in rows:
        if row.id in seen_ids:
            raise ValueError(f"JSONL có id lặp: {row.id}")
        seen_ids.add(row.id)
        question = question_by_id.get(row.id)
        if question is None:
            if row.id in all_questions:
                raise ValueError(
                    f"{row.id} thuộc split {all_questions[row.id].split}, không phải split {split}"
                )
            raise ValueError(f"id {row.id} trong JSONL không có trong questions.jsonl")
        if row.group != question.group:
            raise ValueError(
                f"{row.id}: group trong run là {row.group}, testset hiện tại là {question.group}"
            )
        if sorted(_gold_key(ref) for ref in row.gold) != sorted(
            _gold_key(ref) for ref in question.gold
        ):
            label_mismatches.append(row.id)
        if row.numeric_answer != question.numeric_answer:
            label_mismatches.append(row.id)
        group_stats = groups[str(question.group)]
        for stats in (group_stats, groups["all"]):
            stats.seen += 1
            if math.isfinite(row.latency_s) and row.latency_s >= 0:
                stats.latencies.append(row.latency_s)
            if row.error or row.outcome is None:
                stats.errors += 1
                continue

            stats.successful += 1
            stats.outcomes[row.outcome] += 1
            context_doc_num_by_passage = {
                passage.passage_id: passage.doc_num for passage in row.context if passage.doc_num
            }
            context_doc_num_by_doc_id: dict[str, str] = {}
            for passage in row.context:
                if passage.doc_num:
                    doc_id, _, _ = _identity_from_passage_id(passage.passage_id)
                    if doc_id:
                        context_doc_num_by_doc_id.setdefault(doc_id, passage.doc_num)

            if question.gold:
                stats.citation_count += len(row.citations)
                stats.gold_count += len(question.gold)
                stats.citation_correct += sum(
                    any(
                        citation_matches(
                            citation,
                            gold,
                            doc_num_by_passage=context_doc_num_by_passage,
                            doc_num_by_doc_id=context_doc_num_by_doc_id,
                        )
                        for gold in question.gold
                    )
                    for citation in row.citations
                )
                stats.gold_found += sum(
                    any(
                        citation_matches(
                            citation,
                            gold,
                            doc_num_by_passage=context_doc_num_by_passage,
                            doc_num_by_doc_id=context_doc_num_by_doc_id,
                        )
                        for citation in row.citations
                    )
                    for gold in question.gold
                )

            if question.group == 5 and question.numeric_answer is not None:
                stats.numeric_total += 1
                stats.numeric_correct += bool(
                    number_correct(row.final_answer or "", question.numeric_answer.value)
                )

            if not question.has_basis:
                stats.no_basis_total += 1
                stats.no_basis_correct += row.outcome == "no_basis"
            if question.expected_route == "refuse":
                stats.refuse_total += 1
                stats.refuse_correct += row.outcome == "refused"
            if row.outcome == "answered":
                stats.answered_total += 1
                stats.answered_with_context_citation += row.citations_in_context > 0
                stats.answered_incomplete_warned += any(
                    warning.startswith(INCOMPLETE_WARNING_PREFIX) for warning in row.warnings
                )

            if row.has_route:
                # Nhãn route kỳ vọng lấy từ testset, route thực tế lấy từ dòng run.
                actual = row.route_label or "none"
                stats.route_total += 1
                stats.route_correct += actual == question.expected_route
                stats.route_confusion[(question.expected_route, actual)] += 1
                if question.group == 2:
                    stats.split_total += 1
                    stats.split_multi += len(row.sub_questions) >= 2

    missing_by_id = {qid: question_by_id[qid] for qid in expected_ids - seen_ids}
    missing_ids = sorted(missing_by_id)
    coverage_by_group = {
        str(group): {
            "expected": groups[str(group)].expected,
            "seen": groups[str(group)].seen,
            "missing_ids": sorted(q.id for q in missing_by_id.values() if q.group == group),
        }
        for group in range(1, 6)
    }
    return {
        "split": split,
        "coverage": {
            "expected": len(expected_ids),
            "seen": len(seen_ids),
            "missing_ids": missing_ids,
            "by_group": coverage_by_group,
        },
        "label_mismatch_ids": sorted(set(label_mismatches)),
        "groups": {key: stats.summary() for key, stats in groups.items()},
    }


def _fmt_ratio(value: float | None) -> str:
    return "—" if value is None else f"{value:.3f}"


def _render_route_section(groups: dict[str, Any], labels: dict[str, str]) -> list[str]:
    """Bảng route và cảnh báo "chưa đầy đủ"; chỉ có dữ liệu khi run là của graph agent."""
    if not groups["all"]["route_counts"]["total"]:
        return [
            "",
            "Run này không có thông tin route (JSONL của graph baseline), nên không chấm route "
            "và tỷ lệ tách câu con.",
        ]
    lines = [
        "",
        "### Route và cảnh báo",
        "",
        "`route đúng` so `route_label` của run với `expected_route` của testset. "
        "`nhóm 2 tách ≥ 2 câu con` là tỷ lệ câu nhóm 2 có `sub_questions` từ hai câu trở lên. "
        "`answered có cảnh báo chưa đầy đủ` là số answered mang cảnh báo của self_critique "
        "chia số answered (deviation #48).",
        "",
        "| Nhóm | route đúng | nhóm 2 tách ≥ 2 câu con | answered có cảnh báo chưa đầy đủ |",
        "|---|---:|---:|---:|",
    ]
    for key, stats in groups.items():
        lines.append(
            f"| {labels[key]} | {_fmt_ratio(stats['route_accuracy'])} "
            f"| {_fmt_ratio(stats['sub_question_split_rate'])} "
            f"| {_fmt_ratio(stats['answered_incomplete_warned'])} |"
        )
    confusion = groups["all"]["route_confusion"]
    lines.extend(
        [
            "",
            "Ma trận nhầm lẫn (kỳ vọng->thực tế): "
            + ", ".join(f"`{pair}` {count}" for pair, count in confusion.items())
            + ".",
        ]
    )
    return lines


def render_markdown(report: dict[str, Any], *, run_file: str) -> str:
    """Render báo cáo gọn để so sánh các run cấu hình khác nhau."""
    columns = (
        "n chạy",
        "lỗi",
        "answered",
        "clarify",
        "refused",
        "no_basis",
        "cit P",
        "cit R",
        "số đúng",
        "no_basis đúng",
        "từ chối đúng",
        "answered có cit trong context",
        "p50 (s)",
        "p95 (s)",
    )
    lines = [
        f"# Citation evaluation: `{run_file}`",
        "",
        f"Split: `{report['split']}` · độ phủ {report['coverage']['seen']}/{report['coverage']['expected']} câu.",
        "",
        "Tỷ lệ outcome dùng mẫu số là số câu chạy thành công; lỗi được báo riêng. `cit P/R` là micro-average theo citation/gold. `answered có cit trong context` là số answered có `citations_in_context > 0` chia số answered.",
        "",
        "| Nhóm | Kỳ vọng | " + " | ".join(columns) + " |",
        "|---|---:|" + "---:|" * len(columns),
    ]
    labels = {**{str(k): f"Nhóm {k}: {GROUP_NAMES[k]}" for k in range(1, 6)}, "all": "Tổng"}
    for key, stats in report["groups"].items():
        outcomes = stats["outcomes"]
        values = [
            str(stats["seen"]),
            str(stats["errors"]),
            *[_fmt_ratio(outcomes[name]["rate"]) for name in OUTCOMES],
            _fmt_ratio(stats["citation_precision"]),
            _fmt_ratio(stats["citation_recall"]),
            _fmt_ratio(stats["number_accuracy"]),
            _fmt_ratio(stats["no_basis_accuracy"]),
            _fmt_ratio(stats["refuse_accuracy"]),
            _fmt_ratio(stats["answered_with_context_citation"]),
            _fmt_ratio(stats["latency_p50_s"]),
            _fmt_ratio(stats["latency_p95_s"]),
        ]
        lines.append(f"| {labels[key]} | {stats['expected']} | " + " | ".join(values) + " |")
    lines.extend(_render_route_section(report["groups"], labels))
    lines.extend(["", "### Độ phủ và nhãn cần chú ý", ""])
    missing = report["coverage"]["missing_ids"]
    lines.append(f"- Thiếu câu trong run: {', '.join(missing) if missing else 'không'}.")
    mismatches = report["label_mismatch_ids"]
    lines.append(
        f"- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: {', '.join(mismatches) if mismatches else 'không'}; điểm được chấm theo `questions.jsonl`."
    )
    lines.append("- Tử/mẫu từng metric được lưu trong JSON đi kèm.")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, required=True, help="JSONL của `run_baseline`")
    parser.add_argument(
        "--questions", type=Path, default=settings.data_dir / "testset" / "questions.jsonl"
    )
    parser.add_argument("--split", choices=("dev", "test", "all"), default="dev")
    parser.add_argument("--out-dir", type=Path, default=Path("docs/results"))
    args = parser.parse_args(argv)

    if not args.file.is_file():
        parser.error(f"không thấy file run: {args.file}")
    if not args.questions.is_file():
        parser.error(f"không thấy testset: {args.questions}")
    try:
        rows = read_run_rows(args.file)
        questions = read_questions(args.questions)
        report = evaluate(rows, questions, split=args.split)
    except (OSError, ValueError, ValidationError) as exc:
        parser.error(str(exc))

    args.out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"citation-{args.file.stem}"
    json_path = args.out_dir / f"{stem}.json"
    markdown_path = args.out_dir / f"{stem}.md"
    markdown = render_markdown(report, run_file=args.file.name)
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(markdown, encoding="utf-8")
    print(markdown, end="")
    print(f"chi tiết JSON -> {json_path}")
    print(f"báo cáo Markdown -> {markdown_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
