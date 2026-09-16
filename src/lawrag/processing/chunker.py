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
from lawrag.processing.validity import ArticleStatusRow, ValidityReport
from lawrag.schemas import Chunk, ChunkMetadata
from lawrag.vbpl.vocab import UnknownCodeError, eff_status

JsonDict = dict[str, Any]

MAX_ARTICLE_CHARS = 3000
VBPL_URL = "https://vbpl.vn/van-ban/chi-tiet/x--{doc_id}"

# Mức nặng của hiệu lực cấp Điều. Một Điều có thể dính nhiều sự kiện (bị sửa rồi bị bãi bỏ);
# khi đó lấy mức nặng nhất, vì bộ lọc truy xuất cần biết điều khoản còn dùng được hay không.
_EFFECT_SEVERITY = {"in_force": 0, "not_yet_in_force": 1, "expired_partial": 2, "expired_total": 3}


def _as_date(value: Any) -> date | None:
    if not value:
        return None
    if isinstance(value, date):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "")).date()
    except ValueError:
        return None


def names_of(items: Any) -> str | None:
    """`documentFields` / `documentMajors` là danh sách {name, ...}; nối tên bằng "; ", rỗng thì None."""
    if not isinstance(items, list):
        return None
    names = [str(i.get("name")).strip() for i in items if isinstance(i, dict) and i.get("name")]
    return "; ".join(dict.fromkeys(names)) or None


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
        fields=names_of(doc.get("documentFields")),
        majors=names_of(doc.get("documentMajors")),
        snapshot_date=_as_date(snapshot_date),
        source_url=VBPL_URL.format(doc_id=doc_id),
    )


def _more_severe(a: ArticleStatusRow | None, b: ArticleStatusRow) -> ArticleStatusRow:
    if a is None:
        return b
    return b if _EFFECT_SEVERITY.get(b.effect, -1) > _EFFECT_SEVERITY.get(a.effect, -1) else a


def validity_index(report: ValidityReport | None) -> dict[tuple[str, str | None], ArticleStatusRow]:
    """Gom sự kiện hiệu lực theo (số Điều, số Khoản), mỗi khóa giữ lại sự kiện nặng nhất.

    Chỉ nhận sự kiện có số Điều. Sự kiện suy từ cạnh văn bản sửa đổi (`source="amending_edge"`)
    biết ai tác động nhưng không biết vào Điều nào, nên cố ý bỏ qua ở đây: gán nó cho mọi Điều sẽ
    đánh dấu sai cả văn bản, mà trạng thái cấp văn bản thì `eff_status_code` đã mang rồi.
    """
    index: dict[tuple[str, str | None], ArticleStatusRow] = {}
    for row in report.statuses if report else []:
        if not row.article_number:
            continue
        key = (row.article_number, row.clause_number)
        index[key] = _more_severe(index.get(key), row)
    return index


def article_validity(
    index: dict[tuple[str, str | None], ArticleStatusRow],
    article_number: str | None,
    clause_number: str | None = None,
) -> ArticleStatusRow | None:
    """Sự kiện áp cho một chunk: ưu tiên sự kiện ghi đúng Khoản, không có thì lấy sự kiện cấp Điều.

    Một sự kiện ghi ở cấp Điều ("bãi bỏ Điều 60") áp cho mọi Khoản của Điều đó. Ngược lại thì
    không: "bãi bỏ khoản 3 Điều 60" không nói gì về khoản 1, nên chunk của khoản 1 giữ nguyên
    trạng thái theo cấp văn bản.
    """
    if not article_number:
        return None
    if clause_number is not None:
        specific = index.get((article_number, clause_number))
        if specific is not None:
            return specific
    return index.get((article_number, None))


def context_string(doc_title: str, article: ParsedArticle) -> str:
    """Tên văn bản > Chương > Mục > Điều N. Tên điều."""
    return (
        " > ".join([doc_title, *article.context_string_parts])
        if doc_title
        else " > ".join(article.context_string_parts)
    )


def article_key(article: ParsedArticle) -> str:
    return article.number or f"idx{article.order_index}"


def chunk_document(
    parsed: ParsedDocument,
    doc: JsonDict,
    *,
    snapshot_date: str | date | None = None,
    max_article_chars: int = MAX_ARTICLE_CHARS,
    validity: ValidityReport | None = None,
) -> list[Chunk]:
    """Sinh danh sách chunk cho một văn bản đã phân tích cấu trúc.

    Truyền `validity` (kết quả `processing.validity.build_validity`) thì mỗi chunk được gắn thêm
    hiệu lực cấp Điều và cờ mâu thuẫn; để None thì các trường đó giữ nguyên mặc định, nghĩa là
    "theo cấp văn bản".
    """
    base = build_metadata(doc, snapshot_date)
    if validity is not None:
        base = base.model_copy(update={"validity_conflict": validity.has_conflict})
    index = validity_index(validity)
    chunks: list[Chunk] = []

    for article in parsed.articles:
        key = article_key(article)
        article_id = f"{parsed.doc_id}:{key}"
        ctx = context_string(base.doc_title, article)
        status = article_validity(index, article.number)
        meta = base.model_copy(
            update={
                "part_title": article.part_title,
                "chapter_title": article.chapter_title,
                "section_title": article.section_title,
                "article_number": article.number,
                "article_title": article.title or None,
                "article_eff_effect": status.effect if status else None,
                "repealed_by_doc_id": status.source_doc_id if status else None,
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
            clause_status = article_validity(index, article.number, clause.number)
            chunks.append(
                Chunk(
                    chunk_id=f"{article_id}:{clause_key}",
                    doc_id=parsed.doc_id,
                    parent_id=article_id,
                    level="clause",
                    position=article.order_index,
                    text=clause.text,
                    context_string=ctx,
                    metadata=meta.model_copy(
                        update={
                            "clause_number": clause.number,
                            "article_eff_effect": (clause_status.effect if clause_status else None),
                            "repealed_by_doc_id": (
                                clause_status.source_doc_id if clause_status else None
                            ),
                        }
                    ),
                )
            )
    return chunks
