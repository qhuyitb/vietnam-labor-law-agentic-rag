from __future__ import annotations

import json
import sys
from types import SimpleNamespace

import httpx
import pytest
from tests.retrieval.fakes import FakeReranker, make_chunk

from lawrag.retrieval.hit import Hit
from lawrag.retrieval.rerank import (
    CONNECTION_RETRIES,
    TEIReranker,
    VLLMReranker,
    make_reranker,
    rerank,
)


def hits() -> list[Hit]:
    return [
        Hit(chunk=make_chunk("1", "1", "hợp đồng lao động"), score=0.9, source="hybrid", rank=1),
        Hit(
            chunk=make_chunk("1", "2", "trợ cấp thôi việc tiền lương"),
            score=0.8,
            source="hybrid",
            rank=2,
        ),
        Hit(chunk=make_chunk("1", "3", "nghỉ hằng năm"), score=0.7, source="hybrid", rank=3),
    ]


def test_rerank_reorders_by_model_score_and_keeps_it():
    reranker = FakeReranker()
    out = rerank("trợ cấp thôi việc", hits(), reranker, keep=2)

    assert [h.chunk_id for h in out] == ["1:2", "1:1"]
    assert out[0].rerank_score == 4.0 and out[0].score == 4.0  # 4 từ của câu hỏi đều có mặt
    assert out[0].source == "rerank" and [h.rank for h in out] == [1, 2]
    assert len(out) == 2


def test_rerank_sees_context_string_not_bare_text():
    class Spy:
        def __init__(self):
            self.texts = []

        def score(self, query, texts):
            self.texts = texts
            return [0.0] * len(texts)

    spy = Spy()
    rerank("x", hits()[:1], spy)
    assert spy.texts[0].startswith("Bộ luật Lao động > Điều 1")


def test_rerank_with_no_hits_does_not_call_the_model():
    reranker = FakeReranker()
    assert rerank("x", [], reranker) == []
    assert reranker.calls == []


def _tei_client(handler) -> httpx.Client:
    return httpx.Client(base_url="http://tei", transport=httpx.MockTransport(handler))


def test_tei_reranker_batches_and_maps_scores_back_by_index():
    calls: list[list[str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.url.path == "/rerank" and body["truncate"] is True
        calls.append(body["texts"])
        # TEI trả kết quả đã sắp theo điểm, không theo thứ tự gửi lên
        scored = [{"index": i, "score": float(len(t))} for i, t in enumerate(body["texts"])]
        return httpx.Response(200, json=sorted(scored, key=lambda x: -x["score"]))

    texts = ["a" * n for n in (3, 1, 4, 1, 5)]
    reranker = TEIReranker("http://tei", batch_size=2, client=_tei_client(handler))
    assert reranker.score("q", texts) == [3.0, 1.0, 4.0, 1.0, 5.0]
    assert [len(c) for c in calls] == [2, 2, 1]


def test_tei_reranker_fails_loudly_when_a_score_is_missing():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[{"index": 0, "score": 0.5}])

    reranker = TEIReranker("http://tei", client=_tei_client(handler))
    with pytest.raises(RuntimeError, match="không trả điểm"):
        reranker.score("q", ["x", "y"])


def test_make_reranker_tei_does_not_load_a_model():
    assert isinstance(
        make_reranker("tei", model_name="m", device="cpu", url="http://tei"), TEIReranker
    )


def test_cross_encoder_scores_return_in_input_order_after_length_sorting(monkeypatch):
    seen: list[list[str]] = []

    class FakeCrossEncoder:
        def __init__(self, *args, **kwargs):
            pass

        def predict(self, pairs, batch_size=32):
            seen.append([t for _, t in pairs])
            return [float(len(t)) for _, t in pairs]

    # CI không cài nhóm `models`: thay cả module bằng bản giả thay vì import thư viện thật.
    monkeypatch.setitem(
        sys.modules, "sentence_transformers", SimpleNamespace(CrossEncoder=FakeCrossEncoder)
    )
    from lawrag.retrieval.rerank import CrossEncoderReranker

    texts = ["dài nhất ở đây", "ngắn", "vừa vừa"]
    scores = CrossEncoderReranker("m").score("q", texts)
    assert seen[0] == ["ngắn", "vừa vừa", "dài nhất ở đây"]  # mô hình nhận theo thứ tự ngắn -> dài
    assert scores == [float(len(t)) for t in texts]  # điểm trả về đúng vị trí đầu vào


def _vllm_client(handler) -> httpx.Client:
    return httpx.Client(base_url="http://vllm", transport=httpx.MockTransport(handler))


def test_vllm_reranker_sends_cohere_style_body_and_maps_scores_back_by_index():
    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.url.path == "/rerank"
        bodies.append(body)
        # vLLM trả kết quả đã sắp theo điểm, không theo thứ tự gửi lên
        scored = [
            {"index": i, "document": {"text": t}, "relevance_score": len(t) / 10}
            for i, t in enumerate(body["documents"])
        ]
        return httpx.Response(
            200, json={"id": "r", "results": sorted(scored, key=lambda x: -x["relevance_score"])}
        )

    texts = ["a" * n for n in (3, 1, 4, 1, 5)]
    reranker = VLLMReranker(
        "http://vllm", "BAAI/bge-reranker-v2-m3", batch_size=2, client=_vllm_client(handler)
    )

    assert reranker.score("q", texts) == [0.3, 0.1, 0.4, 0.1, 0.5]
    assert [len(b["documents"]) for b in bodies] == [2, 2, 1]
    assert all(b["model"] == "BAAI/bge-reranker-v2-m3" and b["query"] == "q" for b in bodies)
    assert VLLMReranker("http://vllm", "m", client=_vllm_client(handler)).score("q", []) == []


def test_vllm_reranker_fails_loudly_when_a_score_is_missing():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": [{"index": 0, "relevance_score": 0.5}]})

    reranker = VLLMReranker("http://vllm", "m", client=_vllm_client(handler))
    with pytest.raises(RuntimeError, match="không trả điểm"):
        reranker.score("q", ["x", "y"])


def test_vllm_reranker_raises_on_http_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "boom"})

    reranker = VLLMReranker("http://vllm", "m", client=_vllm_client(handler))
    with pytest.raises(httpx.HTTPStatusError):
        reranker.score("q", ["x"])


