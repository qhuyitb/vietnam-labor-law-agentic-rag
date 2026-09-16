"""Tool `get_related_documents`: đi theo quan hệ văn bản. Đây là trục của multi-hop.

Cạnh trong `doc_relations` đã chuẩn hóa: `source` là văn bản tác động, `target` là văn bản bị
tác động. Nên với một luật, chiều `in` mã 9 là danh sách nghị định, thông tư hướng dẫn nó; với
một nghị định, chiều `out` mã 9 là luật mà nó hướng dẫn. Tên quan hệ ở đây là nhóm mã, tra từ
`vbpl/vocab.py`, không tự đặt.

Văn bản liên quan có thể **chưa nạp vào kho** (chỉ có cạnh, không có dòng `documents`); khi đó
`in_corpus=False` và chỉ có id, để Agent biết mà gọi `check_source` hoặc nói rõ kho còn thiếu.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from lawrag.storage.models import DocRelation, Document
from lawrag.tools.base import ToolContext
from lawrag.tools.documents import DocumentInfo, resolve_document

Relation = Literal[
    "guidance",
    "amendment",
    "replacement",
    "repeal",
    "suspension",
    "consolidation",
    "citation",
    "all",
]
Direction = Literal["in", "out", "both"]

RELATION_CODES: dict[str, frozenset[int] | None] = {
    "guidance": frozenset({9}),
    "amendment": frozenset({10}),
    "replacement": frozenset({12}),
    "repeal": frozenset({1}),
    "suspension": frozenset({5, 11}),
    "consolidation": frozenset({7}),
    "citation": frozenset({3, 4, 8, 14}),
    "all": None,
}


class RelatedDoc(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    doc_num: str | None = None
    title: str | None = None
    doc_type: str | None = None
    eff_effect: str | None = None
    in_corpus: bool
    relation_code: int
    label_vi: str
    direction: Literal["in", "out"] = Field(
        description="in: văn bản này tác động lên ref; out: ref tác động lên văn bản này"
    )


class GetRelatedDocumentsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str = Field(min_length=1, description="văn bản gốc: id, số hiệu hoặc tên")
    relation: Relation = Field(
        default="all",
        description="guidance: hướng dẫn thi hành; amendment: sửa đổi bổ sung; replacement: thay "
        "thế; repeal: bãi bỏ; suspension: đình chỉ / tạm ngưng; consolidation: hợp nhất; "
        "citation: căn cứ, dẫn chiếu; all: mọi quan hệ",
    )
    direction: Direction = Field(
        default="both", description="in: văn bản tác động lên ref; out: ref tác động lên; both"
    )
    limit: int = Field(default=30, ge=1, le=100)


class GetRelatedDocumentsResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    found: bool
    document: DocumentInfo | None = None
    related: list[RelatedDoc] = Field(default_factory=list)
    candidates: list[DocumentInfo] = Field(default_factory=list)
    message: str


def related_docs(
    session: Session,
    doc_id: str,
    *,
    codes: frozenset[int] | None,
    direction: Direction,
    limit: int = 100,
) -> list[RelatedDoc]:
    out: list[RelatedDoc] = []
    wanted: list[tuple[Literal["in", "out"], object]] = []
    if direction in ("in", "both"):
        wanted.append(("in", DocRelation.target_doc_id == doc_id))
    if direction in ("out", "both"):
        wanted.append(("out", DocRelation.source_doc_id == doc_id))

    for dirn, cond in wanted:
        stmt = select(DocRelation).where(cond)
        if codes is not None:
            stmt = stmt.where(DocRelation.reference_type.in_(sorted(codes)))
        for rel in session.scalars(stmt.order_by(DocRelation.reference_type, DocRelation.id)):
            other_id = rel.source_doc_id if dirn == "in" else rel.target_doc_id
            other = session.get(Document, other_id)
            out.append(
                RelatedDoc(
                    doc_id=other_id,
                    doc_num=other.doc_num if other else None,
                    title=other.title if other else None,
                    doc_type=other.doc_type if other else None,
                    eff_effect=other.eff_effect if other else None,
                    in_corpus=other is not None,
                    relation_code=rel.reference_type,
                    label_vi=rel.label_vi,
                    direction=dirn,
                )
            )
            if len(out) >= limit:
                return out
    return out


def get_related_documents(
    ctx: ToolContext, inp: GetRelatedDocumentsInput
) -> GetRelatedDocumentsResult:
    with ctx.session() as session:
        doc, candidates = resolve_document(session, inp.ref)
        if doc is None:
            infos = [DocumentInfo.from_row(c) for c in candidates]
            message = (
                "nhiều văn bản khớp, chọn một trong candidates"
                if infos
                else f"không thấy văn bản {inp.ref!r} trong kho"
            )
            return GetRelatedDocumentsResult(found=False, candidates=infos, message=message)

        related = related_docs(
            session,
            doc.doc_id,
            codes=RELATION_CODES[inp.relation],
            direction=inp.direction,
            limit=inp.limit,
        )
        missing = sum(1 for r in related if not r.in_corpus)
        message = f"{len(related)} văn bản liên quan"
        if missing:
            message += f", trong đó {missing} chưa nạp vào kho (chỉ có id)"
        return GetRelatedDocumentsResult(
            found=True, document=DocumentInfo.from_row(doc), related=related, message=message
        )
