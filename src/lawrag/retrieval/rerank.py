"""Rerank bằng cross-encoder, giữ 5–8 chunk, trả kèm điểm để node `grade_context` dùng.

Cross-encoder đọc cặp (câu hỏi, chunk) cùng lúc nên chính xác hơn so sánh hai vector rời, nhưng
đắt, vì thế chỉ chạy trên vài chục ứng viên sau RRF. Điểm trả về là sigmoid của logit, nằm trong
(0, 1): sentence-transformers áp sigmoid cho cross-encoder một nhãn, TEI cũng vậy khi không xin
`raw_scores`. Ngưỡng "điểm cao thì bỏ qua bước chấm bằng LLM" của `grade_context` phải được tinh
chỉnh trên tập dev với đúng mô hình reranker này, đổi mô hình là phải chỉnh lại ngưỡng.

Ba backend cùng một Protocol `Reranker`, chọn bằng `RERANKER_BACKEND`:

    local   sentence-transformers trong tiến trình (mặc định)
    tei     service Text Embeddings Inference, gọi qua HTTP; dành cho GPU, vì bản CPU của TEI hết
            RAM với mô hình này trên máy 15 GB (deviation #30)
    vllm    `vllm serve BAAI/bge-reranker-v2-m3 --task score` chạy cùng card với vLLM của LLM, gọi
            endpoint `/rerank` (định dạng Cohere, khác TEI); để khỏi thuê máy thứ hai

Trước khi bật `tei` hoặc `vllm` phải chạy `make rerank-check`: cùng ứng viên, điểm của hai backend
phải khớp và thứ tự sau rerank phải trùng. Riêng `vllm` còn phải kiểm thang điểm: vLLM áp sigmoid cho
cross-encoder một nhãn nên điểm nằm trong (0, 1) như TEI `raw_scores=false`; nếu không phải thì
ngưỡng `grade_skip_high`/`grade_skip_low` sai theo.

Văn bản đưa vào rerank là `embedding_text` (chuỗi ngữ cảnh + nguyên văn), không phải `text`
trần, để mô hình biết chunk thuộc văn bản nào. Tiêu đề máy sinh, nếu có, cũng nằm trong đó; đây
là bước truy xuất nên được phép, khác với trích dẫn.
"""

from __future__ import annotations

from typing import Protocol

import httpx

from lawrag.retrieval.hit import Hit, ranked


class Reranker(Protocol):
    def score(self, query: str, texts: list[str]) -> list[float]: ...


# Số lần gọi lại thêm khi service đóng kết nối giữa hai request. `httpx.Client` giữ kết nối để dùng
# lại; service đóng kết nối nhàn rỗi thì lần gọi kế tiếp trượt với RemoteProtocolError dù service
# vẫn khỏe. Buổi GPU 26/10: lượt cơ sở `--verify` lỗi 4 đến 6 câu trên 47 vì lý do này, log của
# reranker không có dòng lỗi nào.
CONNECTION_RETRIES = 2


def post_with_retry(client: httpx.Client, path: str, body: dict) -> httpx.Response:
    """POST, gọi lại khi mất kết nối; lỗi HTTP (4xx, 5xx) không gọi lại, để `raise_for_status` báo."""
    for attempt in range(CONNECTION_RETRIES + 1):
        try:
            return client.post(path, json=body)
        except (httpx.RemoteProtocolError, httpx.ConnectError):
            if attempt == CONNECTION_RETRIES:
                raise
    raise AssertionError("không tới được")  # pragma: no cover


