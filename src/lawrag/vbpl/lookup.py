"""Tra cứu số hiệu hoặc cụm tên văn bản trong danh mục công khai của vbpl.vn."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from lawrag.vbpl.client import GatewayClient, GatewayError

PAGE_SIZE = 500
VBPL_DOCUMENT_URL = "https://vbpl.vn/van-ban/chi-tiet/x--{doc_id}"
_DOC_NUM_RE = re.compile(
    r"(?<![\w/])(\d{1,4}/\d{4}/[A-Za-zÀ-ỹĐđ0-9]+(?:[-/–][A-Za-zÀ-ỹĐđ0-9]+)*)(?![\w-])",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class SourceDocument:
    """Thông tin nguồn tối thiểu để báo cho người dùng biết văn bản đang nằm ở đâu."""

    doc_id: str
    doc_num: str
    title: str
    url: str


class LookupUnavailableError(RuntimeError):
    """Gateway VBPL không khả dụng hoặc trả lỗi khi tra cứu."""


def _normalize_doc_num(value: str) -> str:
    """Chuẩn hóa dấu và khoảng trắng khi so số hiệu do người dùng nhập với danh mục nguồn."""
    text = unicodedata.normalize("NFC", value or "").upper()
    text = text.replace("Đ", "D").replace("Ð", "D").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", "", text)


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
    """Gọi một trang danh mục qua client chung và đổi lỗi hạ tầng thành lỗi lookup."""
    try:
        return gateway.list_documents(
            keyword=keyword,
            page_size=PAGE_SIZE,
            page_number=page_number,
            sort_by="issueDate",
            sort_direction="desc",
        )
    except GatewayError as exc:
        raise LookupUnavailableError(str(exc)) from exc


def find_by_number(ref: str, client: GatewayClient | None = None) -> SourceDocument | None:
    """Tìm số hiệu đầy đủ trong danh mục; tự đối chiếu vì keyword của gateway không chính xác.

    Danh mục được phân trang theo issueDate. Hàm đi tuần tự qua các trang trả về cho đến khi tìm
    thấy số hiệu đã chuẩn hóa khớp hoàn toàn hoặc hết danh mục kết quả của gateway.
    """
    number_match = _DOC_NUM_RE.search(ref or "")
    if number_match is None:
        return None

    requested_number = number_match.group(1)
    wanted = _normalize_doc_num(requested_number)
    gateway = client or GatewayClient()
    page_number = 1
    while True:
        listing = _list_documents(gateway, keyword=requested_number, page_number=page_number)
        items = listing.get("items") or []
        for item in items:
            doc_num = str(item.get("docNum") or "")
            doc_id = str(item.get("id") or "")
            if doc_id and doc_num and _normalize_doc_num(doc_num) == wanted:
                return _source_document(item)

        total = listing.get("total")
        if (
            not items
            or len(items) < PAGE_SIZE
            or (total is not None and page_number * PAGE_SIZE >= total)
        ):
            return None
        page_number += 1


def find_by_title(ref: str, client: GatewayClient | None = None) -> SourceDocument | None:
    """Tìm theo cụm tên không dấu, lọc lại tên tại máy mình vì keyword nguồn tìm cả toàn văn."""
    needle = _normalize_title(ref)
    if len(needle) < 4:
        return None

    gateway = client or GatewayClient()
    page_number = 1
    while True:
        listing = _list_documents(gateway, keyword=ref, page_number=page_number)
        items = listing.get("items") or []
        for item in items:
            if needle in _normalize_title(str(item.get("title") or "")):
                source = _source_document(item)
                if source is not None:
                    return source

        total = listing.get("total")
        if (
            not items
            or len(items) < PAGE_SIZE
            or (total is not None and page_number * PAGE_SIZE >= total)
        ):
            return None
        page_number += 1
