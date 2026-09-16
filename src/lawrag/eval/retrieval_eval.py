"""Đo tầng truy xuất: Recall@k, MRR, nDCG@k so với điều/khoản đúng trong bộ kiểm thử.

Độ đo tất định, không cần LLM, là **bằng chứng chính** của đề cương mục 3.5. Chạy trên `dev` khi
tinh chỉnh và trên `test` một lần để báo cáo. Ba cấu hình so sánh được: `semantic` (chỉ dense),
`sparse` (chỉ từ khóa), `hybrid` (dense + sparse + RRF + rerank), tương ứng ba dòng đầu của bảng
ablation.

Quy tắc khớp: một chunk trúng một `ExpectedRef` khi cùng `doc_id` và cùng số Điều; nếu ref ghi số
Khoản thì chunk Khoản phải đúng Khoản đó, còn chunk cả Điều vẫn tính trúng vì nó chứa Khoản. Nhóm 4
(không có căn cứ) không có ref nên được bỏ qua ở đây, nhóm đó đo bằng `citation_eval.py`. Câu có
`as_of` (nhóm 3) được tìm với bộ lọc theo ngày đó, đúng như Agent làm lúc chạy.

    .venv/bin/python -m lawrag.eval.retrieval_eval --split dev --config hybrid
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from lawrag.config import get_settings
from lawrag.eval.testset import GROUP_NAMES, ExpectedRef, Question, load_questions
from lawrag.retrieval.filters import RetrievalFilters
from lawrag.retrieval.hit import Hit
from lawrag.schemas import Chunk

DEFAULT_KS = (1, 3, 5, 10)
CONFIGS = ("semantic", "sparse", "hybrid")

SearchFn = Callable[..., list[Hit]]


def chunk_matches(chunk: Chunk, ref: ExpectedRef) -> bool:
    meta = chunk.metadata
    if chunk.doc_id != ref.doc_id or meta.article_number != ref.article_number:
        return False
    if ref.clause_number is None or chunk.level == "article":
        return True
    return meta.clause_number == ref.clause_number


def _first_hit_ranks(chunks: list[Chunk], refs: list[ExpectedRef]) -> list[int | None]:
    """Với mỗi ref, hạng (1-based) của chunk đầu tiên trúng nó; None nếu không có trong danh sách."""
    ranks: list[int | None] = []
    for ref in refs:
        rank = next((i for i, c in enumerate(chunks, start=1) if chunk_matches(c, ref)), None)
        ranks.append(rank)
    return ranks


def recall_at_k(chunks: list[Chunk], refs: list[ExpectedRef], k: int) -> float:
    if not refs:
        return 0.0
    ranks = _first_hit_ranks(chunks[:k], refs)
    return sum(1 for r in ranks if r is not None) / len(refs)


def mrr(chunks: list[Chunk], refs: list[ExpectedRef]) -> float:
    """1 / hạng của chunk đầu tiên trúng bất kỳ ref nào."""
    ranks = [r for r in _first_hit_ranks(chunks, refs) if r is not None]
    return 1.0 / min(ranks) if ranks else 0.0


def ndcg_at_k(chunks: list[Chunk], refs: list[ExpectedRef], k: int) -> float:
    """nDCG nhị phân: mỗi vị trí trong top-k đáng 1 nếu trúng một ref chưa được tính."""
    remaining = list(refs)
    dcg = 0.0
    for i, chunk in enumerate(chunks[:k], start=1):
        hit = next((r for r in remaining if chunk_matches(chunk, r)), None)
        if hit is not None:
            remaining.remove(hit)
            dcg += 1.0 / math.log2(i + 1)
    ideal = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(refs), k) + 1))
    return dcg / ideal if ideal else 0.0


@dataclass
class QuestionResult:
    id: str
    group: int
    recall: dict[int, float]
    ndcg: dict[int, float]
    mrr: float
    top_ids: list[str] = field(default_factory=list)


@dataclass
class RetrievalReport:
    config: str
    split: str | None
    ks: tuple[int, ...]
    results: list[QuestionResult]
    skipped: int = 0

    def _mean(self, rows: list[QuestionResult], pick: Callable[[QuestionResult], float]) -> float:
        return sum(pick(r) for r in rows) / len(rows) if rows else 0.0

    def aggregate(self, rows: list[QuestionResult]) -> dict[str, float]:
        out = {f"recall@{k}": self._mean(rows, lambda r, k=k: r.recall[k]) for k in self.ks}
        out.update({f"ndcg@{k}": self._mean(rows, lambda r, k=k: r.ndcg[k]) for k in self.ks})
        out["mrr"] = self._mean(rows, lambda r: r.mrr)
        out["n"] = len(rows)
        return out

    def by_group(self) -> dict[int, dict[str, float]]:
        groups: dict[int, list[QuestionResult]] = defaultdict(list)
        for r in self.results:
            groups[r.group].append(r)
        return {g: self.aggregate(rows) for g, rows in sorted(groups.items())}

    def overall(self) -> dict[str, float]:
        return self.aggregate(self.results)

    def to_dict(self) -> dict:
        return {
            "config": self.config,
            "split": self.split,
            "ks": list(self.ks),
            "overall": self.overall(),
            "by_group": {str(g): v for g, v in self.by_group().items()},
            "skipped": self.skipped,
            "questions": [
                {
                    "id": r.id,
                    "group": r.group,
                    "recall": {str(k): v for k, v in r.recall.items()},
                    "ndcg": {str(k): v for k, v in r.ndcg.items()},
                    "mrr": r.mrr,
                    "top_ids": r.top_ids,
                }
                for r in self.results
            ],
        }


def evaluate(
    search: SearchFn,
    questions: list[Question],
    *,
    config: str = "hybrid",
    split: str | None = None,
    ks: tuple[int, ...] = DEFAULT_KS,
) -> RetrievalReport:
    """Chạy `search` cho từng câu có ref, tính ba độ đo. `search` trả danh sách Hit đã xếp hạng."""
    max_k = max(ks)
    results: list[QuestionResult] = []
    skipped = 0
    for q in questions:
        if split and q.split != split:
            continue
        if not q.expected_refs:
            skipped += 1
            continue
        if q.as_of is not None:
            hits = search(q.question, filters=RetrievalFilters(validity="all", as_of=q.as_of))
        else:
            hits = search(q.question)
        chunks = [h.chunk for h in hits][:max_k]
        results.append(
            QuestionResult(
                id=q.id,
                group=q.group,
                recall={k: recall_at_k(chunks, q.expected_refs, k) for k in ks},
                ndcg={k: ndcg_at_k(chunks, q.expected_refs, k) for k in ks},
                mrr=mrr(chunks, q.expected_refs),
                top_ids=[c.chunk_id for c in chunks],
            )
        )
    return RetrievalReport(config=config, split=split, ks=ks, results=results, skipped=skipped)


def render_markdown(report: RetrievalReport, *, today: date | None = None) -> str:
    today = today or date.today()
    cols = [f"R@{k}" for k in report.ks] + ["MRR"] + [f"nDCG@{k}" for k in report.ks]

    def row(label: str, agg: dict[str, float]) -> str:
        vals = [agg[f"recall@{k}"] for k in report.ks] + [agg["mrr"]]
        vals += [agg[f"ndcg@{k}"] for k in report.ks]
        return f"| {label} | {agg['n']} | " + " | ".join(f"{v:.3f}" for v in vals) + " |"

    lines = [
        f"### Cấu hình `{report.config}` · split `{report.split or 'tất cả'}` · {today.isoformat()}",
        "",
        "| Nhóm | n | " + " | ".join(cols) + " |",
        "|---|---|" + "---|" * len(cols),
    ]
    for g, agg in report.by_group().items():
        lines.append(row(f"{g}. {GROUP_NAMES.get(g, '')}", agg))
    lines.append(row("**Tổng**", report.overall()))
    if report.skipped:
        lines.append(f"\nBỏ qua {report.skipped} câu không có expected_refs (nhóm 4).")
    return "\n".join(lines) + "\n"


def _build_search(config: str) -> SearchFn:
    """Dựng hàm tìm với mô hình thật. Import lười vì cần nhóm phụ thuộc `models`."""
    from lawrag.retrieval.retriever import Retriever

    retriever = Retriever.from_settings(get_settings())
    if config == "semantic":
        return retriever.semantic_only
    if config == "sparse":
        return retriever.sparse_only
    return retriever.search


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "--questions", type=Path, default=settings.data_dir / "testset" / "questions.jsonl"
    )
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--config", choices=CONFIGS, default="hybrid")
    parser.add_argument("--ks", type=int, nargs="+", default=list(DEFAULT_KS))
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("docs/results"),
        help="ghi <config>-<split>.json và in bảng Markdown ra màn hình",
    )
    args = parser.parse_args(argv)

    if not args.questions.exists():
        raise SystemExit(f"không thấy {args.questions}; viết bộ kiểm thử trước")
    questions = load_questions(args.questions)
    report = evaluate(
        _build_search(args.config),
        questions,
        config=args.config,
        split=args.split,
        ks=tuple(args.ks),
    )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"retrieval-{args.config}-{args.split}.json"
    out.write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    print(render_markdown(report))
    print(f"chi tiết từng câu -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