def _flaky_handler(failures: int, error: type[Exception]):
    """Hỏng `failures` lần đầu bằng `error`, sau đó trả điểm hợp lệ."""
    state = {"calls": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        state["calls"] += 1
        if state["calls"] <= failures:
            raise error("Server disconnected without sending a response.", request=request)
        return httpx.Response(200, json={"results": [{"index": 0, "relevance_score": 0.5}]})

    return handler, state


def test_vllm_reranker_retries_when_the_server_drops_the_connection():
    handler, state = _flaky_handler(2, httpx.RemoteProtocolError)
    reranker = VLLMReranker("http://vllm", "m", client=_vllm_client(handler))

    assert reranker.score("q", ["x"]) == [0.5]
    assert state["calls"] == 3  # hai lần mất kết nối, lần thứ ba thành công


def test_vllm_reranker_gives_up_after_the_retries_are_used():
    handler, state = _flaky_handler(99, httpx.RemoteProtocolError)
    reranker = VLLMReranker("http://vllm", "m", client=_vllm_client(handler))

    with pytest.raises(httpx.RemoteProtocolError):
        reranker.score("q", ["x"])
    assert state["calls"] == CONNECTION_RETRIES + 1


def test_vllm_reranker_does_not_retry_http_errors():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(500, json={"error": "boom"})

    reranker = VLLMReranker("http://vllm", "m", client=_vllm_client(handler))
    with pytest.raises(httpx.HTTPStatusError):
        reranker.score("q", ["x"])
    assert calls["n"] == 1


def test_tei_reranker_retries_when_the_server_drops_the_connection():
    state = {"calls": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        state["calls"] += 1
        if state["calls"] == 1:
            raise httpx.RemoteProtocolError("Server disconnected", request=request)
        return httpx.Response(200, json=[{"index": 0, "score": 0.5}])

    reranker = TEIReranker("http://tei", client=_tei_client(handler))
    assert reranker.score("q", ["x"]) == [0.5]
    assert state["calls"] == 2


def test_make_reranker_vllm_does_not_load_a_model_and_uses_the_reranker_model_name():
    reranker = make_reranker(
        "vllm", model_name="BAAI/bge-reranker-v2-m3", device="cpu", url="http://v"
    )

    assert isinstance(reranker, VLLMReranker)
    assert reranker._model == "BAAI/bge-reranker-v2-m3"


def test_settings_accept_the_vllm_backend():
    from lawrag.config import Settings

    assert Settings(reranker_backend="vllm").reranker_backend == "vllm"
    with pytest.raises(ValueError):
        Settings(reranker_backend="cohere")
