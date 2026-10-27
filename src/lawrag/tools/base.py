"""Phần dùng chung của các tool: ngữ cảnh chạy và hợp đồng đầu ra.

Mỗi tool là một hàm thuần `tool(ctx, input) -> output`, đầu vào và đầu ra là pydantic model. Node
`agent_retrieve` bọc chúng thành tool của LangChain; test gọi thẳng hàm với SQLite và retriever giả.

Hợp đồng đầu ra (CLAUDE.md, `tools/README.md`): mọi đoạn điều luật trả về là một `Passage` mang
`doc_id`, số hiệu, vị trí điều khoản, nguyên văn và trạng thái hiệu lực. Tool tìm kiếm (từ chunk
trong Qdrant) và tool tra cứu (từ PostgreSQL) cùng trả `Passage`, cùng một chuỗi trích dẫn hiển thị,
để node `verify_citations` đối chiếu mọi trích dẫn theo một cách.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, object_session

from lawrag.docnum import normalize_doc_num
from lawrag.processing.definitions import normalize_term
from lawrag.retrieval.hit import Hit
from lawrag.schemas import Chunk
from lawrag.storage.models import Article, Clause, Document

if TYPE_CHECKING:
    from lawrag.retrieval.retriever import Retriever
    from lawrag.vbpl.client import GatewayClient

_ROMAN_RE = re.compile(r"^[IVXLC]+$")
LIVE_EFFECTS = ("in_force", "expired_partial")


class ToolUnavailableError(RuntimeError):
    """Tool cần một tài nguyên chưa được cấu hình. Thông báo nói rõ phải chạy gì để có nó."""


@dataclass
class ToolContext:
    """Tài nguyên các tool dùng chung trong một lần chạy Agent.

    `engine` trỏ PostgreSQL (SQLite trong test), `retriever` là Qdrant kèm mô hình, `gateway` gọi
    nguồn VBPL. Tool chỉ cần tài nguyên nào thì mới dùng tài nguyên đó.
    Bảng tra số hiệu và tên dựng một lần khi cần: kho chỉ vài nghìn văn bản, giữ trong bộ nhớ rẻ hơn
    chuẩn hóa ngay trong câu SQL (SQLite cũng không hạ chữ hoa có dấu được).
    """

    engine: Engine | None = None
    retriever: Retriever | None = None
    gateway: GatewayClient | None = None
    _doc_nums: dict[str, list[str]] | None = field(default=None, init=False, repr=False)
    _titles: list[tuple[str, str, bool]] | None = field(default=None, init=False, repr=False)

    def require_engine(self) -> Engine:
        if self.engine is None:
            raise ToolUnavailableError(
                "chưa có cơ sở dữ liệu: đặt POSTGRES_DSN, chạy make up && make migrate && make load-db"
            )
        return self.engine

    def require_retriever(self) -> Retriever:
        if self.retriever is None:
            raise ToolUnavailableError(
                "chưa có retriever: cần Qdrant đã nạp chỉ mục (make data-pull) và gói models"
            )
        return self.retriever

    def doc_ids_for(self, doc_num: str) -> list[str]:
        """doc_id của mọi văn bản có số hiệu này, so theo dạng chuẩn hóa."""
        self._load_indexes()
        assert self._doc_nums is not None
        return list(self._doc_nums.get(normalize_doc_num(doc_num), []))

    def doc_nums_starting(self, prefix: str) -> dict[str, list[str]]:
        """Số hiệu chuẩn hóa bắt đầu bằng `prefix/` ("145/2020" → "145/2020/NĐ-CP"...)."""
        self._load_indexes()
        assert self._doc_nums is not None
        key = normalize_doc_num(prefix) + "/"
        return {k: v for k, v in self._doc_nums.items() if k.startswith(key)}

    def doc_ids_by_title(self, name: str) -> tuple[list[str], list[str]]:
        """Văn bản có tên khớp `name`, so không dấu, không phân biệt hoa thường.

        Trả hai nhóm: tên **bắt đầu** bằng `name` ("Bộ luật Lao động số 45/2019/QH14"), và tên chỉ
        **chứa** `name` ("Nghị định ... hướng dẫn Bộ luật Lao động"). Người hỏi "Bộ luật Lao động"
        muốn nhóm đầu; nhóm sau chỉ dùng khi nhóm đầu rỗng.
        """
        self._load_indexes()
        assert self._titles is not None
        needle = normalize_term(name)
        if len(needle) < 4:  # quá ngắn thì khớp gần như mọi văn bản
            return [], []
        prefix = [doc_id for doc_id, title, _ in self._titles if title.startswith(needle)]
        contains = [
            doc_id
            for doc_id, title, _ in self._titles
            if needle in title and not title.startswith(needle)
        ]
        return prefix, contains

    def is_live(self, doc_id: str) -> bool:
        self._load_indexes()
        assert self._titles is not None
        return any(d == doc_id and live for d, _, live in self._titles)

    def _load_indexes(self) -> None:
        if self._doc_nums is not None:
            return
        nums: dict[str, list[str]] = {}
        titles: list[tuple[str, str, bool]] = []
        with Session(self.require_engine()) as session:
            rows = session.execute(
                select(
                    Document.doc_id,
                    Document.doc_num,
                    Document.title,
                    Document.eff_effect,
                    Document.superseded_by_doc_id,
                )
            )
            for doc_id, doc_num, title, effect, superseded in rows:
                if doc_num:
                    nums.setdefault(normalize_doc_num(doc_num), []).append(doc_id)
                live = effect in LIVE_EFFECTS and superseded is None
                titles.append((doc_id, normalize_term(title or ""), live))
        self._doc_nums = {k: sorted(v) for k, v in nums.items()}
        self._titles = titles


class DocumentInfo(BaseModel):
    """Thông tin cấp văn bản, gồm hiệu lực theo nguồn và theo suy luận của pipeline."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str
    doc_num: str | None
    title: str
    doc_type: str | None = None
    agency_name: str | None = None
    issue_date: date | None = None
    eff_from: date | None = None
    eff_to: date | None = None
    # Ngày hết hiệu lực suy từ văn bản thay trực tiếp khi nguồn để trống `eff_to`, và văn bản đó
    eff_to_inferred: date | None = None
    eff_to_inferred_by: str | None = None
    # Văn bản thay trực tiếp (khác `superseded_by_doc_id` là văn bản cuối chuỗi thay thế)
    replaced_directly_by_doc_id: str | None = None
    # Hiệu lực nguồn ghi: mã gốc, tên và nghĩa quy chuẩn (in_force, expired_partial...)
    eff_status_code: str | None = None
    eff_status_name: str | None = None
    eff_effect: str | None = None
    # Có giá trị khi pipeline kiểm được văn bản đã bị văn bản khác thay thế, dù nguồn vẫn ghi còn
    superseded_by_doc_id: str | None = None
    superseded_by_doc_num: str | None = None
    validity_conflict: bool = False
    validity_conflict_note: str | None = None
    # Cảnh báo hiệu lực không đủ chắc để loại (processing/validity.validity_hints)
    validity_hint: str | None = None
    source_url: str | None = None

    @property
    def is_live(self) -> bool:
        return self.superseded_by_doc_id is None and self.eff_effect in LIVE_EFFECTS

    @classmethod
    def from_row(cls, doc: Document) -> DocumentInfo:
        session = object_session(doc)
        replacer = (
            session.get(Document, doc.superseded_by_doc_id)
            if session is not None and doc.superseded_by_doc_id
            else None
        )
        return cls(
            doc_id=doc.doc_id,
            doc_num=doc.doc_num,
            title=doc.title,
            doc_type=doc.doc_type,
            agency_name=doc.agency_name,
            issue_date=doc.issue_date,
            eff_from=doc.eff_from,
            eff_to=doc.eff_to,
            eff_to_inferred=doc.eff_to_inferred,
            eff_to_inferred_by=doc.eff_to_inferred_by,
            replaced_directly_by_doc_id=doc.replaced_directly_by_doc_id,
            eff_status_code=doc.eff_status_code,
            eff_status_name=doc.eff_status_name,
            eff_effect=doc.eff_effect,
            superseded_by_doc_id=doc.superseded_by_doc_id,
            superseded_by_doc_num=replacer.doc_num if replacer else None,
            validity_conflict=doc.validity_conflict,
            validity_conflict_note=readable_note(session, doc.validity_conflict_note),
            validity_hint=doc.validity_hint,
            source_url=doc.source_url,
        )


