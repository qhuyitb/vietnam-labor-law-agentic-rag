"""Tra số hiệu trong catalog VBPL bằng client giả, không gọi mạng."""

from __future__ import annotations

import pytest
from tests.vbpl.fakes import FakeClient

from lawrag.vbpl.client import GatewayClient
from lawrag.vbpl.lookup import LookupUnavailableError, find_by_number, find_by_title


def item(doc_id: str, doc_num: str, title: str) -> dict:
    return {"id": doc_id, "docNum": doc_num, "title": title}


class FakeResponse:
    def __init__(self, status_code: int, body: dict):
        self.status_code = status_code
        self.body = body
        self.text = ""

    def json(self):
        return self.body


class FakeTransport:
    """Transport HTTP giả để kiểm tra lookup đi qua GatewayClient."""

    def __init__(self, responses: list[FakeResponse]):
        self.responses = list(responses)
        self.requests: list[dict] = []

    def request(self, method, url, *, headers=None, json=None, timeout=None):
        self.requests.append(
            {"method": method, "url": url, "headers": headers, "json": json, "timeout": timeout}
        )
        return self.responses.pop(0)


def test_find_by_number_uses_gateway_client_over_fake_http_transport():
    transport = FakeTransport(
        [
            FakeResponse(
                200,
                {
                    "success": True,
                    "data": {
                        "total": 2,
                        "items": [
                            item("1", "145/2020/NĐ-CP", "Có nhắc 45/2019/QH14"),
                            item("2", "45/2019/QH14", "Bộ luật Lao động"),
                        ],
                    },
                },
            )
        ]
    )
    client = GatewayClient(
        base_url="http://gateway",
        min_interval_s=0,
        timeout_s=1,
        max_retries=3,
        session=transport,
    )

    result = find_by_number("45/2019/QH14", client)

    assert result is not None and result.doc_id == "2"
    assert len(transport.requests) == 1
    request = transport.requests[0]
    assert request["method"] == "POST"
    assert request["url"] == "http://gateway/qtdc/public/doc/all"
    assert request["json"]["keyword"] == "45/2019/QH14"
    assert request["json"]["pageSize"] == 500


def test_lookup_preserves_gateway_4xx_no_retry_behavior():
    transport = FakeTransport(
        [FakeResponse(404, {"messageCode": "invalid.document.entity.not.found"})]
    )
    client = GatewayClient(
        base_url="http://gateway",
        min_interval_s=0,
        timeout_s=1,
        max_retries=3,
        session=transport,
    )

    with pytest.raises(LookupUnavailableError, match="HTTP 404"):
        find_by_number("45/2019/QH14", client)
    assert len(transport.requests) == 1


def test_find_by_number_requires_an_exact_normalized_number_match():
    client = FakeClient({})
    client.catalog = [
        item("1", "145/2020/NĐ-CP", "Văn bản có nhắc 45/2019/QH14"),
        item("2", "45/2019/QH14", "Bộ luật Lao động"),
        item("3", "145/2020/QĐ-TTg", "Quyết định khác"),
    ]

    result = find_by_number("45/2019/qh14", client)

    assert result is not None
    assert (result.doc_id, result.doc_num, result.title) == (
        "2",
        "45/2019/QH14",
        "Bộ luật Lao động",
    )
    assert result.url == "https://vbpl.vn/van-ban/chi-tiet/x--2"
    assert client.calls == [("list", "1")]


def test_find_by_number_pages_until_exact_match_is_found(monkeypatch):
    monkeypatch.setattr("lawrag.vbpl.lookup.PAGE_SIZE", 2)
    client = FakeClient({})
    client.catalog = [
        item("1", "1/2020/NĐ-CP", "Văn bản 1"),
        item("2", "2/2020/NĐ-CP", "Văn bản 2"),
        item("3", "45/2019/QH14", "Bộ luật Lao động"),
    ]

    result = find_by_number("Nghị định 45/2019/QH14", client)

    assert result is not None and result.doc_id == "3"
    assert client.calls == [("list", "1"), ("list", "2")]


def test_find_by_number_returns_none_for_false_positive_or_missing_number():
    client = FakeClient({})
    client.catalog = [item("1", "145/2020/NĐ-CP", "Có nhắc 45/2019/QH14")]

    assert find_by_number("45/2019/QH14", client) is None
    before = len(client.calls)
    assert find_by_number("Bộ luật Lao động", client) is None
    assert len(client.calls) == before


def test_find_by_title_filters_keyword_false_positives_without_diacritics():
    client = FakeClient({})
    client.catalog = [
        item("1", "1/2020/NĐ-CP", "Nghị định nhắc đến sở hữu trí tuệ"),
        item("2", "2/2020/NĐ-CP", "Luật Sở hữu trí tuệ"),
    ]

    result = find_by_title("luat so huu tri tue", client)

    assert result is not None and result.doc_id == "2"
