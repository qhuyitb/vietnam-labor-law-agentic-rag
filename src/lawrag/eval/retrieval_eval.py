"""Đo truy xuất trên bộ kiểm thử: Recall@k, MRR, nDCG@k so với điều/khoản đúng (đề cương 3.5).

Chỉ đo câu có điều khoản đúng (`Question.is_retrieval_case`); câu ngoài phạm vi và câu không có căn
cứ thuộc độ đo từ chối, đo khi có agent. Câu nhóm 3 (hiệu lực) truy xuất không lọc hiệu lực, vì điều
khoản đúng của nó có thể đã hết hiệu lực; các nhóm khác dùng bộ lọc mặc định như lúc chạy thật.

Đơn vị so là **nhãn**, không phải chunk: nhãn "Điều 98" trúng nhiều chunk Khoản của Điều 98 cũng chỉ
tính một lần, ở hạng của chunk trúng đầu tiên; một chunk chỉ được tính cho một nhãn.

    Recall@k  = số nhãn trúng trong k chunk đầu / số nhãn của câu
    MRR       = 1 / hạng chunk trúng đầu tiên (0 nếu không trúng trong danh sách)
    nDCG@k    = DCG nhị phân chia cho DCG khi min(số nhãn, k) chunk đầu đều trúng

Ba cấu hình như `make search`: `semantic` (cấu hình so sánh số 2), `no-rerank`, `hybrid` (dense +
sparse + RRF + rerank, cấu hình số 3). Rerank trên CPU mất khoảng 40 giây mỗi câu.

Cách chạy:
    make eval-retrieval
    python -m lawrag.eval.retrieval_eval --modes semantic,no-rerank,hybrid --split all
    # nhiều file câu hỏi + chia dev/test theo file riêng (id lấy từ file, không theo trường split)
    make eval-retrieval ARGS="--file data/testset/questions.jsonl data/testset/questions_nodes.jsonl \\
        --split test --split-file data/testset/node_split.json"
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from statistics import mean
from time import perf_counter

from lawrag.config import get_settings
from lawrag.eval.testset import (
    CorpusIndex,
    GoldRef,
    Question,
    chunk_matches,
    load_index,
    read_questions,
)
from lawrag.retrieval.filters import RetrievalFilters
from lawrag.retrieval.hit import Hit
from lawrag.retrieval.retriever import Retriever

MODES = ("semantic", "no-rerank", "hybrid")
KS = (1, 3, 5, 8)


@dataclass
class QuestionResult:
    id: str
    group: int
    split: str
    mode: str
    labels: list[str]
    # Hạng (1-based) của chunk trúng đầu tiên với từng nhãn; None là không trúng trong danh sách.
    gold_ranks: list[int | None]
    retrieved: list[str] = field(default_factory=list)
    seconds: float = 0.0

    def recall_at(self, k: int) -> float:
        return sum(1 for r in self.gold_ranks if r is not None and r <= k) / len(self.gold_ranks)

    @property
    def mrr(self) -> float:
        found = [r for r in self.gold_ranks if r is not None]
        return 1.0 / min(found) if found else 0.0

    def ndcg_at(self, k: int) -> float:
        """Chặn trên ở 1: khi một chunk chứa nhiều nhãn (Điều ngắn chứa cả Khoản 1 và Khoản 2), các
        nhãn đó cùng hạng, và danh sách lý tưởng cũng đặt chúng cùng ở hạng 1."""
        dcg = sum(1 / math.log2(r + 1) for r in self.gold_ranks if r is not None and r <= k)
        ideal = sum(1 / math.log2(i + 1) for i in range(1, min(len(self.gold_ranks), k) + 1))
        return min(1.0, dcg / ideal)


def gold_ranks(hits: list[Hit], refs: list[tuple[GoldRef, str]]) -> list[int | None]:
    """Với từng nhãn, hạng của chunk trúng đầu tiên, ưu tiên chunk chưa nhãn nào khác lấy.

    Nhãn ghi Khoản được xếp chunk trước nhãn chỉ ghi Điều: nhãn "Điều 98" trúng mọi chunk của Điều
    98, nếu đi trước nó có thể chiếm mất chunk Khoản 3 mà nhãn "Điều 98 Khoản 3" cần.

    Không còn chunk trống nào khớp thì nhãn được dùng chung chunk đã có nhãn khác lấy. Đó là trường
    hợp một chunk chứa thật nhiều nhãn: Điều ngắn không tách xuống Khoản chứa cả Khoản 1 lẫn Khoản 2,
    nên tìm ra chunk đó là tìm ra cả hai nhãn. Bắt mỗi chunk chỉ trả một nhãn thì câu hai nhãn kiểu
    này không bao giờ vượt Recall 0,5.
    """
    used: set[int] = set()
    ranks: list[int | None] = [None] * len(refs)
    for idx in sorted(range(len(refs)), key=lambda i: refs[i][0].clause is None):
        ref, doc_id = refs[idx]
        matching = [
            i for i, hit in enumerate(hits, start=1) if chunk_matches(hit.chunk, ref, doc_id)
        ]
        rank = next((i for i in matching if i not in used), matching[0] if matching else None)
        if rank is not None:
            used.add(rank)
        ranks[idx] = rank
    return ranks


def run_question(
    retriever: Retriever, q: Question, refs: list[tuple[GoldRef, str]], mode: str
) -> QuestionResult:
    filters = RetrievalFilters(validity="all" if q.group == 3 else "in_force")
    start = perf_counter()
    if mode == "semantic":
        hits = retriever.semantic_only(q.question, filters=filters)
    else:
        hits = retriever.search(q.question, filters=filters, use_rerank=mode == "hybrid")
    return QuestionResult(
        id=q.id,
        group=q.group,
        split=q.split,
        mode=mode,
        labels=[ref.label() for ref, _ in refs],
        gold_ranks=gold_ranks(hits, refs),
        retrieved=[h.chunk_id for h in hits],
        seconds=perf_counter() - start,
    )


def aggregate(results: list[QuestionResult]) -> dict[str, float]:
    row: dict[str, float] = {"n": len(results)}
    for k in KS:
        row[f"recall@{k}"] = mean(r.recall_at(k) for r in results)
    row["mrr"] = mean(r.mrr for r in results)
    row["ndcg@5"] = mean(r.ndcg_at(5) for r in results)
    row["seconds"] = mean(r.seconds for r in results)
    return row


def report(results: list[QuestionResult]) -> dict[str, dict[str, dict[str, float]]]:
    """{cấu hình: {"tất cả" | "dev" | "test" | "nhóm N": độ đo}}."""
    table: dict[str, dict[str, dict[str, float]]] = {}
    for mode in dict.fromkeys(r.mode for r in results):
        rs = [r for r in results if r.mode == mode]
        parts: dict[str, list[QuestionResult]] = defaultdict(list)
        for r in rs:
            parts[r.split].append(r)
            parts[f"nhóm {r.group}"].append(r)
        table[mode] = {"tất cả": aggregate(rs)}
        table[mode].update({p: aggregate(parts[p]) for p in sorted(parts)})
    return table


def format_report(table: dict[str, dict[str, dict[str, float]]]) -> str:
    cols = [f"recall@{k}" for k in KS] + ["mrr", "ndcg@5", "seconds"]
    lines = [f"{'cấu hình':<10} {'phần':<7} {'n':>3} " + " ".join(f"{c:>9}" for c in cols)]
    for mode, rows in table.items():
        for part, row in rows.items():
            values = " ".join(f"{row[c]:>9.3f}" for c in cols)
            lines.append(f"{mode:<10} {part:<7} {int(row['n']):>3} {values}")
    return "\n".join(lines)


def resolve(questions: list[Question], index: CorpusIndex) -> dict[str, list[tuple[GoldRef, str]]]:
    resolved: dict[str, list[tuple[GoldRef, str]]] = {}
    for q in questions:
        refs = []
        for ref in q.gold:
            doc_id, error = index.resolve(ref)
            if error:
                raise SystemExit(f"{q.id}: {error}; chạy make testset")
            refs.append((ref, doc_id))
        resolved[q.id] = refs
    return resolved


def missing_split_ids(split_ids: set[str], questions: list[Question]) -> list[str]:
    """Id có trong file chia nhưng không có trong các file câu hỏi đã đọc (đã sắp xếp)."""
    return sorted(split_ids - {q.id for q in questions})


def duplicate_ids(questions: list[Question]) -> list[str]:
    """Id xuất hiện nhiều lần giữa các file câu hỏi (đã sắp xếp)."""
    return sorted(i for i, n in Counter(q.id for q in questions).items() if n > 1)


def select_questions(
    questions: list[Question],
    *,
    split: str,
    only_variants: bool,
    limit: int = 0,
    split_ids: set[str] | None = None,
) -> list[Question]:
    """Câu cần đo. Việc loại biến thể viết tắt nằm ở `read_questions` (mặc định bỏ, dùng chung cho
    mọi lệnh đo); `only_variants` ở đây chỉ giữ biến thể (đo bước mở rộng viết tắt, deviation #37)
    và cần đọc file với `include_variants=True`. `split_ids` (từ `--split-file`) thay cho trường
    `split` của từng câu: chỉ giữ câu có id trong tập đó."""
    chosen = [q for q in questions if q.is_retrieval_case and q.is_variant == only_variants]
    if split_ids is not None:
        chosen = [q for q in chosen if q.id in split_ids]
    elif split != "all":
        chosen = [q for q in chosen if q.split == split]
    return chosen[:limit] if limit else chosen


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "--file",
        type=Path,
        nargs="+",
        default=[Path("data/testset/questions.jsonl")],
        help="một hoặc nhiều file câu hỏi; id không được trùng giữa các file",
    )
    parser.add_argument("--modes", default="semantic,no-rerank,hybrid")
    parser.add_argument("--split", choices=["dev", "test", "all"], default="all")
    parser.add_argument(
        "--split-file",
        type=Path,
        default=None,
        help="file chia dev/test dạng {dev: [id], test: [id]}; --split lấy id từ file này thay cho "
        "trường split của từng câu",
    )
    parser.add_argument("--limit", type=int, default=0, help="chỉ chạy N câu đầu, để thử")
    parser.add_argument(
        "--chunks", type=Path, default=settings.data_dir / "processed" / "chunks.jsonl"
    )
    parser.add_argument("--out-dir", type=Path, default=Path("docs/results/retrieval"))
    parser.add_argument(
        "--only-variants",
        action="store_true",
        help="chỉ đo câu biến thể viết tắt (mặc định các câu này bị loại)",
    )
    parser.add_argument(
        "--no-abbrev",
        action="store_true",
        help="tắt mở rộng viết tắt, để so với lượt chạy có mở rộng",
    )
    args = parser.parse_args(argv)

    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    if unknown := set(modes) - set(MODES):
        parser.error(f"cấu hình lạ: {sorted(unknown)}")
    loaded = [q for f in args.file for q in read_questions(f, include_variants=args.only_variants)]
    if dup := duplicate_ids(loaded):
        print(f"id trùng giữa các file: {', '.join(dup[:5])}", file=sys.stderr)
        return 1
    split_ids = None
    if args.split_file:
        if args.split == "all":
            parser.error("--split-file cần --split dev hoặc test")
        split_ids = set(json.loads(args.split_file.read_text(encoding="utf-8"))[args.split])
        if missing := missing_split_ids(split_ids, loaded):
            print(
                f"{len(missing)} id trong {args.split_file} không có trong --file: "
                f"{', '.join(missing[:5])}",
                file=sys.stderr,
            )
            return 1
    questions = select_questions(
        loaded,
        split=args.split,
        only_variants=args.only_variants,
        limit=args.limit,
        split_ids=split_ids,
    )
    refs = resolve(questions, load_index(args.chunks))

    print(f"{len(questions)} câu | split {args.split} | cấu hình {', '.join(modes)}")
    retriever = Retriever.from_settings(settings, expand_abbreviations=not args.no_abbrev)
    results = []
    for mode in modes:
        for i, q in enumerate(questions, start=1):
            results.append(run_question(retriever, q, refs[q.id], mode))
            if i % 10 == 0 or i == len(questions):
                print(f"  {mode}: {i}/{len(questions)}", flush=True)

    table = report(results)
    print(format_report(table))
    args.out_dir.mkdir(parents=True, exist_ok=True)
    tags = (
        (f"-{args.split_file.stem}" if args.split_file else "")
        + ("-variants" if args.only_variants else "")
        + ("-noabbrev" if args.no_abbrev else "")
    )
    out = args.out_dir / f"{datetime.now():%Y-%m-%dT%H%M}-{args.split}{tags}.json"
    payload = {
        "files": [str(f) for f in args.file],
        "split_file": str(args.split_file) if args.split_file else None,
        "split": args.split,
        "only_variants": args.only_variants,
        "expand_abbreviations": not args.no_abbrev,
        "settings": {
            k: getattr(settings, k)
            for k in (
                "retrieval_top_k",
                "rrf_k",
                "rerank_keep",
                "embedding_model",
                "reranker_model",
                "reranker_backend",
            )
        },
        "metrics": table,
        "questions": [asdict(r) for r in results],
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
