"""Chunking phân cấp parent-child theo đề cương mục 3.1.

Quy tắc: đơn vị chunk mặc định là **một Điều**. Chỉ khi Điều dài quá ngưỡng mới tách xuống từng
Khoản, và khi đó mỗi chunk Khoản giữ `parent_id` trỏ về Điều cha để bước sinh câu trả lời lấy lại
được toàn văn Điều.

Mỗi chunk mang theo chuỗi ngữ cảnh "Tên văn bản > Chương > Mục > Điều N. Tên điều". Chuỗi này
được nối vào trước nội dung khi embedding (thuộc tính `embedding_text` của Chunk), nhưng không
trộn vào trường `text`, vì `text` là nguyên văn dùng để hiển thị và để verify_citations đối chiếu.

Ngưỡng tách tính bằng ký tự chứ không bằng token: đếm token cần tokenizer của mô hình embedding,
mà bước chunking phải chạy được khi chưa tải mô hình. Với tiếng Việt, một token của BGE-M3 rơi
vào khoảng 3 ký tự, nên ngưỡng mặc định 3000 ký tự tương đương khoảng 1000 token, còn rất xa giới
hạn 8192 của mô hình; ngưỡng này để tránh chunk quá loãng chứ không phải để tránh tràn.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from lawrag.processing.parser import ParsedArticle, ParsedDocument
from lawrag.schemas import Chunk, ChunkMetadata
from lawrag.vbpl.vocab import UnknownCodeError, eff_status

JsonDict = dict[str, Any]

MAX_ARTICLE_CHARS = 3000
VBPL_URL = "https://vbpl.vn/van-ban/chi-tiet/x--{doc_id}"


def _as_date(value: Any) -> date | None:
    if not value:
        return None
    if isinstance(value, date):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "")).date()
    except ValueError:
        return None


def build_metadata(doc: JsonDict, snapshot_date: str | date | None = None) -> ChunkMetadata:
    """Dựng phần metadata dùng chung cho mọi chunk của một văn bản."""
    status = doc.get("effStatus") or {}
    code = status.get("code") if isinstance(status, dict) else None
    try:
        effect = eff_status(code).effect if code else None
    except UnknownCodeError:
        effect = None
    doc_type = doc.get("docType") or {}
    doc_id = str(doc.get("id") or "")
    return ChunkMetadata(
        doc_id=doc_id,
        doc_num=doc.get("docNum"),
        doc_title=doc.get("title") or "",
        doc_type=doc_type.get("name") if isinstance(doc_type, dict) else doc_type,
        agency_name=doc.get("agencyName"),
        issue_date=_as_date(doc.get("issueDate")),
        eff_from=_as_date(doc.get("effFrom")),
        eff_to=_as_date(doc.get("effTo")),
        eff_status_code=code,
        eff_effect=effect,
        snapshot_date=_as_date(snapshot_date),
        source_url=VBPL_URL.format(doc_id=doc_id),
    )


def context_string(doc_title: str, article: ParsedArticle) -> str:
    """Tên văn bản > Chương > Mục > Điều N. Tên điều."""
    return (
        " > ".join([doc_title, *article.context_string_parts])
        if doc_title
        else " > ".join(article.context_string_parts)
    )


def _article_key(article: ParsedArticle) -> str:
    return article.number or f"idx{article.order_index}"


def chunk_document(
    parsed: ParsedDocument,
    doc: JsonDict,
    *,
    snapshot_date: str | date | None = None,
    max_article_chars: int = MAX_ARTICLE_CHARS,
) -> list[Chunk]:
    """Sinh danh sách chunk cho một văn bản đã phân tích cấu trúc."""
    base = build_metadata(doc, snapshot_date)
    chunks: list[Chunk] = []

    for article in parsed.articles:
        key = _article_key(article)
        article_id = f"{parsed.doc_id}:{key}"
        ctx = context_string(base.doc_title, article)
        meta = base.model_copy(
            update={
                "part_title": article.part_title,
                "chapter_title": article.chapter_title,
                "section_title": article.section_title,
                "article_number": article.number,
                "article_title": article.title or None,
            }
        )

        # Điều ngắn hoặc không tách được thành Khoản: giữ nguyên một chunk cho cả Điều
        if len(article.text) <= max_article_chars or not article.clauses:
            chunks.append(
                Chunk(
                    chunk_id=article_id,
                    doc_id=parsed.doc_id,
                    level="article",
                    position=article.order_index,
                    text=article.text,
                    context_string=ctx,
                    metadata=meta,
                )
            )
            continue

        # Điều dài: tách xuống Khoản, mỗi Khoản một chunk, vẫn trỏ về Điều cha
        for clause in article.clauses:
            clause_key = clause.number or f"idx{clause.order_index}"
            chunks.append(
                Chunk(
                    chunk_id=f"{article_id}:{clause_key}",
                    doc_id=parsed.doc_id,
                    parent_id=article_id,
                    level="clause",
                    position=article.order_index,
                    text=clause.text,
                    context_string=ctx,
                    metadata=meta.model_copy(update={"clause_number": clause.number}),
                )
            )
    return chunks
