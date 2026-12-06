"""Bản giả lập gateway để test offline, dùng chung cho các test của tầng dữ liệu."""

from __future__ import annotations

from typing import Any

from lawrag.vbpl.client import DocumentNotFoundError, GatewayError

JsonDict = dict[str, Any]


def doc_payload(doc_id: str, *, articles: int = 3, status: str = "CHL", refs: int = 0) -> JsonDict:
    html = "".join(
        f'<p id="uuid-{doc_id}-{i}" class="MsoNormal prov-article"><b>Điều {i}. X</b></p>'
        for i in range(1, articles + 1)
    )
    return {
        "id": doc_id,
        "docNum": f"{doc_id}/2020/NĐ-CP",
        "title": f"Doc {doc_id}",
        "docType": {"name": "Nghị định", "code": "NĐ"},
        "agencyName": "Chính phủ",
        "issueDate": "2020-01-01T00:00:00",
        "effFrom": "2020-02-01T00:00:00",
        "effTo": None,
        "effStatus": {"code": status, "name": "x"},
        "references": [{"referenceType": 10}] * refs,
        "documentContent": {"content": html},
    }


def history_payload(doc_id: str, *contents: str) -> JsonDict:
    """Lịch sử hiệu lực giả; không truyền gì thì là một dòng ngày bắt đầu hiệu lực."""
    rows = contents or ("DATE_BH",)
    return {
        "id": doc_id,
        "history": [
            {"content": c, "createdDate": f"2026-0{i + 1}-01T00:00:00", "createdBy": "Job"}
            for i, c in enumerate(rows)
        ],
    }


class FakeClient:
    """Trả payload dựng sẵn theo id; id không có sẽ ném lỗi giống hệt gateway thật."""

    def __init__(
        self,
        docs: dict[str, JsonDict],
        diagrams: dict[str, JsonDict] | None = None,
        histories: dict[str, JsonDict] | None = None,
    ):
        self.docs = docs
        self.diagrams = diagrams or {}
        # Id nào không khai ở đây thì dùng lịch sử mặc định một dòng.
        self.histories = histories or {}
        self.calls: list[tuple[str, str]] = []
        self.flaky: set[str] = set()
        # Danh mục cho POST /doc/all, gán trực tiếp trong test
        self.catalog: list[JsonDict] = []

    def get_document(self, doc_id: str) -> JsonDict:
        self.calls.append(("doc", doc_id))
        if doc_id in self.flaky:
            raise GatewayError("HTTP 500")
        if doc_id not in self.docs:
            raise DocumentNotFoundError("HTTP 400 invalid.document.entity.not.found")
        return self.docs[doc_id]

    def get_history(self, doc_id: str) -> JsonDict:
        self.calls.append(("history", doc_id))
        if doc_id in self.flaky:
            raise GatewayError("HTTP 500")
        if doc_id in self.histories:
            return self.histories[doc_id]
        return history_payload(doc_id)

    def list_documents(
        self,
        *,
        page_size: int = 100,
        page_number: int = 1,
        sort_by: str = "issueDate",
        **_: Any,
    ) -> JsonDict:
        """POST /doc/all giả: phân trang trên `self.catalog`; sortBy=publicDate thì sắp giảm dần."""
        self.calls.append(("list", str(page_number)))
        rows = self.catalog
        if sort_by == "publicDate":
            rows = sorted(rows, key=lambda r: str(r.get("publicDate") or ""), reverse=True)
        start = (page_number - 1) * page_size
        return {
            "total": len(rows),
            "pageNumber": page_number,
            "pageSize": page_size,
            "items": rows[start : start + page_size],
        }

    def get_diagram(self, doc_id: str) -> JsonDict:
        self.calls.append(("diagram", doc_id))
        if doc_id in self.flaky:
            raise GatewayError("HTTP 500")
        if doc_id not in self.diagrams:
            raise DocumentNotFoundError("HTTP 400")
        return self.diagrams[doc_id]