# Danh sách id văn bản trong ngoặc của ghi chú mâu thuẫn (`processing/validity.check_conflicts`)
_NOTE_IDS_RE = re.compile(r"\((\d+(?:, \d+)*)\)")


def readable_note(session: Session | None, note: str | None) -> str | None:
    """Ghi chú mâu thuẫn hiệu lực với id văn bản đổi thành số hiệu.

    Ghi chú do `processing/validity.check_conflicts` sinh cho người duyệt nên dùng id nội bộ
    ("đã có văn bản bãi bỏ hoặc thay thế (139094)"). Agent đọc thấy id thì dùng nó làm `ref` và đoán
    sai (lượt q3-12 ngày 26/10). Id không có trong kho thì giữ nguyên.
    """
    if not note or session is None:
        return note

    def replace(match: re.Match[str]) -> str:
        names = []
        for doc_id in match.group(1).split(", "):
            doc = session.get(Document, doc_id)
            names.append(doc.doc_num if doc is not None and doc.doc_num else doc_id)
        return f"({', '.join(names)})"

    return _NOTE_IDS_RE.sub(replace, note)


def citation_text(
    doc_title: str,
    doc_num: str | None,
    article_number: str | None,
    clause_number: str | None,
    *,
    unit: str = "article",
    appendix_label: str | None = None,
) -> str:
    """Chuỗi trích dẫn hiển thị, cùng định dạng với `Chunk.citation`."""
    parts: list[str] = []
    if appendix_label:
        parts.append(appendix_label)
    if clause_number:
        parts.append(f"{'Khoản' if unit == 'article' else 'Điểm'} {clause_number}")
    if article_number:
        parts.append(f"{'Mục' if unit == 'section' else 'Điều'} {article_number}")
    parts.append(doc_title if not doc_num else f"{doc_title} {doc_num}")
    return " ".join(parts)


