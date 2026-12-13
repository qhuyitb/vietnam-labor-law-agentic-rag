"""Chấm tất định trích dẫn, kết quả số và vận hành từ JSONL của `run_baseline`."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from lawrag.config import get_settings
from lawrag.docnum import normalize_doc_num
from lawrag.eval.testset import GROUP_NAMES, GoldRef, NumericAnswer, Question, read_questions
from lawrag.numbers import numbers_in, numbers_with_unit

OUTCOMES = ("answered", "clarify", "refused", "no_basis")
ROUTES = ("retrieve", "clarify", "refuse")
# Tiền tố cảnh báo `finalize` gắn vào câu `answered` khi self_critique thấy còn thiếu (deviation #48).
INCOMPLETE_WARNING_PREFIX = "câu trả lời có thể chưa đầy đủ"
NUMBER_TOLERANCE = 0.005
_LOCATION_RE = re.compile(r"\s+")
# Số kèm từ đứng ngay sau ("8 tháng", "40.000 đồng", "30%"), để nhận số chép lại từ câu hỏi
_NUMBER_PHRASE_RE = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)*)\s*(%|[^\W\d_]+)")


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
    # Vết của node CRAG và Self-RAG (chỉ graph agent): mỗi vòng truy xuất một mục grade_log có
    # `retrieval_eval`; `critique_rounds` là số lần self_critique gửi về generate sinh lại
    grade_log: list[dict[str, Any]] = Field(default_factory=list)
    critique: dict[str, Any] | None = None
    critique_rounds: int = 0
    latency_s: float = 0.0
    error: str | None = None
    config: dict[str, Any] | str | None = None
    # Chỉ có ở run `--hitl`: có hỏi lại không, ở bước nào, câu hỏi lại, câu đã trả lời
    hitl: dict[str, Any] | None = None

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


def context_doc_nums(row: RunRow) -> tuple[dict[str, str], dict[str, str]]:
    """Số hiệu theo passage id và theo doc id, lấy từ context của chính dòng run."""
    by_passage = {p.passage_id: p.doc_num for p in row.context if p.doc_num}
    by_doc_id: dict[str, str] = {}
    for passage in row.context:
        if passage.doc_num:
            doc_id, _, _ = _identity_from_passage_id(passage.passage_id)
            if doc_id:
                by_doc_id.setdefault(doc_id, passage.doc_num)
    return by_passage, by_doc_id


def gold_found(row: RunRow, question: Question) -> int:
    """Số nhãn gold của câu có ít nhất một trích dẫn của run khớp (dùng chung với `compare_runs`)."""
    by_passage, by_doc_id = context_doc_nums(row)
    return sum(
        any(
            citation_matches(
                citation, gold, doc_num_by_passage=by_passage, doc_num_by_doc_id=by_doc_id
            )
            for citation in row.citations
        )
        for gold in question.gold
    )


def _echo_key(match: re.Match[str]) -> tuple[str, str]:
    return match.group(1), match.group(2).casefold()


def strip_question_numbers(answer: str, question: str) -> str:
    """Bỏ khỏi câu trả lời các cụm "số + từ ngay sau" đã có trong câu hỏi ("8 tháng", "40.000 đồng").

    So theo cả từ đi sau nên "8 ngày" vẫn giữ khi câu hỏi chỉ có "8 tháng".
    """
    echoed = {
        _echo_key(m) for m in _NUMBER_PHRASE_RE.finditer(unicodedata.normalize("NFC", question))
    }
    if not echoed:
        return answer
    return _NUMBER_PHRASE_RE.sub(
        lambda m: " " if _echo_key(m) in echoed else m.group(0),
        unicodedata.normalize("NFC", answer),
    )


def _close(value: float, expected: float) -> bool:
    if expected == 0:
        return value == 0
    return abs(value - expected) / abs(expected) <= NUMBER_TOLERANCE


def number_correct(
    answer: str, expected: float | None, *, question: str = "", unit: str = ""
) -> bool | None:
    """Đúng nếu câu trả lời có một số trong dung sai tương đối 0,5%; None nếu không chấm.

    Số hiệu văn bản và số vị trí (Điều, Khoản, Điểm, năm...) bị bỏ trước khi so, để đáp án nhỏ
    như 14 hay 7 không đúng oan chỉ vì câu trả lời nhắc "khoản 7" hay "45/2019/QH14". Có
    `question` thì bỏ thêm số chép lại từ câu hỏi: buổi 18/11, q5-17 trả lời "chưa tính được"
    mà vẫn đúng oan vì nhắc lại "8 tháng" trùng đáp án 8 ngày. Có `unit` (đơn vị của
    `numeric_answer`) thì chỉ nhận số có đơn vị đó đứng ngay sau (deviation #98): số trung gian
    "2 x 6.000.000 = 12.000.000 đồng" và "12 tháng" khi đáp án là 12 ngày không còn đúng oan.
    """
    if expected is None:
        return None
    if question:
        answer = strip_question_numbers(answer, question)
    values = numbers_with_unit(answer, unit) if unit else numbers_in(answer)
    return any(_close(value, expected) for value in values)


def number_needs_review(answer: str, unit: str, *, question: str = "") -> bool:
    """Câu trả lời nêu từ hai giá trị khác nhau cùng đơn vị đáp án: chỉ gắn cờ để xem tay, không
    chấm sai, vì có thể là bước trung gian ("lương 6.000.000 đồng ... được 12.000.000 đồng")."""
    if question:
        answer = strip_question_numbers(answer, question)
    distinct: list[float] = []
    for value in numbers_with_unit(answer, unit):
        if not any(_close(value, seen) for seen in distinct):
            distinct.append(value)
    return len(distinct) >= 2


def number_review_needed(row: RunRow, question: Question) -> bool:
    """Câu nhóm 5 đã trả lời, được chấm số đúng nhưng nêu từ hai giá trị cùng đơn vị: cần xem tay
    xem kết luận có đúng là đáp án không."""
    expected = question.numeric_answer
    if row.error or row.outcome != "answered" or question.group != 5 or expected is None:
        return False
    answer = row.final_answer or ""
    return bool(
        number_correct(answer, expected.value, question=question.question, unit=expected.unit)
    ) and number_needs_review(answer, expected.unit, question=question.question)


def detail_matches(clarify_question: str, missing_detail: list[str]) -> bool:
    """Câu hỏi lại nhắm đúng chi tiết còn thiếu: chứa ít nhất một từ khóa của nhãn (so tất định,
    chuẩn hóa NFC, không phân biệt hoa thường)."""
    text = _norm(clarify_question)
    return any(_norm(k) in text for k in missing_detail if k.strip())


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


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
    # Trả lời có chọn lọc: loại câu (có căn cứ / không căn cứ / ngoài phạm vi) × outcome
    kind_outcome: Counter[tuple[str, str]] = field(default_factory=Counter)
    answerable_total: int = 0
    answerable_answered: int = 0
    answerable_answered_hit: int = 0
    unanswerable_answered: int = 0
    unanswerable_safe: int = 0
    # Bộ câu hỏi lại (HITL): hỏi lại đúng lúc, đúng chi tiết thiếu, trả lời đúng sau khi bổ sung
    hitl_total: int = 0
    hitl_asked: int = 0
    hitl_detail_match: int = 0
    hitl_answered: int = 0
    hitl_answered_hit: int = 0
    hitl_stage: Counter[str] = field(default_factory=Counter)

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
            # Câu có căn cứ: độ phủ, đúng trên câu đã trả lời, từ chối thừa. Câu không có căn cứ
            # (truy xuất, has_basis=false): bịa (trả lời), không trả lời an toàn (no_basis, hỏi lại).
            "selective": {
                "answerable": self.answerable_total,
                "coverage": self._ratio(self.answerable_answered, self.answerable_total),
                "selective_accuracy": self._ratio(
                    self.answerable_answered_hit, self.answerable_answered
                ),
                "over_abstention": self._ratio(
                    self.answerable_total - self.answerable_answered, self.answerable_total
                ),
                "answered": self.answerable_answered,
                "answered_hit": self.answerable_answered_hit,
                "unanswerable": self.no_basis_total,
                "hallucination_rate": self._ratio(self.unanswerable_answered, self.no_basis_total),
                "safe_abstention_rate": self._ratio(self.unanswerable_safe, self.no_basis_total),
                "hallucinated": self.unanswerable_answered,
                "safe_abstained": self.unanswerable_safe,
                "matrix": {
                    f"{kind}->{outcome}": count
                    for (kind, outcome), count in sorted(self.kind_outcome.items())
                },
            },
            "hitl": {
                "total": self.hitl_total,
                "asked_rate": self._ratio(self.hitl_asked, self.hitl_total),
                "detail_match_rate": self._ratio(self.hitl_detail_match, self.hitl_asked),
                "answered_after_rate": self._ratio(self.hitl_answered, self.hitl_total),
                "correct_after_rate": self._ratio(self.hitl_answered_hit, self.hitl_total),
                "asked": self.hitl_asked,
                "detail_match": self.hitl_detail_match,
                "answered_after": self.hitl_answered,
                "correct_after": self.hitl_answered_hit,
                "stage": dict(sorted(self.hitl_stage.items())),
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
    number_review: list[str] = []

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
        if number_review_needed(row, question):
            number_review.append(row.id)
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
            context_doc_num_by_passage, context_doc_num_by_doc_id = context_doc_nums(row)

            row_gold_found = 0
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
                row_gold_found = gold_found(row, question)
                stats.gold_found += row_gold_found

            if question.group == 5 and question.numeric_answer is not None:
                stats.numeric_total += 1
                # Chỉ câu đã trả lời: `no_basis` giữ bản nháp trong `final_answer`, con số trong đó
                # không phải câu trả lời của hệ thống
                stats.numeric_correct += row.outcome == "answered" and bool(
                    number_correct(
                        row.final_answer or "",
                        question.numeric_answer.value,
                        question=question.question,
                        unit=question.numeric_answer.unit,
                    )
                )

            if question.expected_route == "clarify":
                info = row.hitl or {}
                asked = bool(info.get("asked"))
                stats.hitl_total += 1
                stats.hitl_asked += asked
                stats.hitl_stage[str(info.get("stage") or "không hỏi lại")] += 1
                stats.hitl_detail_match += asked and detail_matches(
                    str(info.get("question") or ""), question.missing_detail
                )
                if row.outcome == "answered":
                    stats.hitl_answered += 1
                    stats.hitl_answered_hit += row_gold_found > 0
            if question.expected_route == "refuse":
                kind = "out_of_scope"
            elif not question.has_basis:
                kind = "unanswerable"
            else:
                kind = "answerable"
            stats.kind_outcome[(kind, row.outcome)] += 1
            if kind == "answerable":
                stats.answerable_total += 1
                if row.outcome == "answered":
                    stats.answerable_answered += 1
                    stats.answerable_answered_hit += row_gold_found > 0
            if not question.has_basis:
                stats.no_basis_total += 1
                stats.no_basis_correct += row.outcome == "no_basis"
                stats.unanswerable_answered += row.outcome == "answered"
                stats.unanswerable_safe += row.outcome in ("no_basis", "clarify")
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
        "number_review_ids": sorted(number_review),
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


def _render_hitl_section(groups: dict[str, Any], labels: dict[str, str]) -> list[str]:
    """Bảng bộ câu hỏi lại; rỗng nếu run không có câu route kỳ vọng hỏi lại."""
    if not groups["all"]["hitl"]["total"]:
        return []
    lines = [
        "",
        "### Hỏi lại (HITL)",
        "",
        "Trên câu route kỳ vọng hỏi lại: `hỏi lại` là tỷ lệ câu hệ thống có hỏi lại; `đúng chi tiết` là "
        "tỷ lệ câu hỏi lại chứa ít nhất một từ khóa của `chi_tiet_thieu` (trên số câu có hỏi lại); "
        "`trả lời sau bổ sung` và `đúng sau bổ sung` là tỷ lệ câu cuối cùng trả lời, và trả lời có trích "
        "dẫn trúng nhãn, trên số câu.",
        "",
        "| Nhóm | câu | hỏi lại | đúng chi tiết | trả lời sau bổ sung | đúng sau bổ sung |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for key, stats in groups.items():
        h = stats["hitl"]
        if not h["total"]:
            continue
        lines.append(
            f"| {labels[key]} | {h['total']} | {_fmt_ratio(h['asked_rate'])} "
            f"| {_fmt_ratio(h['detail_match_rate'])} | {_fmt_ratio(h['answered_after_rate'])} "
            f"| {_fmt_ratio(h['correct_after_rate'])} |"
        )
    stage = groups["all"]["hitl"]["stage"]
    lines.extend(["", "Bước hỏi lại: " + ", ".join(f"`{k}` {v}" for k, v in stage.items()) + "."])
    return lines


def _render_selective_section(groups: dict[str, Any], labels: dict[str, str]) -> list[str]:
    """Bảng trả lời có chọn lọc: "không trả lời" đúng hay sai tùy câu có căn cứ hay không."""
    lines = [
        "",
        "### Trả lời có chọn lọc",
        "",
        "Câu có căn cứ: `độ phủ` là số câu trả lời chia số câu; `đúng/đã trả lời` là số câu trả lời có "
        "ít nhất một trích dẫn trúng nhãn chia số câu đã trả lời; `từ chối thừa` là hỏi lại, không đủ "
        "căn cứ hay từ chối ở câu có căn cứ. Câu không có căn cứ (truy xuất, `has_basis=false`): `bịa` "
        "là trả lời; `không trả lời an toàn` là `no_basis` hoặc hỏi lại. Câu ngoài phạm vi chấm ở cột "
        "`từ chối đúng` của bảng trên.",
        "",
        "| Nhóm | câu có căn cứ | độ phủ | đúng/đã trả lời | từ chối thừa | câu không căn cứ "
        "| bịa | không trả lời an toàn |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key, stats in groups.items():
        sel = stats["selective"]
        lines.append(
            f"| {labels[key]} | {sel['answerable']} | {_fmt_ratio(sel['coverage'])} "
            f"| {_fmt_ratio(sel['selective_accuracy'])} | {_fmt_ratio(sel['over_abstention'])} "
            f"| {sel['unanswerable']} | {_fmt_ratio(sel['hallucination_rate'])} "
            f"| {_fmt_ratio(sel['safe_abstention_rate'])} |"
        )
    matrix = groups["all"]["selective"]["matrix"]
    lines.extend(
        [
            "",
            "Loại câu × outcome: "
            + ", ".join(f"`{pair}` {count}" for pair, count in matrix.items())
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
    lines.extend(_render_selective_section(report["groups"], labels))
    lines.extend(_render_hitl_section(report["groups"], labels))
    lines.extend(_render_route_section(report["groups"], labels))
    lines.extend(["", "### Độ phủ và nhãn cần chú ý", ""])
    missing = report["coverage"]["missing_ids"]
    lines.append(f"- Thiếu câu trong run: {', '.join(missing) if missing else 'không'}.")
    mismatches = report["label_mismatch_ids"]
    lines.append(
        f"- Nhãn `gold`/`numeric_answer` trong dòng run khác testset hiện tại: {', '.join(mismatches) if mismatches else 'không'}; điểm được chấm theo `questions.jsonl`."
    )
    review = report["number_review_ids"]
    lines.append(
        f"- Số đúng nhưng câu trả lời nêu từ hai giá trị cùng đơn vị đáp án, cần xem tay: {', '.join(review) if review else 'không'}."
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
