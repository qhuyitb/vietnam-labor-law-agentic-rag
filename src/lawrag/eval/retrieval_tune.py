"""Tinh chỉnh tham số truy xuất trên tập dev: `top_k`, `rrf_k`, có rerank hay không (TODO GĐ 3).

Chạy cả lưới cấu hình trên mọi câu có nhãn, nhưng **chỉ chọn theo dev**: R@5 trên dev cao nhất, hòa
thì xét MRR trên dev. Số trên test của cấu hình được chọn là số báo cáo; số test của các cấu hình
khác chỉ để tham khảo, không dùng để chọn.

    top_k   mỗi nhánh dense/sparse lấy bao nhiêu ứng viên trước RRF   (RETRIEVAL_TOP_K)
    rrf_k   hằng số k trong 1 / (k + hạng) khi gộp hai nhánh            (RRF_K)
    rerank  có chấm lại bằng cross-encoder hay giữ thứ tự RRF            (RERANK_KEEP giữ nguyên)

Rerank là phần tốn GPU, nên điểm được cache theo (mô hình, câu hỏi, văn bản chunk) trong file
`--scores` (mặc định `data/processed/rerank_scores.json`). Một cặp chỉ chấm một lần cho cả lưới; lần
sau chạy lại với `--cache-only` thì không cần reranker. Embedding câu hỏi cũng được nhớ trong tiến
trình, nên mỗi câu chỉ embedding một lần cho mọi cấu hình.

Cách chạy:
    make eval-tune
    RERANKER_BACKEND=tei RERANKER_URL=http://<ip>:<port> make eval-tune
    python -m lawrag.eval.retrieval_tune --top-k 10,20,30,40 --rrf-k 10,30,60,100 --cache-only
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from lawrag.config import Settings, get_settings
from lawrag.eval.retrieval_eval import QuestionResult, aggregate, report, resolve, run_question
from lawrag.eval.testset import GoldRef, Question, load_index, read_questions
from lawrag.retrieval.embedder import Embedder, Embedding
from lawrag.retrieval.rerank import Reranker
from lawrag.retrieval.retriever import Retriever

DEFAULT_TOP_K = (10, 20, 30, 40)
DEFAULT_RRF_K = (10, 30, 60, 100)


@dataclass(frozen=True)
class Config:
    top_k: int
    rrf_k: int
    rerank: bool

    @property
    def name(self) -> str:
        return f"top{self.top_k}-rrf{self.rrf_k}-{'rerank' if self.rerank else 'norerank'}"


def grid(top_ks: list[int], rrf_ks: list[int]) -> list[Config]:
    return [Config(t, r, rr) for rr in (False, True) for t in top_ks for r in rrf_ks]


class CachedEmbedder:
    """Nhớ embedding câu hỏi trong tiến trình: lưới chạy cùng một câu nhiều lần."""

    def __init__(self, inner: Embedder) -> None:
        self._inner = inner
        self._queries: dict[str, Embedding] = {}

    def embed_documents(self, texts: list[str]) -> list[Embedding]:
        return self._inner.embed_documents(texts)

    def embed_query(self, text: str) -> Embedding:
        if text not in self._queries:
            self._queries[text] = self._inner.embed_query(text)
        return self._queries[text]


class MissingScoreError(RuntimeError):
    pass


class ScoreCache:
    """Reranker bọc cache điểm trên đĩa. `inner=None` là chỉ đọc cache, thiếu điểm thì báo lỗi."""

    def __init__(self, path: Path, model: str, inner: Reranker | None) -> None:
        self.path = path
        self._model = model
        self._inner = inner
        self._scores: dict[str, float] = {}
        if path.exists():
            self._scores = json.loads(path.read_text(encoding="utf-8"))
        self.hits = 0
        self.misses = 0

    def _key(self, query: str, text: str) -> str:
        raw = "\0".join((self._model, query, text)).encode("utf-8")
        return hashlib.sha1(raw).hexdigest()

    def score(self, query: str, texts: list[str]) -> list[float]:
        keys = [self._key(query, t) for t in texts]
        missing = [i for i, k in enumerate(keys) if k not in self._scores]
        self.hits += len(texts) - len(missing)
        self.misses += len(missing)
        if missing:
            if self._inner is None:
                raise MissingScoreError(
                    f"thiếu {len(missing)} điểm rerank trong {self.path}; bỏ --cache-only và "
                    "chạy với reranker"
                )
            fresh = self._inner.score(query, [texts[i] for i in missing])
            for i, s in zip(missing, fresh, strict=True):
                self._scores[keys[i]] = s
        return [self._scores[k] for k in keys]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._scores), encoding="utf-8")


def run_config(
    retriever: Retriever,
    config: Config,
    questions: list[Question],
    refs: dict[str, list[tuple[GoldRef, str]]],
) -> list[QuestionResult]:
    retriever.top_k = config.top_k
    retriever.rrf_k = config.rrf_k
    mode = "hybrid" if config.rerank else "no-rerank"
    results = []
    for q in questions:
        result = run_question(retriever, q, refs[q.id], mode)
        result.mode = config.name
        results.append(result)
    return results


def dev_key(results: list[QuestionResult]) -> tuple[float, float]:
    """Khóa chọn cấu hình: (R@5, MRR) trên dev."""
    row = aggregate([r for r in results if r.split == "dev"])
    return row["recall@5"], row["mrr"]


def pick_best(by_config: dict[Config, list[QuestionResult]]) -> Config:
    """Cấu hình có khóa dev cao nhất; hòa hẳn thì lấy cấu hình đứng trước trong lưới."""
    return max(by_config, key=lambda c: dev_key(by_config[c]))


def format_table(by_config: dict[Config, list[QuestionResult]], marks: dict[Config, str]) -> str:
    head = f"{'cấu hình':<24} {'dev R@5':>8} {'dev MRR':>8} {'dev R@8':>8} {'test R@5':>8} {'test MRR':>8}"
    lines = [head]
    for config in sorted(by_config, key=lambda c: dev_key(by_config[c]), reverse=True):
        rs = by_config[config]
        dev = aggregate([r for r in rs if r.split == "dev"])
        test = aggregate([r for r in rs if r.split == "test"])
        lines.append(
            f"{config.name:<24} {dev['recall@5']:>8.3f} {dev['mrr']:>8.3f} {dev['recall@8']:>8.3f} "
            f"{test['recall@5']:>8.3f} {test['mrr']:>8.3f}  {marks.get(config, '')}"
        )
    return "\n".join(lines)


def build_retriever(settings: Settings, reranker: Reranker) -> Retriever:
    """Như `Retriever.from_settings`, nhưng embedder nhớ câu hỏi và reranker là `ScoreCache`."""
    from lawrag.retrieval.embedder import BGEM3Embedder
    from lawrag.retrieval.keyword import SparseSearch
    from lawrag.retrieval.semantic import SemanticSearch
    from lawrag.storage.qdrant import make_client

    client = make_client(settings.qdrant_url, settings.qdrant_timeout_s)
    embedder = CachedEmbedder(
        BGEM3Embedder(
            settings.embedding_model,
            settings.embedding_device,
            max_length=settings.embedding_max_length,
        )
    )
    return Retriever(
        SemanticSearch(client, settings.qdrant_collection, embedder),
        SparseSearch(client, settings.qdrant_collection, embedder),
        reranker,
        keep=settings.rerank_keep,
    )


def _ints(value: str) -> list[int]:
    return [int(v) for v in value.split(",") if v.strip()]


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--file", type=Path, default=Path("data/testset/questions.jsonl"))
    parser.add_argument(
        "--chunks", type=Path, default=settings.data_dir / "processed" / "chunks.jsonl"
    )
    parser.add_argument("--top-k", type=_ints, default=list(DEFAULT_TOP_K))
    parser.add_argument("--rrf-k", type=_ints, default=list(DEFAULT_RRF_K))
    parser.add_argument(
        "--scores",
        type=Path,
        default=settings.data_dir / "processed" / "rerank_scores.json",
        help="file cache điểm rerank",
    )
    parser.add_argument(
        "--cache-only", action="store_true", help="không dựng reranker, chỉ dùng điểm đã cache"
    )
    parser.add_argument("--out-dir", type=Path, default=Path("docs/results/retrieval"))
    args = parser.parse_args(argv)

    questions = [q for q in read_questions(args.file) if q.is_retrieval_case]
    refs = resolve(questions, load_index(args.chunks))
    inner = None
    if not args.cache_only:
        from lawrag.retrieval.rerank import make_reranker

        inner = make_reranker(
            settings.reranker_backend,
            model_name=settings.reranker_model,
            device=settings.embedding_device,
            url=settings.reranker_url,
        )
    scores = ScoreCache(args.scores, settings.reranker_model, inner)
    retriever = build_retriever(settings, scores)

    configs = grid(args.top_k, args.rrf_k)
    n_dev = sum(q.split == "dev" for q in questions)
    print(f"{len(questions)} câu ({n_dev} dev) | {len(configs)} cấu hình")
    by_config: dict[Config, list[QuestionResult]] = {}
    try:
        for i, config in enumerate(configs, start=1):
            by_config[config] = run_config(retriever, config, questions, refs)
            print(
                f"  {i}/{len(configs)} {config.name} | điểm rerank cache {scores.hits}, "
                f"mới {scores.misses}",
                flush=True,
            )
    finally:
        if inner is not None:
            scores.save()  # giữ điểm đã chấm kể cả khi dừng giữa chừng

    best = pick_best(by_config)
    default = Config(settings.retrieval_top_k, settings.rrf_k, True)
    marks = {best: "<- chọn theo dev"}
    if default in by_config:
        marks[default] = marks.get(default, "") + " (mặc định hiện tại)"
    print(format_table(by_config, marks))

    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"{datetime.now():%Y-%m-%dT%H%M}-tune.json"
    kept = {best, default} & set(by_config)
    payload = {
        "file": str(args.file),
        "selection": "max (recall@5, mrr) trên dev",
        "settings": {
            "rerank_keep": settings.rerank_keep,
            "embedding_model": settings.embedding_model,
            "reranker_model": settings.reranker_model,
            "reranker_backend": settings.reranker_backend,
        },
        "grid": {"top_k": args.top_k, "rrf_k": args.rrf_k, "rerank": [False, True]},
        "best": asdict(best),
        "default": asdict(default),
        "metrics": {c.name: report(rs)[c.name] for c, rs in by_config.items()},
        "questions": [asdict(r) for c in kept for r in by_config[c]],
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"chọn {best.name}; wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
