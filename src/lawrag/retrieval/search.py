"""Chạy truy xuất thật trên kho đã đánh chỉ mục: in các chunk tìm được và thời gian từng chặng.

Dùng `Retriever.from_settings()` với BGE-M3 và bge-reranker-v2-m3 thật trên Qdrant ở `QDRANT_URL`,
đúng đường mà tool `search_legal` sẽ gọi. Mô hình nạp một lần rồi chạy lần lượt mọi câu hỏi, nên
thời gian nạp mô hình in riêng, không cộng vào thời gian mỗi câu.

Ba chế độ:
    hybrid      dense + sparse -> RRF -> rerank (mặc định; cấu hình so sánh số 3 của đề cương)
    no-rerank   dense + sparse -> RRF (đo riêng tác dụng của rerank)
    semantic    chỉ dense (cấu hình so sánh số 2)

Cách chạy:
    make search Q="làm thêm giờ vào ban đêm được trả lương thế nào"
    python -m lawrag.retrieval.search "câu hỏi 1" "câu hỏi 2" [--mode no-rerank] [--validity all]
    python -m lawrag.retrieval.search --file cau_hoi.txt      # mỗi dòng một câu hỏi
    make search Q="câu hỏi" ARGS=--full                       # in toàn văn chunk

Mặc định mỗi chunk chỉ in `SNIPPET_CHARS` ký tự đầu kèm độ dài thật của chunk; đoạn in ra ngắn là do
cắt khi hiển thị, không phải chunk ngắn. `--full` in nguyên văn chunk kèm `chunk_id`.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from time import perf_counter
from typing import Literal

from lawrag.config import get_settings
from lawrag.retrieval.filters import RetrievalFilters
from lawrag.retrieval.hit import Hit
from lawrag.retrieval.retriever import Retriever

Mode = Literal["hybrid", "no-rerank", "semantic"]
SNIPPET_CHARS = 160


def citation(hit: Hit) -> str:
    """Số hiệu văn bản kèm vị trí điều khoản, đủ để người đọc tra lại."""
    meta = hit.chunk.metadata
    where = []
    if meta.appendix_label:
        where.append(meta.appendix_label)
    elif meta.article_number:
        unit = "Mục" if meta.unit == "section" else "Điều"
        where.append(f"{unit} {meta.article_number}")
    if meta.clause_number:
        where.append(f"Khoản {meta.clause_number}")
    doc = meta.doc_num or meta.doc_title
    return f"{doc} {', '.join(where)}".strip()


def format_hit(hit: Hit, full: bool = False) -> str:
    """Một dòng tiêu đề kèm độ dài chunk, rồi 160 ký tự đầu (hoặc toàn văn khi `full`)."""
    meta = hit.chunk.metadata
    status = meta.article_eff_effect or meta.eff_effect or "?"
    text = hit.chunk.text
    header = (
        f"{hit.rank:>2}. [{hit.source} {hit.score:.3f}] {citation(hit)} ({status}) "
        f"[{len(text)} ký tự]"
    )
    if full:
        body = "\n".join(f"    {line}" for line in text.splitlines())
        return f"{header}\n    chunk_id: {hit.chunk.chunk_id}\n{body}"
    snippet = " ".join(text.split())[:SNIPPET_CHARS]
    return f"{header}\n    {snippet}"


def run_query(
    retriever: Retriever,
    query: str,
    mode: Mode,
    filters: RetrievalFilters,
    full: bool = False,
) -> str:
    """Một câu hỏi: danh sách chunk và dòng thời gian từng chặng."""
    start = perf_counter()
    if mode == "semantic":
        hits = retriever.semantic_only(query, filters=filters)
        timings = {}
    else:
        hits = retriever.search(query, filters=filters, use_rerank=mode == "hybrid")
        timings = retriever.last_timings
    total = perf_counter() - start
    stages = ", ".join(f"{k} {v:.2f}s" for k, v in timings.items())
    lines = [
        f"\n? {query}",
        f"  {len(hits)} chunk, {total:.2f}s" + (f" ({stages})" if stages else ""),
    ]
    lines += [format_hit(h, full) for h in hits] or ["  (không có chunk nào)"]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("queries", nargs="*", help="câu hỏi; nhiều câu thì mỗi câu một tham số")
    parser.add_argument("--file", type=Path, help="file mỗi dòng một câu hỏi")
    parser.add_argument("--mode", choices=["hybrid", "no-rerank", "semantic"], default="hybrid")
    parser.add_argument(
        "--validity",
        choices=["in_force", "all"],
        default="in_force",
        help="mặc định chỉ lấy điều khoản còn hiệu lực; all cho câu hỏi về hiệu lực theo thời điểm",
    )
    parser.add_argument("--doc-num", action="append", help="chỉ tìm trong văn bản có số hiệu này")
    parser.add_argument(
        "--full", action="store_true", help="in toàn văn chunk kèm chunk_id thay vì 160 ký tự đầu"
    )
    args = parser.parse_args(argv)

    queries = list(args.queries)
    if args.file:
        queries += [
            q.strip() for q in args.file.read_text(encoding="utf-8").splitlines() if q.strip()
        ]
    if not queries:
        parser.error("cần ít nhất một câu hỏi (tham số hoặc --file)")

    print(
        f"nạp {settings.embedding_model} trên {settings.embedding_device}; reranker "
        f"{settings.reranker_model} qua {settings.reranker_backend}…"
    )
    start = perf_counter()
    retriever = Retriever.from_settings(settings)
    print(f"nạp mô hình: {perf_counter() - start:.1f}s | collection {settings.qdrant_collection!r}")
    filters = RetrievalFilters(validity=args.validity, doc_nums=args.doc_num)
    for query in queries:
        print(run_query(retriever, query, args.mode, filters, args.full))
    return 0


if __name__ == "__main__":
    sys.exit(main())
