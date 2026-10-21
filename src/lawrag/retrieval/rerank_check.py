"""Kiểm reranker TEI cho cùng kết quả với reranker trong tiến trình, trước khi bật `RERANKER_BACKEND=tei`.

Deviation #25 bắt buộc kiểm điều này: hai cài đặt khác nhau của cùng một mô hình có thể lệch nhau
(cách cắt văn bản dài, độ chính xác số học, phiên bản tokenizer) mà không báo lỗi, chỉ làm thứ hạng
âm thầm đổi. Lệnh lấy ứng viên thật sau RRF cho vài câu hỏi, chấm bằng cả hai backend rồi so:

    chênh lệch điểm lớn nhất   phải <= --max-diff (mặc định 0,01 trên thang 0–1)
    thứ tự `keep` chunk đầu     phải trùng nhau

và in thời gian chấm của mỗi backend. Câu hỏi mặc định chỉ để lấy ứng viên, không phải bộ kiểm thử.

Cách chạy:
    make rerank-check
    python -m lawrag.retrieval.rerank_check "câu hỏi 1" "câu hỏi 2" --max-diff 0.02
"""

from __future__ import annotations

import argparse
import sys
from time import perf_counter

from lawrag.config import get_settings
from lawrag.retrieval.rerank import CrossEncoderReranker, Reranker, TEIReranker
from lawrag.retrieval.retriever import Retriever

DEFAULT_QUERIES = [
    "làm thêm giờ vào ban đêm được trả lương thế nào",
    "người lao động nghỉ việc được trợ cấp thôi việc bao nhiêu",
    "lao động nữ được nghỉ thai sản mấy tháng",
]


def order(scores: list[float], keep: int) -> list[int]:
    """Vị trí của `keep` văn bản điểm cao nhất, hòa điểm thì theo vị trí (giống `rerank`)."""
    return sorted(range(len(scores)), key=lambda i: (-scores[i], i))[:keep]


def compare(
    query: str, texts: list[str], local: Reranker, tei: Reranker, keep: int
) -> dict[str, float | bool]:
    start = perf_counter()
    a = local.score(query, texts)
    local_s = perf_counter() - start
    start = perf_counter()
    b = tei.score(query, texts)
    tei_s = perf_counter() - start
    diffs = [abs(x - y) for x, y in zip(a, b, strict=True)]
    return {
        "max_diff": max(diffs, default=0.0),
        "same_order": order(a, keep) == order(b, keep),
        "local_s": local_s,
        "tei_s": tei_s,
    }


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("queries", nargs="*", default=DEFAULT_QUERIES)
    parser.add_argument("--max-diff", type=float, default=0.01)
    args = parser.parse_args(argv)

    retriever = Retriever.from_settings(settings.model_copy(update={"reranker_backend": "tei"}))
    local = CrossEncoderReranker(settings.reranker_model, settings.embedding_device)
    tei = TEIReranker(settings.reranker_url)
    print(f"local: {settings.reranker_model} | tei: {settings.reranker_url}")

    ok = True
    for query in args.queries:
        texts = [h.chunk.embedding_text for h in retriever.candidates(query).hits]
        keep = retriever.keep
        row = compare(query, texts, local, tei, keep)
        ok &= bool(row["same_order"]) and float(row["max_diff"]) <= args.max_diff
        print(
            f"? {query}\n  {len(texts)} ứng viên | chênh lớn nhất {row['max_diff']:.4f} | "
            f"thứ tự {keep} đầu {'trùng' if row['same_order'] else 'KHÁC'} | "
            f"local {row['local_s']:.1f}s, tei {row['tei_s']:.1f}s"
        )
    print("KHỚP: bật được RERANKER_BACKEND=tei" if ok else "KHÔNG KHỚP: chưa bật tei")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
