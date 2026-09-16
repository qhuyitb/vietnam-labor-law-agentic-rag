"""Schema và lệnh quản lý bộ kiểm thử: `data/testset/questions.jsonl`, mỗi dòng một câu hỏi.

Năm nhóm theo đề cương mục 3.5 (xem README của package). Mỗi câu ghi rõ điều/khoản đúng để đo
Recall@k tất định, đáp án mẫu để LLM-as-judge so, giá trị số cho nhóm 5, và `expected_outcome`
để bảng kết quả tách được bốn loại kết quả (answered / clarify / refused / no_basis).

Chia dev/test **phân tầng theo nhóm** và cố định seed, để tỷ lệ mỗi nhóm trong dev bằng trong
test và chia lại vẫn ra đúng bộ đó. Mọi ngưỡng chỉ được tinh chỉnh trên dev.

    .venv/bin/python -m lawrag.eval.testset validate                 # kiểm schema, in số câu theo nhóm
    .venv/bin/python -m lawrag.eval.testset split --dev-ratio 0.25   # gán trường split rồi ghi lại file
"""

from __future__ import annotations

import argparse
import random
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from lawrag.config import get_settings

Group = Literal[1, 2, 3, 4, 5]
Outcome = Literal["answered", "clarify", "refused", "no_basis"]
Split = Literal["dev", "test"]

GROUP_NAMES: dict[int, str] = {
    1: "Tra cứu trực tiếp một điều khoản",
    2: "Nhiều bước: luật → nghị định / thông tư",
    3: "Hiệu lực và thời điểm áp dụng",
    4: "Ngoài phạm vi hoặc không có căn cứ",
    5: "Tính toán theo công thức trong luật",
}


class ExpectedRef(BaseModel):
    """Một điều/khoản đúng. Khớp theo doc_id + số Điều; số Khoản để None nghĩa là cả Điều."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str
    article_number: str
    clause_number: str | None = None

    @property
    def key(self) -> tuple[str, str, str | None]:
        return (self.doc_id, self.article_number, self.clause_number)


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    group: Group
    question: str = Field(min_length=5)
    expected_refs: list[ExpectedRef] = Field(default_factory=list)
    expected_answer: str | None = None
    expected_value: float | None = Field(default=None, description="kết quả số, chỉ nhóm 5")
    expected_outcome: Outcome = "answered"
    as_of: date | None = Field(
        default=None, description="thời điểm áp dụng câu hỏi nêu (nhóm 3); dùng đo provenance@5"
    )
    snapshot_date: date | None = None
    annotator: str | None = None
    split: Split | None = None
    note: str | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Question:
        # Nhóm 4 là câu phải từ chối hoặc không có căn cứ; các nhóm còn lại phải có căn cứ.
        if self.group == 4:
            if self.expected_outcome == "answered":
                raise ValueError(f"{self.id}: nhóm 4 không thể có expected_outcome=answered")
        elif self.expected_outcome == "answered" and not self.expected_refs:
            raise ValueError(f"{self.id}: câu trả lời được phải có ít nhất một expected_ref")
        if self.group == 5 and self.expected_outcome == "answered" and self.expected_value is None:
            raise ValueError(f"{self.id}: nhóm 5 phải có expected_value")
        return self


def load_questions(path: Path) -> list[Question]:
    """Đọc jsonl; dòng lỗi thì dừng ngay và chỉ rõ dòng, vì bộ kiểm thử là dữ liệu do người gán."""
    questions: list[Question] = []
    seen: set[str] = set()
    with path.open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                q = Question.model_validate_json(line)
            except ValueError as exc:
                raise ValueError(f"{path}:{lineno}: {exc}") from None
            if q.id in seen:
                raise ValueError(f"{path}:{lineno}: id trùng {q.id!r}")
            seen.add(q.id)
            questions.append(q)
    return questions


def write_questions(path: Path, questions: Iterable[Question]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8") as fh:
        for q in questions:
            fh.write(q.model_dump_json(exclude_none=True) + "\n")
            n += 1
    return n


def split_questions(
    questions: list[Question], *, dev_ratio: float = 0.25, seed: int = 42
) -> list[Question]:
    """Gán `split` phân tầng theo nhóm. Trả danh sách mới, giữ nguyên thứ tự ban đầu."""
    if not 0 < dev_ratio < 1:
        raise ValueError("dev_ratio phải trong (0, 1)")
    by_group: dict[int, list[str]] = defaultdict(list)
    for q in questions:
        by_group[q.group].append(q.id)

    dev_ids: set[str] = set()
    rng = random.Random(seed)
    for group in sorted(by_group):
        ids = sorted(by_group[group])
        rng.shuffle(ids)
        # Ít nhất một câu dev mỗi nhóm khi nhóm có từ hai câu, để không nhóm nào thiếu dev.
        n_dev = round(len(ids) * dev_ratio)
        if len(ids) >= 2:
            n_dev = max(1, n_dev)
        dev_ids.update(ids[:n_dev])

    return [q.model_copy(update={"split": "dev" if q.id in dev_ids else "test"}) for q in questions]


def summarize(questions: list[Question]) -> str:
    counts: Counter[tuple[int, str]] = Counter((q.group, q.split or "-") for q in questions)
    lines = ["nhóm | dev | test | chưa chia | tổng"]
    for group in range(1, 6):
        dev = counts[(group, "dev")]
        test = counts[(group, "test")]
        none = counts[(group, "-")]
        lines.append(f"{group} | {dev} | {test} | {none} | {dev + test + none}")
    lines.append(
        f"tổng | {sum(1 for q in questions if q.split == 'dev')} | "
        f"{sum(1 for q in questions if q.split == 'test')} | "
        f"{sum(1 for q in questions if q.split is None)} | {len(questions)}"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "command", choices=("validate", "split"), help="validate: kiểm schema; split: chia dev/test"
    )
    parser.add_argument(
        "--questions", type=Path, default=settings.data_dir / "testset" / "questions.jsonl"
    )
    parser.add_argument("--dev-ratio", type=float, default=0.25)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)

    if not args.questions.exists():
        raise SystemExit(f"không thấy {args.questions}")
    questions = load_questions(args.questions)
    if args.command == "split":
        questions = split_questions(questions, dev_ratio=args.dev_ratio, seed=args.seed)
        write_questions(args.questions, questions)
    print(summarize(questions))
    return 0


if __name__ == "__main__":
    sys.exit(main())