class Passage(BaseModel):
    """Một đoạn điều luật trả về cho Agent, đủ trường để trích dẫn và để kiểm trích dẫn.

    `passage_id` là chunk_id khi đến từ Qdrant, là article_id/clause_id khi đến từ PostgreSQL; hai
    loại id cùng dạng (`139264:25`, `139264:25:2`) nên trích dẫn từ hai nguồn đối chiếu như nhau.
    """

    model_config = ConfigDict(extra="forbid")

    passage_id: str
    doc_id: str
    doc_num: str | None = None
    doc_title: str
    doc_type: str | None = None
    level: str = "article"  # article | clause | appendix
    article_number: str | None = None
    article_title: str | None = None
    clause_number: str | None = None
    citation: str
    context_string: str = ""
    text: str
    # Hiệu lực cấp văn bản (nguồn ghi) và hiệu lực riêng của Điều/Khoản (None là theo văn bản)
    eff_effect: str | None = None
    article_eff_effect: str | None = None
    repealed_by_doc_id: str | None = None
    superseded_by_doc_id: str | None = None
    expired_clauses: list[str] = Field(default_factory=list)
    validity_conflict: bool = False
    validity_hint: str | None = None
    issue_date: date | None = None
    eff_from: date | None = None
    eff_to: date | None = None
    # Suy từ văn bản thay trực tiếp khi nguồn để trống `eff_to` (processing/validity.inferred_eff_to)
    eff_to_inferred: date | None = None
    source_url: str | None = None
    score: float | None = None
    # Tiêu đề/tóm tắt máy sinh cho Điều không có tên (PR #60). Chỉ để dựng `rerank_text`, không
    # bao giờ là chữ của luật: không đưa vào prompt sinh câu trả lời, không dùng làm trích dẫn.
    generated_title: str | None = None
    generated_summary: str | None = None

    @property
    def eff_end(self) -> date | None:
        """Ngày hết hiệu lực dùng để lọc theo thời điểm: của nguồn, nguồn để trống thì ngày suy ra."""
        return self.eff_to or self.eff_to_inferred

    @property
    def effective_status(self) -> str | None:
        """Hiệu lực áp cho chính đoạn này: cấp Điều/Khoản nếu có, không thì cấp văn bản."""
        return self.article_eff_effect or self.eff_effect

    @property
    def rerank_text(self) -> str:
        """Chuỗi đem chấm rerank, dựng giống hệt `Chunk.embedding_text`.

        Node rerank của graph chấm trên `Passage` chứ không trên `Chunk`, nên phải dựng lại đúng
        chuỗi mà `Retriever.search` chấm lúc tune (#57); test kiểm hai chuỗi trùng nhau.
        """
        parts = [self.context_string] if self.context_string else []
        if not self.article_title and self.generated_title:
            parts.append(f"[tiêu đề tạm do máy sinh] {self.generated_title}")
        if self.generated_summary:
            parts.append(f"[tóm tắt tạm do máy sinh] {self.generated_summary}")
        parts.append(self.text)
        return "\n".join(parts).strip()

    @classmethod
    def from_chunk(cls, chunk: Chunk, score: float | None = None) -> Passage:
        meta = chunk.metadata
        return cls(
            passage_id=chunk.chunk_id,
            doc_id=chunk.doc_id,
            doc_num=meta.doc_num,
            doc_title=meta.doc_title,
            doc_type=meta.doc_type,
            level=chunk.level,
            article_number=meta.article_number,
            article_title=meta.article_title,
            clause_number=meta.clause_number,
            citation=chunk.citation,
            context_string=chunk.context_string,
            text=chunk.text,
            eff_effect=meta.eff_effect,
            article_eff_effect=meta.article_eff_effect,
            repealed_by_doc_id=meta.repealed_by_doc_id,
            superseded_by_doc_id=meta.superseded_by_doc_id,
            expired_clauses=list(meta.expired_clauses),
            validity_conflict=meta.validity_conflict,
            validity_hint=meta.validity_hint,
            issue_date=meta.issue_date,
            eff_from=meta.eff_from,
            eff_to=meta.eff_to,
            eff_to_inferred=meta.eff_to_inferred,
            source_url=meta.source_url,
            generated_title=meta.generated_title,
            generated_summary=meta.generated_summary,
            score=score,
        )

    @classmethod
    def from_hit(cls, hit: Hit) -> Passage:
        score = hit.rerank_score if hit.rerank_score is not None else hit.score
        return cls.from_chunk(hit.chunk, score=score)

    @classmethod
    def from_article(cls, doc: Document, article: Article) -> Passage:
        unit = "section" if article.number and _ROMAN_RE.match(article.number) else "article"
        expired = sorted(
            (c.number for c in article.clauses if c.number and c.eff_effect),
            key=lambda n: (len(n), n),
        )
        return cls(
            passage_id=article.article_id,
            level="article",
            article_number=article.number,
            article_title=article.title,
            citation=citation_text(doc.title, doc.doc_num, article.number, None, unit=unit),
            context_string=article.context_string,
            text=article.text,
            article_eff_effect=article.eff_effect,
            repealed_by_doc_id=article.repealed_by_doc_id,
            expired_clauses=expired,
            generated_title=article.generated_title,
            generated_summary=article.generated_summary,
            **_doc_fields(doc),
        )

    @classmethod
    def from_clause(cls, doc: Document, article: Article, clause: Clause) -> Passage:
        unit = "section" if article.number and _ROMAN_RE.match(article.number) else "article"
        return cls(
            passage_id=clause.clause_id,
            level="clause",
            article_number=article.number,
            article_title=article.title,
            clause_number=clause.number,
            citation=citation_text(
                doc.title, doc.doc_num, article.number, clause.number, unit=unit
            ),
            context_string=article.context_string,
            text=clause.text,
            article_eff_effect=clause.eff_effect or article.eff_effect,
            repealed_by_doc_id=article.repealed_by_doc_id,
            generated_title=article.generated_title,
            generated_summary=article.generated_summary,
            **_doc_fields(doc),
        )


def _doc_fields(doc: Document) -> dict:
    return {
        "doc_id": doc.doc_id,
        "doc_num": doc.doc_num,
        "doc_title": doc.title,
        "doc_type": doc.doc_type,
        "eff_effect": doc.eff_effect,
        "superseded_by_doc_id": doc.superseded_by_doc_id,
        "validity_conflict": doc.validity_conflict,
        "validity_hint": doc.validity_hint,
        "issue_date": doc.issue_date,
        "eff_from": doc.eff_from,
        "eff_to": doc.eff_to,
        "eff_to_inferred": doc.eff_to_inferred,
        "source_url": doc.source_url,
    }
