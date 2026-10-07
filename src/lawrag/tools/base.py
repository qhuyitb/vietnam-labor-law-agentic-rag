"""Phần dùng chung của các tool: ngữ cảnh chạy và hợp đồng đầu ra.

Mỗi tool là một hàm thuần `tool(ctx, input) -> output`, đầu vào và đầu ra là pydantic model. Node
`agent_retrieve` bọc chúng thành tool của LangChain; test gọi thẳng hàm với cơ sở dữ liệu SQLite.

Hợp đồng đầu ra (CLAUDE.md, `tools/README.md`): mọi điều khoản trả về đều mang `doc_id`, số hiệu, vị
trí điều khoản, nguyên văn và trạng thái hiệu lực, để node `verify_citations` đối chiếu được.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from lawrag.storage.models import Document
from lawrag.tools.refs import normalize_doc_num


@dataclass
class ToolContext:
    """Tài nguyên các tool dùng chung trong một lần chạy Agent.

    `engine` trỏ PostgreSQL (SQLite trong test). Bảng tra số hiệu dựng một lần khi cần: kho chỉ vài
    nghìn văn bản, giữ trong bộ nhớ rẻ hơn chuẩn hóa số hiệu ngay trong câu SQL.
    """

    engine: Engine
    _doc_nums: dict[str, list[str]] | None = field(default=None, init=False, repr=False)

    def doc_ids_for(self, doc_num: str) -> list[str]:
        """doc_id của mọi văn bản có số hiệu này, so theo dạng chuẩn hóa."""
        return list(self._doc_num_index().get(normalize_doc_num(doc_num), []))

    def doc_nums_starting(self, prefix: str) -> dict[str, list[str]]:
        """Số hiệu chuẩn hóa bắt đầu bằng `prefix/` ("145/2020" → "145/2020/NĐ-CP"...)."""
        key = normalize_doc_num(prefix) + "/"
        return {k: v for k, v in self._doc_num_index().items() if k.startswith(key)}

    def _doc_num_index(self) -> dict[str, list[str]]:
        if self._doc_nums is None:
            index: dict[str, list[str]] = {}
            with Session(self.engine) as session:
                for doc_id, doc_num in session.execute(select(Document.doc_id, Document.doc_num)):
                    if doc_num:
                        index.setdefault(normalize_doc_num(doc_num), []).append(doc_id)
            self._doc_nums = {k: sorted(v) for k, v in index.items()}
        return self._doc_nums


class DocumentInfo(BaseModel):
    """Thông tin cấp văn bản, gồm hiệu lực theo nguồn và theo suy luận của pipeline."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str
    doc_num: str | None
    title: str
    doc_type: str | None = None
    issue_date: date | None = None
    eff_from: date | None = None
    eff_to: date | None = None
    # Hiệu lực nguồn ghi (in_force, expired_partial, expired_total...)
    eff_effect: str | None = None
    # Có giá trị khi pipeline kiểm được văn bản đã bị văn bản khác thay thế, dù nguồn vẫn ghi còn
    superseded_by_doc_id: str | None = None
    validity_conflict_note: str | None = None
    source_url: str | None = None

    @classmethod
    def from_row(cls, doc: Document) -> DocumentInfo:
        return cls(
            doc_id=doc.doc_id,
            doc_num=doc.doc_num,
            title=doc.title,
            doc_type=doc.doc_type,
            issue_date=doc.issue_date,
            eff_from=doc.eff_from,
            eff_to=doc.eff_to,
            eff_effect=doc.eff_effect,
            superseded_by_doc_id=doc.superseded_by_doc_id,
            validity_conflict_note=doc.validity_conflict_note,
            source_url=doc.source_url,
        )


class Provision(BaseModel):
    """Một Điều hoặc một Khoản kèm nguyên văn, đủ để trích dẫn và kiểm trích dẫn."""

    model_config = ConfigDict(extra="forbid")

    provision_id: str  # article_id hoặc clause_id, cùng dạng với chunk_id
    doc_id: str
    doc_num: str | None
    article_number: str | None
    article_title: str | None = None
    clause_number: str | None = None
    context_string: str = ""
    text: str
    # Hiệu lực riêng của Điều/Khoản; None là theo văn bản
    eff_effect: str | None = None
    repealed_by_doc_id: str | None = None
