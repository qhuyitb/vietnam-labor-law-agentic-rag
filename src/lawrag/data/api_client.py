"""Client for the public JSON gateway behind vbpl.vn.

Endpoints (docs/notes/vbpl-survey.md section 2):
    GET  /qtdc/public/doc/{id}           metadata + documentContent.content (HTML)
    GET  /qtdc/public/doc/{id}/history   validity timeline
    GET  /qtdc/public/doc/{id}/diagram   relations in both directions
    POST /qtdc/public/doc/all            listing with keyword / date filters

Rules baked in here, do not relax them:
- Two headers are mandatory (Referer + browser-like User-Agent); the default requests UA is 403.
- 4xx is permanent (dangling reference, removed document): raise DocumentNotFoundError, never retry.
- Only network errors and 5xx are retried, with linear backoff.
- Requests are paced sequentially with a minimum interval; this is a ministry server.

Self-check for phase 1 of TODO.md (run at home, not from a network-blocked machine):
    python -m lawrag.data.api_client check --doc-id 139264 --out docs/notes/gateway-check.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import requests

from lawrag.config import get_settings

JsonDict = dict[str, Any]

REQUEST_HEADERS: dict[str, str] = {
    "Referer": "https://vbpl.vn/",
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36 lawrag/0.1"
    ),
    "Accept": "application/json",
}

_PROV_ARTICLE_RE = re.compile(r'class="[^"]*\bprov-article\b')


class GatewayError(RuntimeError):
    """Non-2xx after retries, or a 2xx body with success=false."""


class DocumentNotFoundError(GatewayError):
    """4xx from the gateway. Permanent: the id is gone upstream. Never retried."""


@dataclass
class GatewayClient:
    base_url: str = field(default_factory=lambda: get_settings().gateway_base_url)
    min_interval_s: float = field(default_factory=lambda: get_settings().gateway_min_interval_s)
    timeout_s: int = field(default_factory=lambda: get_settings().gateway_timeout_s)
    max_retries: int = field(default_factory=lambda: get_settings().gateway_max_retries)
    session: requests.Session = field(default_factory=requests.Session)
    _last_request_at: float = field(default=0.0, init=False, repr=False)

    # ---- public endpoints -------------------------------------------------

    def get_document(self, doc_id: str) -> JsonDict:
        return self._request("GET", f"/qtdc/public/doc/{doc_id}")

    def get_history(self, doc_id: str) -> JsonDict:
        return self._request("GET", f"/qtdc/public/doc/{doc_id}/history")

    def get_diagram(self, doc_id: str) -> JsonDict:
        return self._request("GET", f"/qtdc/public/doc/{doc_id}/diagram")

    def list_documents(
        self,
        *,
        keyword: str | None = None,
        page_size: int = 100,
        page_number: int = 1,
        sort_by: str = "issueDate",
        sort_direction: str = "desc",
        **filters: Any,
    ) -> JsonDict:
        """POST /doc/all. Only sortBy=issueDate|viewCount work; issueDate is stable for paging."""
        body: JsonDict = {
            "pageSize": page_size,
            "pageNumber": page_number,
            "sortBy": sort_by,
            "sortDirection": sort_direction,
            **filters,
        }
        if keyword:
            body["keyword"] = keyword
        return self._request("POST", "/qtdc/public/doc/all", json_body=body)

    # ---- transport ----------------------------------------------------------

    def _request(self, method: str, path: str, json_body: JsonDict | None = None) -> JsonDict:
        url = f"{self.base_url}{path}"
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            self._pace()
            try:
                response = self.session.request(
                    method, url, headers=REQUEST_HEADERS, json=json_body, timeout=self.timeout_s
                )
            except requests.RequestException as exc:
                last_error = exc
                time.sleep(1.0 * attempt)
                continue
            if 400 <= response.status_code < 500:
                raise DocumentNotFoundError(
                    f"{method} {path}: HTTP {response.status_code} {_error_message(response)}"
                )
            if response.status_code >= 500:
                last_error = GatewayError(f"{method} {path}: HTTP {response.status_code}")
                time.sleep(1.0 * attempt)
                continue
            try:
                body = response.json()
            except ValueError as exc:
                last_error = exc
                time.sleep(1.0 * attempt)
                continue
            if not body.get("success", False):
                raise GatewayError(f"{method} {path}: success=false: {body.get('message')}")
            return body.get("data") or {}
        raise GatewayError(f"{method} {path}: exhausted {self.max_retries} retries") from last_error

    def _pace(self) -> None:
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < self.min_interval_s:
            time.sleep(self.min_interval_s - elapsed)
        self._last_request_at = time.monotonic()


def _error_message(response: requests.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text[:200]
    return str(payload.get("messageCode") or payload.get("message") or "")[:200]


# ---- helpers used by crawler and checks ------------------------------------


def content_html(doc: JsonDict) -> str:
    """The full-text HTML of a /doc payload, or '' when the gateway holds no body."""
    content = doc.get("documentContent") or {}
    return content.get("content") or "" if isinstance(content, dict) else ""


def count_prov_articles(html: str) -> int:
    return len(_PROV_ARTICLE_RE.findall(html))


# ---- phase 1 self-check ------------------------------------------------------


def run_check(doc_id: str, out: Path | None) -> JsonDict:
    """Verify the facts in docs/notes/vbpl-survey.md that could not be checked from WebFetch."""
    report: JsonDict = {"doc_id": doc_id, "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    settings = get_settings()

    # 1. Default requests UA should be blocked (documented as 403). Record what actually happens.
    bare = requests.get(
        f"{settings.gateway_base_url}/qtdc/public/doc/{doc_id}", timeout=settings.gateway_timeout_s
    )
    report["without_headers_status"] = bare.status_code

    client = GatewayClient()

    doc = client.get_document(doc_id)
    html = content_html(doc)
    report["doc"] = {
        "keys": sorted(doc.keys()),
        "docNum": doc.get("docNum"),
        "title": doc.get("title"),
        "effStatus": doc.get("effStatus"),
        "references_len": len(doc.get("references") or []),
        "references_sample": (doc.get("references") or [])[:3],
        "documentMajors": doc.get("documentMajors"),
        "documentFields": doc.get("documentFields"),
        "hasContent": doc.get("hasContent"),
        "isConsolidatedDocument": doc.get("isConsolidatedDocument"),
        "provisionTree_is_null": doc.get("provisionTree") is None,
        "content_chars": len(html),
        "prov_article_count": count_prov_articles(html),
    }

    history = client.get_history(doc_id)
    report["history"] = {
        "keys": sorted(history.keys()),
        "rows": [
            {k: row.get(k) for k in ("content", "createdDate", "createdBy", "sourceDocumentName")}
            for row in history.get("history") or []
        ],
    }

    diagram = client.get_diagram(doc_id)
    report["diagram"] = {
        "keys": sorted(diagram.keys()),
        "inbound_counts": {
            k: len(v or []) for k, v in (diagram.get("documentNamesBySource") or {}).items()
        },
        "outbound_counts": {
            k: len(v or []) for k, v in (diagram.get("documentNamesByType") or {}).items()
        },
        "inbound_item_sample": next(
            (v[0] for v in (diagram.get("documentNamesBySource") or {}).values() if v), None
        ),
    }

    try:
        listing = client.list_documents(keyword="lao động", page_size=5)
        report["list_all"] = {
            "keys": sorted(listing.keys()),
            "total": listing.get("total"),
            "first_titles": [
                (it.get("id"), it.get("title")) for it in (listing.get("items") or [])[:5]
            ],
            "item_keys": sorted((listing.get("items") or [{}])[0].keys()),
        }
    except GatewayError as exc:
        report["list_all"] = {"error": str(exc)}

    text = json.dumps(report, ensure_ascii=False, indent=2)
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    print(text)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="verify gateway facts from the survey")
    check.add_argument("--doc-id", default="139264", help="default: Bộ luật Lao động 2019")
    check.add_argument("--out", type=Path, default=None, help="write the JSON report here")
    args = parser.parse_args(argv)
    if args.command == "check":
        run_check(args.doc_id, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
