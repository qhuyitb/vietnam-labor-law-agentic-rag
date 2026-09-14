"""Bản giả lập gateway để test offline, dùng chung cho các test của tầng dữ liệu."""

from __future__ import annotations

from typing import Any

from lawrag.data.api_client import DocumentNotFoundError, GatewayError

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


class FakeClient:
    """Trả payload dựng sẵn theo id; id không có sẽ ném lỗi giống hệt gateway thật."""

    def __init__(self, docs: dict[str, JsonDict], diagrams: dict[str, JsonDict] | None = None):
        self.docs = docs
        self.diagrams = diagrams or {}
        self.calls: list[tuple[str, str]] = []
        self.flaky: set[str] = set()

    def get_document(self, doc_id: str) -> JsonDict:
        self.calls.append(("doc", doc_id))
        if doc_id in self.flaky:
            raise GatewayError("HTTP 500")
        if doc_id not in self.docs:
            raise DocumentNotFoundError("HTTP 400 invalid.document.entity.not.found")
        return self.docs[doc_id]

    def get_history(self, doc_id: str) -> JsonDict:
        self.calls.append(("history", doc_id))
        return {"id": doc_id, "history": [{"content": "DATE_BH", "createdBy": "Job"}]}

    def get_diagram(self, doc_id: str) -> JsonDict:
        self.calls.append(("diagram", doc_id))
        if doc_id not in self.diagrams:
            raise DocumentNotFoundError("HTTP 400")
        return self.diagrams[doc_id]
