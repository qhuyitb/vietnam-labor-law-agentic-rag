from __future__ import annotations

import json

import pytest
import requests

from lawrag.vbpl import client as api_client
from lawrag.vbpl.client import DocumentNotFoundError, GatewayClient, GatewayError


class _Resp:
    def __init__(self, status: int, body: dict | None = None, text: str = ""):
        self.status_code = status
        self._body = body
        self.text = text or (json.dumps(body) if body is not None else "")

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


class _Session:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests: list[dict] = []

    def request(self, method, url, headers=None, json=None, timeout=None):
        self.requests.append({"method": method, "url": url, "headers": headers, "json": json})
        nxt = self.responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(api_client.time, "sleep", lambda s: None)


def make(responses) -> tuple[GatewayClient, _Session]:
    session = _Session(responses)
    client = GatewayClient(
        base_url="http://gw", min_interval_s=0, timeout_s=1, max_retries=3, session=session
    )
    return client, session


def test_get_document_sends_required_headers_and_unwraps_data():
    client, session = make([_Resp(200, {"success": True, "data": {"id": "1"}})])
    assert client.get_document("1") == {"id": "1"}
    req = session.requests[0]
    assert req["url"] == "http://gw/qtdc/public/doc/1"
    assert req["headers"]["Referer"] == "https://vbpl.vn/"
    assert "Mozilla" in req["headers"]["User-Agent"]


def test_4xx_is_permanent_and_not_retried():
    client, session = make([_Resp(400, {"messageCode": "invalid.document.entity.not.found"})])
    with pytest.raises(DocumentNotFoundError, match="entity.not.found"):
        client.get_document("999")
    assert len(session.requests) == 1


def test_5xx_and_network_errors_are_retried_then_succeed():
    client, session = make(
        [
            _Resp(502),
            requests.ConnectionError("boom"),
            _Resp(200, {"success": True, "data": {"ok": 1}}),
        ]
    )
    assert client.get_history("1") == {"ok": 1}
    assert len(session.requests) == 3


def test_exhausted_retries_raise_gateway_error():
    client, _ = make([_Resp(500), _Resp(500), _Resp(500)])
    with pytest.raises(GatewayError, match="exhausted"):
        client.get_diagram("1")


def test_success_false_raises():
    client, _ = make([_Resp(200, {"success": False, "message": "nope"})])
    with pytest.raises(GatewayError, match="nope"):
        client.get_document("1")


def test_list_documents_posts_body():
    client, session = make([_Resp(200, {"success": True, "data": {"items": [], "total": 0}})])
    client.list_documents(keyword="lao động", page_size=5, page_number=2)
    req = session.requests[0]
    assert req["method"] == "POST"
    assert req["url"].endswith("/qtdc/public/doc/all")
    assert req["json"] == {
        "pageSize": 5,
        "pageNumber": 2,
        "sortBy": "issueDate",
        "sortDirection": "desc",
        "keyword": "lao động",
    }


def test_content_helpers():
    doc = {
        "documentContent": {
            "content": '<p class="a prov-article">x</p><p class="prov-clause">y</p>'
        }
    }
    assert api_client.count_prov_articles(api_client.content_html(doc)) == 1
    assert api_client.content_html({"documentContent": None}) == ""
