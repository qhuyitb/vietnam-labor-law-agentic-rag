"""Hàm thuần dựng nội dung hiển thị từ `AnswerResponse` và hàng đợi leo thang, để test không cần Streamlit.

Giao diện phải hiện với mỗi trích dẫn: đoạn nguyên văn, link vbpl.vn, trạng thái hiệu lực; và luôn
có cảnh báo không thay thế tư vấn pháp lý (đề cương GĐ 5).
"""

from __future__ import annotations

import csv
import io
from typing import Any

STATUS_VI = {
    "in_force": "còn hiệu lực",
    "expired_partial": "văn bản hết hiệu lực một phần",
    "expired_total": "đã hết hiệu lực",
    "not_yet_in_force": "chưa có hiệu lực",
    "suspended": "ngưng hiệu lực",
    "suspended_partial": "ngưng hiệu lực một phần",
    "obsolete": "không còn phù hợp",
}
OUTCOME_VI = {
    "answered": "Đã trả lời",
    "clarify": "Cần thêm thông tin",
    "refused": "Ngoài phạm vi",
    "no_basis": "Chưa đủ căn cứ",
}
REASON_VI = {
    "missing_document": "Thiếu văn bản trong kho",
    "retrieval_miss": "Truy xuất trượt",
    "out_of_scope": "Ngoài phạm vi",
}
LEGAL_DISCLAIMER = (
    "Hệ thống tổng hợp tự động từ văn bản pháp luật trong kho và có thể sai; không thay thế "
    "tư vấn của luật sư hoặc cơ quan có thẩm quyền."
)


def status_label(status: str | None) -> str:
    return STATUS_VI.get(status or "", status or "không rõ")


def citation_blocks(response: dict[str, Any]) -> list[dict[str, str]]:
    """Mỗi trích dẫn thành một khối: tiêu đề, nhãn hiệu lực, link, nguyên văn (đoạn được dựa vào tô đậm)."""
    blocks = []
    for c in response.get("citations", []):
        text = c.get("text") or ""
        quote = (c.get("quote") or "").strip()
        if quote and quote in text:
            text = text.replace(quote, f"**{quote}**", 1)
        blocks.append(
            {
                "title": c.get("citation", ""),
                "status": status_label(c.get("effective_status")),
                "url": c.get("source_url") or "",
                "text": text,
            }
        )
    return blocks


def step_line(step: dict[str, Any]) -> str:
    """Một dòng mô tả bước đang chạy cho khung 'đang xử lý'."""
    label = step.get("label") or step.get("node", "")
    extras = []
    if step.get("route_label"):
        extras.append(f"nhãn: {step['route_label']}")
    if step.get("tools"):
        extras.append("; ".join(step["tools"]))
    if step.get("kept") is not None:
        extras.append(f"giữ {step['kept']} đoạn")
    if step.get("level"):
        extras.append(f"mức: {step['level']}")
    if step.get("verified") is not None:
        extras.append(f"trích dẫn đúng {step['verified']}, loại {step['rejected']}")
    if step.get("outcome"):
        extras.append(OUTCOME_VI.get(step["outcome"], step["outcome"]))
    return f"**{label}**" + (f" — {'; '.join(extras)}" if extras else "")


def escalations_csv(rows: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "created_at", "reason", "question", "missing_doc_ref", "resolved"])
    for r in rows:
        writer.writerow(
            [
                r.get("id"),
                r.get("created_at"),
                REASON_VI.get(r.get("reason", ""), r.get("reason")),
                r.get("question"),
                r.get("missing_doc_ref") or "",
                "x" if r.get("resolved") else "",
            ]
        )
    return buf.getvalue()


def status_lines(status: dict[str, Any]) -> list[tuple[str, str]]:
    """Khối trạng thái kho ở đầu trang quản trị (nhãn, giá trị)."""
    chunks = status.get("chunks")
    return [
        ("Ngày snapshot", status.get("snapshot_date") or "chưa nạp"),
        ("Văn bản", str(status.get("documents", 0))),
        ("Điều", str(status.get("articles", 0))),
        ("Chunk trong Qdrant", str(chunks) if chunks is not None else "không nối được"),
        ("Văn bản mâu thuẫn hiệu lực", str(status.get("validity_conflicts", 0))),
        ("Leo thang chưa xử lý", str(status.get("escalations_open", 0))),
        (
            "LLM",
            "sẵn sàng"
            if status.get("llm_ready")
            else f"chưa: {status.get('llm_error') or 'chưa dựng'}",
        ),
    ]
