"""Gộp nhiều danh sách xếp hạng bằng Reciprocal Rank Fusion, khử trùng lặp theo chunk_id.

RRF chỉ nhìn thứ hạng, không nhìn điểm, nên gộp được dense (cosine) với sparse (tích vô hướng)
mà không phải chuẩn hóa hai thang điểm khác nhau. Công thức: điểm của một chunk bằng tổng
1 / (k + rank) trên mọi danh sách nó xuất hiện. `k` lớn làm phẳng chênh lệch giữa các hạng đầu;
60 là giá trị trong bài gốc của Cormack và đồng nghiệp, tinh chỉnh trên tập dev nếu cần.

Một chunk xuất hiện ở cả hai danh sách được cộng điểm hai lần, đó chính là chỗ hybrid thắng
từng nhánh riêng: chunk mà cả ngữ nghĩa lẫn từ khóa đều thấy thì lên đầu.
"""

from __future__ import annotations

from lawrag.retrieval.hit import Hit, ranked


def rrf(ranked_lists: list[list[Hit]], *, k: int = 60) -> list[Hit]:
    """Gộp các danh sách đã xếp hạng (phần tử đầu là tốt nhất). Trả danh sách mới, nguồn `hybrid`."""
    scores: dict[str, float] = {}
    first_seen: dict[str, Hit] = {}
    for hits in ranked_lists:
        for rank, hit in enumerate(hits, start=1):
            cid = hit.chunk_id
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
            first_seen.setdefault(cid, hit)
    merged = [
        Hit(chunk=first_seen[cid].chunk, score=score, source="hybrid")
        for cid, score in sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    return ranked(merged)


def dedupe(hits: list[Hit]) -> list[Hit]:
    """Giữ lần xuất hiện đầu của mỗi chunk_id, giữ nguyên thứ tự."""
    seen: set[str] = set()
    out: list[Hit] = []
    for hit in hits:
        if hit.chunk_id in seen:
            continue
        seen.add(hit.chunk_id)
        out.append(hit)
    return ranked(out)
