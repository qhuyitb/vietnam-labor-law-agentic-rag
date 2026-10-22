"""Tra cứu metadata số hiệu hoặc cụm tên văn bản trong danh mục công khai của vbpl.vn."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from lawrag.config import get_settings
from lawrag.docnum import (
    DOC_NUM_ANYCASE_RE,
    DOC_NUM_PREFIX_RE,
    VBPL_DOCUMENT_URL,
    normalize_doc_num,
)
from lawrag.vbpl.client import GatewayClient, GatewayError

PAGE_SIZE = 500
MAX_MATCHES = 5


@dataclass(frozen=True)
class SourceDocument:
    """Thông tin nguồn tối thiểu để báo cho người dùng biết văn bản đang nằm ở đâu."""

    doc_id: str
    doc_num: str
    title: str
    url: str


class LookupUnavailableError(RuntimeError):
    """Gateway VBPL không khả dụng hoặc trả lỗi khi tra cứu."""


def _normalize_title(value: str) -> str:
    """Chuẩn hóa tên để lọc tại máy mình, không dựa vào xếp hạng keyword của gateway."""
    text = unicodedata.normalize("NFD", value or "").lower()
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    text = text.replace("đ", "d")
    return " ".join(re.findall(r"[a-z0-9]+", text))


def _source_document(item: dict) -> SourceDocument | None:
    doc_id = str(item.get("id") or "")
    doc_num = str(item.get("docNum") or "")
    if not doc_id:
        return None
    return SourceDocument(
        doc_id=doc_id,
        doc_num=doc_num,
        title=str(item.get("title") or ""),
        url=VBPL_DOCUMENT_URL.format(doc_id=doc_id),
    )


def _list_documents(gateway: GatewayClient, *, keyword: str, page_number: int) -> dict:
    """Gọi một trang danh mục qua client chung với giới hạn thời gian dành cho tool."""
    settings = get_settings()
    try:
        return gateway.list_documents(
            keyword=keyword,
            page_size=PAGE_SIZE,
            page_number=page_number,
            sort_by="issueDate",
            sort_direction="desc",
            timeout_s=settings.check_source_timeout_s,
            max_retries=settings.check_source_max_retries,
        )
    except GatewayError as exc:
        raise LookupUnavailableError(str(exc)) from exc


def _has_next_page(listing: dict, *, page_number: int, item_count: int) -> bool:
    if item_count < PAGE_SIZE:
        return False
    total = listing.get("total")
    try:
        return total is None or page_number * PAGE_SIZE < int(total)
    except (TypeError, ValueError):
        return True


def _number_matches(
    ref: str,
    *,
    client: GatewayClient,
    max_pages: int,
    prefix: bool,
) -> list[SourceDocument]:
    pattern = DOC_NUM_PREFIX_RE if prefix else DOC_NUM_ANYCASE_RE
    match = pattern.search(ref or "")
    if match is None:
        return []

    wanted = normalize_doc_num(match.group(1))
    if prefix:
        wanted += "/"

    matches: list[SourceDocument] = []
    seen: set[str] = set()
    for page_number in range(1, max_pages + 1):
        listing = _list_documents(client, keyword=match.group(1), page_number=page_number)
        items = listing.get("items") or []
        for item in items:
            doc_num = normalize_doc_num(str(item.get("docNum") or ""))
            if doc_num.startswith(wanted) if prefix else doc_num == wanted:
                source = _source_document(item)
                if source is not None and source.doc_id not in seen:
                    matches.append(source)
                    seen.add(source.doc_id)
                    if len(matches) == MAX_MATCHES:
                        return matches
        if not _has_next_page(listing, page_number=page_number, item_count=len(items)):
            break
    return matches


def find_by_number(ref: str, *, client: GatewayClient) -> list[SourceDocument]:
    """Tìm số hiệu đầy đủ, chỉ trả các kết quả khớp chính xác sau chuẩn hóa.

    Keyword của gateway có thể khớp từ hoặc nội dung văn bản; vì vậy kết quả luôn được lọc lại
    theo `docNum` ở phía mình. Số trang và thời gian chờ/retry được giới hạn qua config.
    """
    return _number_matches(
        ref,
        client=client,
        max_pages=get_settings().check_source_max_pages,
        prefix=False,
    )


def find_by_prefix(ref: str, *, client: GatewayClient) -> list[SourceDocument]:
    """Tìm tối đa năm số hiệu có cùng tiền tố số/năm, ví dụ `145/2020`."""
    return _number_matches(
        ref,
        client=client,
        max_pages=get_settings().check_source_max_pages,
        prefix=True,
    )


def find_by_title(ref: str, *, client: GatewayClient) -> list[SourceDocument]:
    """Tìm tên văn bản, xếp khớp nguyên văn trước, rồi tiền tố và cuối cùng chuỗi con."""
    needle = _normalize_title(ref)
    if len(needle) < 4:
        return []

    settings = get_settings()
    matches: dict[str, tuple[int, int, SourceDocument]] = {}
    order = 0
    for page_number in range(1, settings.check_source_max_pages + 1):
        listing = _list_documents(client, keyword=ref, page_number=page_number)
        items = listing.get("items") or []
        for item in items:
            title = _normalize_title(str(item.get("title") or ""))
            if title == needle:
                rank = 0
            elif title.startswith(needle):
                rank = 1
            elif needle in title:
                rank = 2
            else:
                continue
            source = _source_document(item)
            if source is not None and source.doc_id not in matches:
                matches[source.doc_id] = (rank, order, source)
                order += 1
        if not _has_next_page(listing, page_number=page_number, item_count=len(items)):
            break
    ranked = sorted(matches.values(), key=lambda item: (item[0], item[1]))
    return [source for _, _, source in ranked[:MAX_MATCHES]]
