"""Tool `lookup_definition`: tra thuật ngữ trong các điều "Giải thích từ ngữ".

Khớp trên `term_normalized` (bỏ dấu, chữ thường, xem `processing/definitions.py`): trước hết bằng
đúng, không có thì chứa chuỗi. `doc_id` để giới hạn trong một văn bản, vì cùng một từ có thể được
định nghĩa khác nhau ở luật và ở nghị định hướng dẫn; không giới hạn thì trả tất cả, kèm hiệu lực
của văn bản để Agent ưu tiên định nghĩa còn hiệu lực.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from lawrag.processing.definitions import normalize_term
from lawrag.storage.models import Definition, Document
from lawrag.tools.base import ToolContext
from lawrag.tools.documents import citation_for


class LookupDefinitionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    term: str = Field(min_length=2, description="thuật ngữ cần tra, ví dụ 'người lao động'")
    doc_id: str | None = Field(default=None, description="chỉ tra trong văn bản này (id)")
    limit: int = Field(default=10, ge=1, le=50)


class DefinitionInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    term: str
    definition: str
    doc_id: str
    doc_num: str | None = None
    doc_title: str | None = None
    article_number: str | None = None
    clause_number: str | None = None
    citation: str | None = None
    eff_effect: str | None = None
    exact: bool = Field(description="khớp đúng thuật ngữ hay chỉ chứa chuỗi")


class LookupDefinitionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    found: bool
    term: str
    definitions: list[DefinitionInfo] = Field(default_factory=list)
    message: str


def lookup_definition(ctx: ToolContext, inp: LookupDefinitionInput) -> LookupDefinitionResult:
    needle = normalize_term(inp.term)
    with ctx.session() as session:
        base = select(Definition)
        if inp.doc_id:
            base = base.where(Definition.doc_id == inp.doc_id)

        rows = list(session.scalars(base.where(Definition.term_normalized == needle)))
        exact = True
        if not rows:
            exact = False
            rows = list(session.scalars(base.where(Definition.term_normalized.like(f"%{needle}%"))))

        infos: list[DefinitionInfo] = []
        for row in rows:
            doc = session.get(Document, row.doc_id)
            article_number = row.article_id.split(":", 1)[1] if row.article_id else None
            infos.append(
                DefinitionInfo(
                    term=row.term,
                    definition=row.definition,
                    doc_id=row.doc_id,
                    doc_num=doc.doc_num if doc else None,
                    doc_title=doc.title if doc else None,
                    article_number=article_number,
                    clause_number=row.clause_number,
                    citation=citation_for(doc, article_number, row.clause_number) if doc else None,
                    eff_effect=doc.eff_effect if doc else None,
                    exact=exact,
                )
            )
        # Định nghĩa trong văn bản còn hiệu lực lên trước
        infos.sort(key=lambda d: (d.eff_effect not in ("in_force", "expired_partial"), d.doc_id))
        infos = infos[: inp.limit]

    if not infos:
        message = f"không có định nghĩa cho {inp.term!r} trong kho; thử search_legal với chính thuật ngữ đó"
    elif exact:
        message = f"{len(infos)} định nghĩa khớp đúng"
    else:
        message = f"không khớp đúng, {len(infos)} thuật ngữ chứa chuỗi {inp.term!r}"
    return LookupDefinitionResult(
        found=bool(infos), term=inp.term, definitions=infos, message=message
    )
