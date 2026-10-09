"""Curated corrections for known, documented VBPL validity metadata defects.

Raw gateway responses stay untouched. Keep every exception narrow, cite the legal basis in its
reason, and add a regression case when changing this list.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

JsonDict = dict[str, Any]

# Law 74/2025/QH15 replaces the former Employment Law (38/2013/QH13), as amended by
# Law 41/2024/QH15. It does not repeal the Social Insurance Law 41/2024/QH15 as a whole.
# The gateway incorrectly records both a full-document replacement edge and a full expiry.
_DOCUMENT_OVERRIDES: dict[str, dict[str, Any]] = {
    "175027": {
        "effStatus": {"code": "CHL", "name": "Còn hiệu lực"},
        "effTo": None,
    }
}

_FALSE_REPLACEMENT_EDGES = {("179273", "175027", 12)}


def override_document_validity(doc: JsonDict) -> JsonDict:
    """Return a copy with reviewed document-level validity corrections applied."""
    doc_id = str(doc.get("id") or "")
    override = _DOCUMENT_OVERRIDES.get(doc_id)
    if not override:
        return doc
    corrected = dict(doc)
    for key, value in override.items():
        if key == "effStatus" and isinstance(corrected.get(key), dict):
            status = dict(corrected[key])
            status.pop("id", None)  # gateway UUID identifies the erroneous HHL status
            corrected[key] = {**status, **deepcopy(value)}
        else:
            corrected[key] = deepcopy(value)
    return corrected


def override_corpus_effect(doc_id: str, effect: str | None) -> str | None:
    """Keep manifest-based whole-corpus checks consistent with corrected document metadata."""
    return "in_force" if str(doc_id) in _DOCUMENT_OVERRIDES else effect


def is_false_replacement_edge(source: str, target: str, code: int) -> bool:
    return (str(source), str(target), int(code)) in _FALSE_REPLACEMENT_EDGES


def is_overridden_admin_expiry(doc_id: str, row: JsonDict) -> bool:
    """Ignore only the gateway's repeated whole-document Admin expiry for Law 41/2024."""
    if str(doc_id) != "175027":
        return False
    provisions = row.get("expiryProvisions") or []
    if isinstance(provisions, str):
        provisions = [provisions]
    return (
        row.get("createdBy") == "Admin"
        and (row.get("content") or "").strip() == "HHL"
        and "Toàn bộ văn bản" in provisions
    )
