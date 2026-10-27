"""Chunking phân cấp parent-child theo đề cương mục 3.1.

Quy tắc: đơn vị chunk mặc định là **một Điều**. Chỉ khi Điều dài quá ngưỡng mới tách xuống từng
Khoản, và khi đó mỗi chunk Khoản giữ `parent_id` trỏ về Điều cha để bước sinh câu trả lời lấy lại
được toàn văn Điều.

Mỗi chunk mang theo chuỗi ngữ cảnh "Tên văn bản > Chương > Mục > Điều N. Tên điều". Chuỗi này
được nối vào trước nội dung khi embedding (thuộc tính `embedding_text` của Chunk), nhưng không
trộn vào trường `text`, vì `text` là nguyên văn dùng để hiển thị và để verify_citations đối chiếu.

Đoạn dẫn của Điều bị tách xuống Khoản (chữ nằm giữa tiêu đề Điều và Khoản đầu tiên: câu dẫn, các
điểm a, b đứng trước khoản 1, đề mục "A." của văn bản cũ) thành một chunk riêng `{article_id}:dau`,
`level="clause"` nhưng không có `clause_number`, trích dẫn là cả Điều. Trước đây đoạn này không vào
chunk nào (357 Điều, khoảng 163 nghìn ký tự), chỉ còn trong toàn văn Điều ở PostgreSQL. Chunk này
không có dòng riêng trong bảng `clauses`, giống mảnh cắt an toàn `~1`; `parent_id` dẫn về Điều.

Phụ lục (parser tách ra khỏi Điều cuối) thành chunk `level="appendix"` có `appendix_label`, không
gắn số Điều. Phụ lục dài thì cắt theo ranh giới đoạn thành nhiều chunk cùng `parent_id`.

`chunk_id` phải duy nhất trong một văn bản, vì Qdrant lấy nó làm id điểm: trùng là ghi đè im
lặng. Số Điều và số Khoản có thể lặp (luật sửa đổi trích lại nhiều Điều, mỗi Điều có khoản 1, 2),
nên gặp số đã dùng thì khóa được thêm hậu tố `@<thứ tự>`.

Cắt an toàn: Điều không tách được Khoản, hoặc Khoản chứa danh mục, biểu mẫu không có tiêu đề
"Phụ lục", có thể dài hàng chục nghìn ký tự (TT 136/2020/TT-BQP một khoản 44 nghìn ký tự), vượt giới
hạn 8192 token của BGE-M3 và bị cắt cụt khi embedding. Chunk dài hơn `OVERSIZE_CHARS` (khoảng 3000
token) được cắt theo ranh giới đoạn thành các mảnh `MAX_ARTICLE_CHARS` ký tự, `chunk_id~1`, `~2`...,
`parent_id` trỏ về Điều (hoặc Khoản) gốc, để khóa trong PostgreSQL vẫn tìm lại được toàn văn. Dòng
đơn dài hơn ngưỡng được cắt tiếp theo câu (`split_long_line`), nên cả phụ lục lẫn mảnh cắt an toàn
đều không vượt `MAX_ARTICLE_CHARS`.

Ngưỡng tách tính bằng ký tự chứ không bằng token: đếm token cần tokenizer của mô hình embedding,
mà bước chunking phải chạy được khi chưa tải mô hình. Với tiếng Việt, một token của BGE-M3 rơi
vào khoảng 3 ký tự, nên ngưỡng mặc định 3000 ký tự tương đương khoảng 1000 token, còn rất xa giới
hạn 8192 của mô hình; ngưỡng này để tránh chunk quá loãng chứ không phải để tránh tràn.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from lawrag.docnum import VBPL_DOCUMENT_URL
from lawrag.processing.generated_metadata import matching_metadata
from lawrag.processing.parser import ATTACHED_LABEL, ParsedAppendix, ParsedArticle, ParsedDocument
from lawrag.processing.validity import PARTIAL_EFFECTS, ArticleStatusRow, ValidityReport
from lawrag.processing.validity_overrides import override_document_validity
from lawrag.schemas import Chunk, ChunkMetadata
from lawrag.vbpl.vocab import UnknownCodeError, eff_status

JsonDict = dict[str, Any]

MAX_ARTICLE_CHARS = 3000
OVERSIZE_CHARS = 9000
VBPL_URL = VBPL_DOCUMENT_URL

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


def build_metadata(doc: JsonDict, snapshot_date: str | date | None = None) -> ChunkMetadata:
    """Dựng phần metadata dùng chung cho mọi chunk của một văn bản."""
    doc = override_document_validity(doc)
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


def expired_clauses(
    index: dict[tuple[str, str | None], ArticleStatusRow], article_number: str | None
) -> list[str]:
    """Các Khoản của một Điều đã hết hiệu lực hoặc ngưng hẳn.

    Sự kiện mang hiệu lực "một phần" ở cấp Khoản (chỉ một Điểm chết, hoặc mã chưa kiểm chứng,
    xem `validity.provision_effect`) không tính: Khoản đó vẫn sống.
    """
    if not article_number:
        return []
    return sorted(
        {
            clause
            for (article, clause), row in index.items()
            if article == article_number and clause and row.effect not in PARTIAL_EFFECTS
        },
        key=lambda c: (len(c), c),
    )


def context_string(doc_title: str, article: ParsedArticle) -> str:
    """Tên văn bản > Chương > Mục > Điều N. Tên điều."""
    return (
        " > ".join([doc_title, *article.context_string_parts])
        if doc_title
        else " > ".join(article.context_string_parts)
    )


LEAD_KEY = "dau"


def article_lead(article: ParsedArticle) -> str:
    """Chữ đứng trước Khoản đầu tiên, bỏ dòng tiêu đề (đã nằm trong chuỗi ngữ cảnh)."""
    if not article.clauses:
        return ""
    start = article.text.find(article.clauses[0].text)
    if start < 0:
        return ""
    lines = [line for line in article.text[:start].split("\n") if line.strip()]
    if article.unit != "body":
        lines = lines[1:]
    return "\n".join(lines).strip()


def unique_key(number: str | None, order_index: int, used: set[str]) -> str:
    """Khóa theo số hiệu; số trống hoặc đã dùng thì thêm thứ tự để không trùng chunk_id.

    loader.py gọi đúng hàm này, theo cùng thứ tự, để article_id và clause_id trong PostgreSQL
    trùng chunk_id trong Qdrant.
    """
    key = number or f"idx{order_index}"
    if key in used:
        key = f"{key}@{order_index}"
    used.add(key)
    return key


_SENTENCE_END_RE = re.compile(r"(?<=[.;:!?])\s+")


def split_long_line(line: str, max_chars: int) -> list[str]:
    """Cắt một dòng dài hơn max_chars: ưu tiên ranh giới câu, câu vẫn quá dài thì cắt ở khoảng trắng."""
    if len(line) <= max_chars:
        return [line]
    parts: list[str] = []
    current = ""
    for sentence in _SENTENCE_END_RE.split(line):
        while len(sentence) > max_chars:
            cut = sentence.rfind(" ", 0, max_chars)
            cut = cut if cut > 0 else max_chars
            if current:
                parts.append(current)
                current = ""
            parts.append(sentence[:cut].rstrip())
            sentence = sentence[cut:].lstrip()
        if current and len(current) + 1 + len(sentence) > max_chars:
            parts.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        parts.append(current)
    return parts


def split_paragraphs(text: str, max_chars: int) -> list[str]:
    """Cắt text theo ranh giới đoạn, mỗi phần không quá max_chars.

    Một dòng đơn đã dài hơn max_chars (phụ lục TT 134/2021/TT-BQP: một dòng 16.377 ký tự) được cắt
    tiếp theo câu rồi theo khoảng trắng, nên không phần nào vượt max_chars.
    """
    parts: list[str] = []
    current: list[str] = []
    size = 0
    for raw_line in text.split("\n"):
        for line in split_long_line(raw_line, max_chars):
            if current and size + len(line) + 1 > max_chars:
                parts.append("\n".join(current))
                current, size = [], 0
            current.append(line)
            size += len(line) + 1
    if current:
        parts.append("\n".join(current))
    return parts


# Dòng mở đầu một Điều, kể cả Điều được trích trong ngoặc kép của luật sửa đổi ("“Điều 33. ...")
_ARTICLE_LINE_RE = re.compile(r"^[“\"']?\s*Đi[ềê]u\s+(\d+[a-zA-Z]?)\s*[.:]")


def split_at_articles(text: str) -> list[tuple[str | None, str]]:
    """Chia text tại các dòng "Điều N." (hoặc "“Điều N."): [(số Điều, đoạn)], đoạn đầu có số None."""
    segments: list[tuple[str | None, list[str]]] = [(None, [])]
    for line in text.split("\n"):
        m = _ARTICLE_LINE_RE.match(line)
        if m and segments[-1][1]:
            segments.append((m.group(1), [line]))
        else:
            if m and not segments[-1][1]:
                segments[-1] = (m.group(1), segments[-1][1])
            segments[-1][1].append(line)
    return [(number, "\n".join(lines)) for number, lines in segments if "".join(lines).strip()]


def pack_at_articles(text: str, max_chars: int) -> list[str]:
    """Mảnh không quá max_chars, cắt ưu tiên tại ranh giới Điều được trích, rồi mới theo đoạn.

    Luật sửa đổi trích nguyên một chương trong ngoặc kép (Luật 35/2018/QH14: một Khoản 26 nghìn
    ký tự): mỗi mảnh nên là trọn một hay vài Điều được sửa, không cắt ngang giữa một Điều.
    """
    pieces: list[str] = []
    current = ""
    for _, segment in split_at_articles(text):
        for part in split_paragraphs(segment, max_chars):
            if current and len(current) + 1 + len(part) > max_chars:
                pieces.append(current)
                current = part
            else:
                current = f"{current}\n{part}" if current else part
    if current:
        pieces.append(current)
    return pieces


def _split_oversize(chunk: Chunk) -> list[Chunk]:
    """Cắt chunk quá dài, ưu tiên ranh giới Điều được trích rồi tới đoạn; chunk vừa phải giữ nguyên."""
    if len(chunk.text) <= OVERSIZE_CHARS:
        return [chunk]
    pieces = pack_at_articles(chunk.text, MAX_ARTICLE_CHARS)
    return [
        chunk.model_copy(
            update={
                "chunk_id": f"{chunk.chunk_id}~{i}",
                "parent_id": chunk.parent_id or chunk.chunk_id,
                "text": piece,
            }
        )
        for i, piece in enumerate(pieces, start=1)
    ]


def _attached_article_chunks(
    doc_id: str,
    appendix_id: str,
    appendix: ParsedAppendix,
    base: ChunkMetadata,
    position: int,
    max_chars: int,
) -> list[Chunk] | None:
    """Văn bản ban hành kèm theo (Quy chế, Quy định) có Điều: mỗi Điều một chunk.

    Vẫn là chunk phụ lục, số Điều nằm trong `appendix_label` ("Điều 5 – QUY CHẾ ...") chứ không ở
    `article_number`, vì Điều 1–3 của văn bản kèm theo trùng số với Điều 1–3 của chính văn bản ban
    hành; ghi vào `article_number` thì trích dẫn và nhãn bộ kiểm thử sẽ lẫn hai Điều khác nhau.
    Không có Điều nào thì trả None để cắt theo đoạn như phụ lục thường.
    """
    segments = split_at_articles(appendix.text)
    if not any(number for number, _ in segments):
        return None
    title = appendix.title or appendix.label
    chunks: list[Chunk] = []
    used: set[str] = set()
    for number, segment in segments:
        key = unique_key(f"d{number}" if number else "dau", len(chunks), used)
        label = f"Điều {number} – {title}" if number else title
        heading = segment.split("\n", 1)[0] if number else title
        ctx = " > ".join(p for p in (base.doc_title, title, heading if number else None) if p)
        meta = base.model_copy(update={"appendix_label": label})
        pieces = split_paragraphs(segment, max_chars)
        for i, piece in enumerate(pieces, start=1):
            chunks.append(
                Chunk(
                    chunk_id=f"{appendix_id}:{key}" + (f"~{i}" if len(pieces) > 1 else ""),
                    doc_id=doc_id,
                    parent_id=appendix_id,
                    level="appendix",
                    position=position,
                    text=piece,
                    context_string=ctx,
                    metadata=meta,
                )
            )
    return chunks


def _appendix_chunks(
    doc_id: str,
    appendix: ParsedAppendix,
    base: ChunkMetadata,
    position: int,
    max_chars: int,
) -> list[Chunk]:
    appendix_id = f"{doc_id}:pl{appendix.order_index + 1}"
    if appendix.label == ATTACHED_LABEL:
        attached = _attached_article_chunks(
            doc_id, appendix_id, appendix, base, position, max_chars
        )
        if attached is not None:
            return attached
    heading = f"{appendix.label}. {appendix.title}" if appendix.title else appendix.label
    ctx = " > ".join(p for p in (base.doc_title, heading) if p)
    meta = base.model_copy(update={"appendix_label": appendix.label})
    pieces = split_paragraphs(appendix.text, max_chars)
    if len(pieces) == 1:
        return [
            Chunk(
                chunk_id=appendix_id,
                doc_id=doc_id,
                level="appendix",
                position=position,
                text=pieces[0],
                context_string=ctx,
                metadata=meta,
            )
        ]
    return [
        Chunk(
            chunk_id=f"{appendix_id}:{i}",
            doc_id=doc_id,
            parent_id=appendix_id,
            level="appendix",
            position=position,
            text=piece,
            context_string=ctx,
            metadata=meta,
        )
        for i, piece in enumerate(pieces, start=1)
    ]


def chunk_document(
    parsed: ParsedDocument,
    doc: JsonDict,
    *,
    snapshot_date: str | date | None = None,
    max_article_chars: int = MAX_ARTICLE_CHARS,
    validity: ValidityReport | None = None,
    generated_metadata: dict[str, dict[str, Any]] | None = None,
) -> list[Chunk]:
    """Sinh danh sách chunk cho một văn bản đã phân tích cấu trúc.

    Truyền `validity` (kết quả `processing.validity.build_validity`) thì mỗi chunk được gắn thêm
    hiệu lực cấp Điều và cờ mâu thuẫn; để None thì các trường đó giữ nguyên mặc định, nghĩa là
    "theo cấp văn bản". `generated_metadata` chỉ được ghép khi hash khớp với nguyên văn Điều.
    """
    base = build_metadata(doc, snapshot_date)
    if validity is not None:
        base = base.model_copy(
            update={
                "validity_conflict": validity.has_conflict,
                "superseded_by_doc_id": validity.superseded_by_doc_id,
                "validity_hint": "; ".join(validity.hints) or None,
                "eff_to_inferred": validity.eff_to_inferred,
                "eff_to_inferred_by": validity.eff_to_inferred_by,
            }
        )
    index = validity_index(validity)
    chunks: list[Chunk] = []
    used_articles: set[str] = set()

    for article in parsed.articles:
        key = unique_key(article.number, article.order_index, used_articles)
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
                "unit": article.unit,
                "article_eff_effect": status.effect if status else None,
                "repealed_by_doc_id": status.source_doc_id if status else None,
                "expired_clauses": expired_clauses(index, article.number),
            }
        )
        generated = (
            matching_metadata(generated_metadata or {}, article_id, article.text)
            if article.unit == "article" and not article.title.strip()
            else None
        )
        if generated:
            meta = meta.model_copy(update=generated)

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
        lead = article_lead(article)
        if lead:
            chunks.append(
                Chunk(
                    chunk_id=f"{article_id}:{LEAD_KEY}",
                    doc_id=parsed.doc_id,
                    parent_id=article_id,
                    level="clause",
                    position=article.order_index,
                    text=lead,
                    context_string=ctx,
                    metadata=meta.model_copy(update={"expired_clauses": []}),
                )
            )
        used_clauses: set[str] = set()
        for clause in article.clauses:
            clause_key = unique_key(clause.number, clause.order_index, used_clauses)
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
                            "expired_clauses": [],
                            "article_eff_effect": (clause_status.effect if clause_status else None),
                            "repealed_by_doc_id": (
                                clause_status.source_doc_id if clause_status else None
                            ),
                        }
                    ),
                )
            )

    chunks = [piece for chunk in chunks for piece in _split_oversize(chunk)]

    # Phụ lục đứng sau mọi Điều, hiệu lực theo cấp văn bản
    for appendix in parsed.appendices:
        chunks.extend(
            _appendix_chunks(
                parsed.doc_id,
                appendix,
                base,
                len(parsed.articles) + appendix.order_index,
                max_article_chars,
            )
        )
    return chunks
