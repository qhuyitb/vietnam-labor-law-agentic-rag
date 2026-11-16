"""Quản lý văn bản pháp luật (AD04): xem danh sách, xem chi tiết, ngừng sử dụng và dùng lại.

Văn bản luôn lấy từ vbpl.vn qua pipeline (`make crawl`, `process`, `index`, `load-db`); mọi bảng kho
tri thức được dựng lại từ `data/raw` ở mỗi lần nạp, nên ở đây **không có chỗ sửa chữ của luật**.
"Ngừng sử dụng" ghi vào bảng vận hành `disabled_documents` (pipeline không đụng), node
`filter_validity` bỏ đoạn của văn bản đó ở câu hỏi kế tiếp, không cần đánh chỉ mục lại. "Thêm" và
"cập nhật" văn bản (lấy lại nội dung từ vbpl.vn rồi nạp) thuộc nghiệp vụ AD05, chưa làm.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, delete, func, or_, select
from sqlalchemy.orm import Session

from lawrag.api.audit import log_action
from lawrag.api.auth import AdminUser, require_admin
from lawrag.api.deps import LIKE_ESCAPE, like_pattern, runtime_of
from lawrag.api.runtime import ServiceError, raise_mapped
from lawrag.storage.models import (
    Article,
    Clause,
    DisabledDocument,
    DocRelation,
    Document,
    ExternalDocument,
)

# Số quan hệ văn bản trả về trong trang chi tiết; tổng số vẫn có ở `relation_total`
MAX_RELATIONS = 100

# Thứ tự trước khi cắt `MAX_RELATIONS` (review #133 W8): Bộ luật Lao động có 272 quan hệ, xếp theo id
# thì 89/100 dòng đầu là "Căn cứ ban hành" và các nghị định hướng dẫn bị cắt mất. Quan hệ làm đổi nội
# dung hay hiệu lực (hướng dẫn, sửa đổi, thay thế, bãi bỏ...) lên trước, dẫn chiếu và căn cứ xuống
# cuối. Mã là `referenceType` của vbpl (`vbpl.vocab.REFERENCE_TYPES`); mã không có ở đây xếp sau cùng.
RELATION_PRIORITY: tuple[int, ...] = (9, 10, 12, 1, 5, 11, 6, 7, 8, 14, 4, 2, 3)

router = APIRouter(prefix="/admin/documents", tags=["admin"], dependencies=[Depends(require_admin)])


class DocumentOut(BaseModel):
    doc_id: str
    doc_num: str | None
    title: str
    doc_type: str | None
    issue_date: date | None
    eff_effect: str | None
    eff_status_name: str | None
    validity_conflict: bool
    source_url: str | None
    # Quản trị viên đã cho ngừng sử dụng: truy xuất bỏ qua văn bản này
    disabled: bool
    disabled_at: datetime | None
    disabled_reason: str | None


class DocumentPage(BaseModel):
    items: list[DocumentOut]
    total: int
    page: int
    page_size: int


class RelationOut(BaseModel):
    # out: văn bản này tác động lên văn bản kia (sửa đổi, thay thế, hướng dẫn...); in: ngược lại
    direction: Literal["out", "in"]
    label: str
    group: str
    other_doc_id: str
    other_doc_num: str | None
    other_title: str | None
    # Văn bản kia có trong kho không (ngoài kho thì chỉ có tên lấy từ sơ đồ của vbpl)
    in_corpus: bool


class DocumentDetail(DocumentOut):
    agency_name: str | None
    eff_status_code: str | None
    eff_from: date | None
    eff_to: date | None
    eff_to_inferred: date | None
    validity_conflict_note: str | None
    validity_hint: str | None
    superseded_by_doc_id: str | None
    replaced_directly_by_doc_id: str | None
    is_consolidated: bool
    articles: int
    clauses: int
    relations: list[RelationOut]
    relation_total: int
    updated_at: datetime | None


class DisableRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)


def _out(doc: Document, disabled: DisabledDocument | None) -> DocumentOut:
    return DocumentOut(
        doc_id=doc.doc_id,
        doc_num=doc.doc_num,
        title=doc.title,
        doc_type=doc.doc_type,
        issue_date=doc.issue_date,
        eff_effect=doc.eff_effect,
        eff_status_name=doc.eff_status_name,
        validity_conflict=doc.validity_conflict,
        source_url=doc.source_url,
        disabled=disabled is not None,
        disabled_at=disabled.disabled_at if disabled else None,
        disabled_reason=disabled.reason if disabled else None,
    )


@router.get("", response_model=DocumentPage)
def list_documents(
    request: Request,
    q: str | None = Query(None, max_length=200, description="tìm trong số hiệu hoặc tên văn bản"),
    doc_type: str | None = Query(None, max_length=80),
    eff_effect: str | None = Query(
        None, max_length=40, description="ví dụ in_force, expired_total"
    ),
    disabled: bool | None = Query(None, description="true: chỉ văn bản đang ngừng sử dụng"),
    conflict: bool | None = Query(None, description="true: chỉ văn bản có cờ mâu thuẫn hiệu lực"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> DocumentPage:
    """Văn bản trong kho, ban hành mới nhất trước."""
    stmt = select(Document, DisabledDocument).outerjoin(
        DisabledDocument, DisabledDocument.doc_id == Document.doc_id
    )
    if q and q.strip():
        needle = like_pattern(q)
        stmt = stmt.where(
            or_(
                func.lower(Document.doc_num).like(needle, escape=LIKE_ESCAPE),
                func.lower(Document.title).like(needle, escape=LIKE_ESCAPE),
            )
        )
    if doc_type:
        stmt = stmt.where(Document.doc_type == doc_type)
    if eff_effect:
        stmt = stmt.where(Document.eff_effect == eff_effect)
    if disabled is not None:
        stmt = stmt.where(
            DisabledDocument.doc_id.is_not(None) if disabled else DisabledDocument.doc_id.is_(None)
        )
    if conflict is not None:
        stmt = stmt.where(Document.validity_conflict.is_(conflict))
    try:
        with Session(runtime_of(request).engine) as db:
            total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
            rows = db.execute(
                stmt.order_by(Document.issue_date.desc().nulls_last(), Document.doc_id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
            items = [_out(doc, dis) for doc, dis in rows]
    except Exception as exc:
        raise_mapped(exc)
    return DocumentPage(items=items, total=total, page=page, page_size=page_size)


def _relations(db: Session, doc_id: str) -> tuple[list[RelationOut], int]:
    where = or_(DocRelation.source_doc_id == doc_id, DocRelation.target_doc_id == doc_id)
    total = db.scalar(select(func.count()).select_from(DocRelation).where(where)) or 0
    edges = list(
        db.scalars(
            select(DocRelation)
            .where(where)
            .order_by(
                case(
                    {code: i for i, code in enumerate(RELATION_PRIORITY)},
                    value=DocRelation.reference_type,
                    else_=len(RELATION_PRIORITY),
                ),
                DocRelation.id,
            )
            .limit(MAX_RELATIONS)
        )
    )
    others = {e.target_doc_id if e.source_doc_id == doc_id else e.source_doc_id for e in edges}
    known = {d.doc_id: d for d in db.scalars(select(Document).where(Document.doc_id.in_(others)))}
    external = {
        x.doc_id: x
        for x in db.scalars(select(ExternalDocument).where(ExternalDocument.doc_id.in_(others)))
    }
    out = []
    for e in edges:
        outgoing = e.source_doc_id == doc_id
        other = e.target_doc_id if outgoing else e.source_doc_id
        doc, ext = known.get(other), external.get(other)
        out.append(
            RelationOut(
                direction="out" if outgoing else "in",
                label=e.label_vi,
                group=e.group,
                other_doc_id=other,
                other_doc_num=doc.doc_num if doc else (ext.doc_num if ext else None),
                other_title=doc.title if doc else (ext.name if ext else None),
                in_corpus=doc is not None,
            )
        )
    return out, total


@router.get("/{doc_id}", response_model=DocumentDetail)
def get_document(doc_id: str, request: Request) -> DocumentDetail:
    """Chi tiết một văn bản: hiệu lực, cờ mâu thuẫn, số Điều/Khoản, quan hệ với văn bản khác."""
    try:
        with Session(runtime_of(request).engine) as db:
            doc = db.get(Document, doc_id)
            if doc is None:
                raise ServiceError(404, "không tìm thấy văn bản trong kho")
            relations, relation_total = _relations(db, doc_id)
            return DocumentDetail(
                **_out(doc, db.get(DisabledDocument, doc_id)).model_dump(),
                agency_name=doc.agency_name,
                eff_status_code=doc.eff_status_code,
                eff_from=doc.eff_from,
                eff_to=doc.eff_to,
                eff_to_inferred=doc.eff_to_inferred,
                validity_conflict_note=doc.validity_conflict_note,
                validity_hint=doc.validity_hint,
                superseded_by_doc_id=doc.superseded_by_doc_id,
                replaced_directly_by_doc_id=doc.replaced_directly_by_doc_id,
                is_consolidated=doc.is_consolidated,
                articles=db.scalar(
                    select(func.count()).select_from(Article).where(Article.doc_id == doc_id)
                )
                or 0,
                clauses=db.scalar(
                    select(func.count()).select_from(Clause).where(Clause.doc_id == doc_id)
                )
                or 0,
                relations=relations,
                relation_total=relation_total,
                updated_at=doc.updated_at,
            )
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)


@router.post("/{doc_id}/disable", response_model=DocumentOut)
def disable_document(
    doc_id: str, request: Request, admin: AdminUser, body: DisableRequest | None = None
) -> DocumentOut:
    """Ngừng sử dụng văn bản: từ câu hỏi kế tiếp, truy xuất bỏ qua mọi đoạn của nó. Đã ngừng rồi
    thì giữ nguyên lần ngừng cũ."""
    try:
        with Session(runtime_of(request).engine) as db:
            doc = db.get(Document, doc_id)
            if doc is None:
                raise ServiceError(404, "không tìm thấy văn bản trong kho")
            row = db.get(DisabledDocument, doc_id)
            if row is None:
                reason = (body.reason or "").strip() if body else ""
                row = DisabledDocument(doc_id=doc_id, reason=reason or None, disabled_by=admin.id)
                db.add(row)
                log_action(
                    db,
                    admin.id,
                    "document.disable",
                    "document",
                    doc_id,
                    label=doc.doc_num or doc.title,
                    detail=reason,
                )
                db.commit()
            return _out(doc, row)
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)


@router.post("/{doc_id}/enable", response_model=DocumentOut)
def enable_document(doc_id: str, request: Request, admin: AdminUser) -> DocumentOut:
    """Dùng lại văn bản đã ngừng sử dụng; có tác dụng từ câu hỏi kế tiếp. Lý do ngừng cũ chuyển vào
    nhật ký thao tác trước khi xóa."""
    try:
        with Session(runtime_of(request).engine) as db:
            doc = db.get(Document, doc_id)
            if doc is None:
                raise ServiceError(404, "không tìm thấy văn bản trong kho")
            disabled = db.get(DisabledDocument, doc_id)
            if disabled is not None:
                log_action(
                    db,
                    admin.id,
                    "document.enable",
                    "document",
                    doc_id,
                    label=doc.doc_num or doc.title,
                    detail=f"lý do ngừng trước đó: {disabled.reason}" if disabled.reason else None,
                )
            db.execute(delete(DisabledDocument).where(DisabledDocument.doc_id == doc_id))
            db.commit()
            return _out(doc, None)
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)
