"""Client gọi gateway JSON công khai nằm sau vbpl.vn.

Các endpoint (docs/notes/vbpl-survey.md mục 2):
    GET  /qtdc/public/doc/{id}           metadata + documentContent.content (HTML toàn văn)
    GET  /qtdc/public/doc/{id}/history   lịch sử các mốc hiệu lực
    GET  /qtdc/public/doc/{id}/diagram   quan hệ văn bản theo cả hai chiều
    POST /qtdc/public/doc/all            listing, lọc theo từ khóa và ngày ban hành

Bốn quy tắc đã cài sẵn ở đây, không được nới lỏng:
- Bắt buộc hai header (Referer và User-Agent giống trình duyệt); UA mặc định của requests bị 403.
- Lỗi 4xx là vĩnh viễn (trích dẫn treo, văn bản đã bị gỡ): ném DocumentNotFoundError, không retry.
- Chỉ retry lỗi mạng và 5xx, giãn dần theo số lần thử.
- Gọi tuần tự, cách nhau một khoảng tối thiểu; đây là hạ tầng của Bộ Tư pháp.

Lệnh tự kiểm cho GĐ 1 trong TODO.md (chạy ở máy có mạng ra ngoài):
    python -m lawrag.vbpl.client check --doc-id 139264 --out docs/notes/gateway-check.json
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
    """Gọi thất bại sau khi hết lượt retry, hoặc body 2xx nhưng success=false."""


class DocumentNotFoundError(GatewayError):
    """Gateway trả 4xx. Vĩnh viễn: id đã bị gỡ khỏi nguồn. Không bao giờ retry."""


@dataclass
class GatewayClient:
    base_url: str = field(default_factory=lambda: get_settings().gateway_base_url)
    min_interval_s: float = field(default_factory=lambda: get_settings().gateway_min_interval_s)
    timeout_s: int = field(default_factory=lambda: get_settings().gateway_timeout_s)
    max_retries: int = field(default_factory=lambda: get_settings().gateway_max_retries)
    session: requests.Session = field(default_factory=requests.Session)
    _last_request_at: float = field(default=0.0, init=False, repr=False)

    # ---- các endpoint công khai -------------------------------------------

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
        timeout_s: int | None = None,
        max_retries: int | None = None,
        **filters: Any,
    ) -> JsonDict:
        """POST /doc/all. sortBy chạy được: issueDate, viewCount, publicDate (thời điểm đăng gần
        nhất, kiểm 06/12, dùng cho `vbpl/updates.py`); createdDate, updatedDate trả 5xx. Phân trang
        cả danh mục dùng issueDate vì viewCount đổi ngay trong lúc crawl, thứ tự sẽ trôi."""
        body: JsonDict = {
            "pageSize": page_size,
            "pageNumber": page_number,
            "sortBy": sort_by,
            "sortDirection": sort_direction,
            **filters,
        }
        if keyword:
            body["keyword"] = keyword
        return self._request(
            "POST",
            "/qtdc/public/doc/all",
            json_body=body,
            timeout_s=timeout_s,
            max_retries=max_retries,
        )

    # ---- tầng truyền tải ----------------------------------------------------

    def _request(
        self,
        method: str,
        path: str,
        json_body: JsonDict | None = None,
        *,
        timeout_s: int | None = None,
        max_retries: int | None = None,
    ) -> JsonDict:
        url = f"{self.base_url}{path}"
        request_timeout = self.timeout_s if timeout_s is None else timeout_s
        attempts = self.max_retries if max_retries is None else max_retries
        last_error: Exception | None = None
        for attempt in range(1, attempts + 1):
            self._pace()
            try:
                response = self.session.request(
                    method, url, headers=REQUEST_HEADERS, json=json_body, timeout=request_timeout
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
        raise GatewayError(f"{method} {path}: exhausted {attempts} attempts") from last_error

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


# ---- hàm phụ trợ dùng cho crawler và lệnh check -----------------------------


def content_html(doc: JsonDict) -> str:
    """HTML toàn văn trong payload /doc, trả về '' khi gateway không có nội dung."""
    content = doc.get("documentContent") or {}
    return content.get("content") or "" if isinstance(content, dict) else ""


def count_prov_articles(html: str) -> int:
    return len(_PROV_ARTICLE_RE.findall(html))


# ---- lệnh tự kiểm của GĐ 1 ---------------------------------------------------


def run_check(doc_id: str, out: Path | None) -> JsonDict:
    """Xác nhận những điều trong docs/notes/vbpl-survey.md mà khảo sát qua web chưa kiểm được."""
    report: JsonDict = {"doc_id": doc_id, "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    settings = get_settings()

    # 1. UA mặc định của requests lẽ ra bị chặn 403. Ghi lại kết quả thật để đối chiếu.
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