class CrossEncoderReranker:
    """bge-reranker-v2-m3 qua sentence-transformers. Import lười, xem `embedder.py`.

    Cặp được xếp theo độ dài rồi chấm theo lô nhỏ, sau đó trả điểm về đúng vị trí ban đầu. Trong
    một lô, mọi cặp bị đệm tới độ dài cặp dài nhất; gửi cả 29 ứng viên trong một lô thì một chunk
    1.200 token kéo cả 28 chunk ngắn lên 1.200 token. Không cắt chữ nào, điểm giữ nguyên: đo trên
    CPU 16 nhân, 29 ứng viên mất 116 s với một lô 32 và 42 s với lô 1 đã xếp theo độ dài.
    """

    def __init__(
        self, model_name: str = "BAAI/bge-reranker-v2-m3", device: str = "cpu", batch_size: int = 1
    ):
        from sentence_transformers import CrossEncoder

        self._model = CrossEncoder(model_name, device=device)
        self._batch_size = batch_size

    def score(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        order = by_length(texts)
        scores = self._model.predict(
            [(query, texts[i]) for i in order], batch_size=self._batch_size
        )
        result = [0.0] * len(texts)
        for i, value in zip(order, scores, strict=True):
            result[i] = float(value)
        return result


def by_length(texts: list[str]) -> list[int]:
    """Vị trí các văn bản xếp từ ngắn tới dài, để mỗi lô chỉ đệm tới độ dài gần nhau."""
    return sorted(range(len(texts)), key=lambda i: len(texts[i]))


class TEIReranker:
    """Gọi endpoint `/rerank` của TEI. Chia lô vì TEI giới hạn số văn bản mỗi request (mặc định 32).

    Văn bản dài hơn giới hạn của mô hình được TEI cắt (`truncate`), giống sentence-transformers.
    Nhận `client` từ ngoài để test chạy với transport giả, không cần service thật.
    """

    def __init__(
        self,
        url: str,
        *,
        timeout_s: float = 300.0,
        batch_size: int = 32,
        client: httpx.Client | None = None,
    ):
        self._client = client or httpx.Client(base_url=url, timeout=timeout_s)
        self._batch_size = batch_size

    def score(self, query: str, texts: list[str]) -> list[float]:
        scores: list[float | None] = [None] * len(texts)
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            response = post_with_retry(
                self._client,
                "/rerank",
                {"query": query, "texts": batch, "truncate": True, "raw_scores": False},
            )
            response.raise_for_status()
            for item in response.json():
                scores[start + int(item["index"])] = float(item["score"])
        missing = [i for i, s in enumerate(scores) if s is None]
        if missing:
            raise RuntimeError(
                f"TEI không trả điểm cho {len(missing)} văn bản (vị trí {missing[:5]})"
            )
        return [s for s in scores if s is not None]


class VLLMReranker:
    """Gọi endpoint `/rerank` của vLLM (`vllm serve <model> --task score`).

    Định dạng khác TEI: gửi `model`, `query`, `documents`; nhận `results[].index` và
    `results[].relevance_score`. Chia lô như `TEIReranker` để một request không quá lớn. Không có
    tham số cắt văn bản: chunk dài nhất kho khoảng 3.000 token, dưới `--max-model-len` của reranker.
    Nhận `client` từ ngoài để test chạy với transport giả.
    """

    def __init__(
        self,
        url: str,
        model: str,
        *,
        timeout_s: float = 300.0,
        batch_size: int = 32,
        client: httpx.Client | None = None,
    ):
        self._client = client or httpx.Client(base_url=url, timeout=timeout_s)
        self._model = model
        self._batch_size = batch_size

    def score(self, query: str, texts: list[str]) -> list[float]:
        scores: list[float | None] = [None] * len(texts)
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            response = post_with_retry(
                self._client,
                "/rerank",
                {"model": self._model, "query": query, "documents": batch},
            )
            response.raise_for_status()
            for item in response.json()["results"]:
                scores[start + int(item["index"])] = float(item["relevance_score"])
        missing = [i for i, s in enumerate(scores) if s is None]
        if missing:
            raise RuntimeError(
                f"vLLM không trả điểm cho {len(missing)} văn bản (vị trí {missing[:5]})"
            )
        return [s for s in scores if s is not None]


def make_reranker(backend: str, *, model_name: str, device: str, url: str) -> Reranker:
    """Reranker theo cấu hình. `tei` và `vllm` không tải mô hình trong tiến trình."""
    if backend == "tei":
        return TEIReranker(url)
    if backend == "vllm":
        return VLLMReranker(url, model_name)
    return CrossEncoderReranker(model_name, device)


def rerank(query: str, hits: list[Hit], reranker: Reranker, *, keep: int = 8) -> list[Hit]:
    """Chấm lại toàn bộ `hits`, sắp theo điểm giảm dần, giữ `keep` chunk đầu."""
    if not hits:
        return []
    scores = reranker.score(query, [h.chunk.embedding_text for h in hits])
    rescored = [
        Hit(chunk=h.chunk, score=s, source="rerank", rerank_score=s)
        for h, s in zip(hits, scores, strict=True)
    ]
    rescored.sort(key=lambda h: (-h.score, h.chunk_id))
    return ranked(rescored[:keep])
