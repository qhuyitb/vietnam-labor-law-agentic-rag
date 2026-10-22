"""Tìm theo từ khóa: vector sparse của BGE-M3 trên Qdrant, cộng khớp chính xác số hiệu và số Điều.

Đề cương gọi nhánh này là "BM25 / sparse". Chọn sparse của BGE-M3 vì nó nằm sẵn trong cùng
collection với dense (xem `storage/qdrant.py`), không phải dựng thêm chỉ mục BM25 riêng, và trọng
số từ vựng của BGE-M3 đã là dạng "mỗi token một trọng số" như BM25.

Phần khớp chính xác là thứ tìm ngữ nghĩa hay trượt: người dùng gõ "Nghị định 145/2020/NĐ-CP" hay
"Điều 98" thì kết quả phải chứa đúng văn bản, đúng Điều đó. Số hiệu đọc được từ câu hỏi trở
thành điều kiện lọc cứng; số Điều đọc được thì đẩy chunk khớp lên đầu chứ không lọc, vì câu hỏi
có thể nhắc Điều 98 để hỏi về Điều liên quan.

Chỉ nhận số hiệu đầy đủ dạng `số/năm/ký hiệu`. Dạng thiếu ký hiệu ("Nghị định 145/2020") không
đủ để khớp cứng, để tool `get_document` phân giải bằng bảng tra.

Lọc cứng theo số hiệu có hai lưới an toàn: tool truyền sẵn `filters.doc_nums` thì giữ của tool, không
thay bằng số hiệu đọc từ câu hỏi; lọc theo số hiệu mà không ra chunk nào (văn bản chưa nạp, hoặc số
hiệu trong nguồn viết lệch như "73/2008/TT- BTC") thì tìm lại không lọc số hiệu, để nhánh sparse không
bao giờ tệ hơn khi không đọc số hiệu.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from qdrant_client import QdrantClient, models

from lawrag.retrieval.embedder import Embedder
from lawrag.retrieval.filters import RetrievalFilters, to_qdrant
from lawrag.retrieval.hit import Hit, ranked
from lawrag.storage.qdrant import SPARSE_VECTOR, payload_to_chunk

# 45/2019/QH14, 145/2020/NĐ-CP, 34/2012/QĐ-TTg, 34/2005/TTLT/BLĐTBXH-BTC-BKHĐT. Mỗi đoạn ký hiệu bắt
# đầu bằng chữ hoa, sau đó có thể có chữ thường (TTg) và số (QH14); các đoạn nối bằng "-", "/" hoặc
# gạch ngang dài "–", có thể chứa "&" (BNN&PTNT). Nhận cả "Ð" (U+00D0) mà nguồn hay dùng thay "Đ".
_SYMBOL = r"[A-ZĐÐ][A-Za-zĐđÐ0-9&]*"
DOC_NUM_RE = re.compile(rf"(?<![\w/])(\d{{1,4}}/\d{{4}}/{_SYMBOL}(?:[-/–]{_SYMBOL})*)(?![\w-])")
ARTICLE_RE = re.compile(r"[Đđ]iều\s+(\d{1,4}[a-z]?)\b")
CLAUSE_RE = re.compile(r"[Kk]hoản\s+(\d{1,3})\b")


@dataclass(frozen=True)
class QueryReferences:
    doc_nums: list[str] = field(default_factory=list)
    articles: list[str] = field(default_factory=list)
    clauses: list[str] = field(default_factory=list)


def parse_references(query: str) -> QueryReferences:
    """Số hiệu, số Điều, số Khoản người dùng nhắc trong câu hỏi, giữ thứ tự xuất hiện, bỏ trùng."""

    def uniq(values: list[str]) -> list[str]:
        return list(dict.fromkeys(values))

    return QueryReferences(
        doc_nums=uniq(DOC_NUM_RE.findall(query)),
        articles=uniq(ARTICLE_RE.findall(query)),
        clauses=uniq(CLAUSE_RE.findall(query)),
    )


class SparseSearch:
    def __init__(self, client: QdrantClient, collection: str, embedder: Embedder):
        self._client = client
        self._collection = collection
        self._embedder = embedder

    def search(
        self, query: str, *, filters: RetrievalFilters | None = None, top_k: int = 20
    ) -> list[Hit]:
        embedding = self._embedder.embed_query(query)
        if not embedding.sparse_indices:
            return []
        response = self._client.query_points(
            collection_name=self._collection,
            query=models.SparseVector(
                indices=embedding.sparse_indices, values=embedding.sparse_values
            ),
            using=SPARSE_VECTOR,
            query_filter=to_qdrant(filters) if filters else None,
            limit=top_k,
            with_payload=True,
        )
        hits = [
            Hit(chunk=payload_to_chunk(point.payload or {}), score=point.score, source="sparse")
            for point in response.points
        ]
        return ranked(hits)


@dataclass(frozen=True)
class KeywordResult:
    """Kết quả sparse search kèm số hiệu được hỏi đích danh nhưng bị bộ lọc hiệu lực ẩn đi.

    `hits` vẫn giữ nguyên bộ lọc, chunk đã chết không lọt vào ngữ cảnh. `hidden_doc_nums` chỉ là
    tín hiệu để tool và Agent nói được "văn bản X có trong kho nhưng đã hết hiệu lực hoặc bị thay
    thế", thay vì im lặng trả văn bản khác.
    """

    hits: list[Hit]
    hidden_doc_nums: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class HybridResult:
    """Ứng viên sau RRF, truy vấn đã chuẩn hóa và số hiệu bị lọc hiệu lực."""

    hits: list[Hit]
    expanded_query: str
    hidden_doc_nums: list[str] = field(default_factory=list)


def keyword_lookup(
    sparse: SparseSearch,
    query: str,
    *,
    filters: RetrievalFilters | None = None,
    top_k: int = 20,
) -> KeywordResult:
    """Sparse search có nhận biết số hiệu và số Điều trong câu hỏi, kèm số hiệu bị lọc vì hiệu lực."""
    refs = parse_references(query)
    base = filters or RetrievalFilters()
    hits: list[Hit] = []
    if refs.doc_nums and not base.doc_nums:
        narrowed = base.model_copy(update={"doc_nums": refs.doc_nums})
        hits = sparse.search(query, filters=narrowed, top_k=top_k)
    hidden = _hidden_by_validity(sparse, query, refs.doc_nums, hits, base)
    if not hits:
        hits = sparse.search(query, filters=base, top_k=top_k)
    if refs.articles:
        wanted = set(refs.articles)
        exact = [h for h in hits if h.chunk.metadata.article_number in wanted]
        rest = [h for h in hits if h.chunk.metadata.article_number not in wanted]
        hits = ranked(exact + rest)
    return KeywordResult(hits=hits, hidden_doc_nums=hidden)


def keyword_search(
    sparse: SparseSearch,
    query: str,
    *,
    filters: RetrievalFilters | None = None,
    top_k: int = 20,
) -> list[Hit]:
    """Như `keyword_lookup` nhưng chỉ trả danh sách hit."""
    return keyword_lookup(sparse, query, filters=filters, top_k=top_k).hits


def _hidden_by_validity(
    sparse: SparseSearch,
    query: str,
    doc_nums: list[str],
    hits: list[Hit],
    base: RetrievalFilters,
) -> list[str]:
    """Số hiệu được hỏi mà kết quả không có, nhưng tìm với `validity="all"` thì có.

    Chỉ thăm dò khi người gọi đang lọc hiệu lực và không tự đặt `doc_nums`; mỗi số hiệu thiếu tốn
    một lượt sparse search, nên chỉ chạy khi câu hỏi nêu số hiệu mà kết quả không có văn bản đó.
    """
    if base.validity == "all" or base.doc_nums:
        return []
    found = {h.chunk.metadata.doc_num for h in hits}
    probe = base.model_copy(update={"validity": "all"})
    hidden: list[str] = []
    for doc_num in doc_nums:
        if doc_num in found:
            continue
        only = probe.model_copy(update={"doc_nums": [doc_num]})
        if sparse.search(query, filters=only, top_k=1):
            hidden.append(doc_num)
    return hidden
