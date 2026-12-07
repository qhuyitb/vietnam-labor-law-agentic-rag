"""Schema PostgreSQL của hệ thống (SQLAlchemy 2.0).

Mười lăm bảng (mười bảng theo TODO.md GĐ 1, thêm `external_documents`, `users`, `auth_tokens`,
`messages` và `disabled_documents`), chia làm ba nhóm:

Kho tri thức (dựng lại được từ data/raw, xóa đi chạy lại pipeline là có):
    snapshots       mỗi lần thu thập một dòng, để kho nói được "dữ liệu tính đến ngày nào"
    documents       một văn bản một dòng, metadata lấy từ /doc/{id}
    articles        một Điều một dòng, kèm chuỗi ngữ cảnh Phần > Chương > Mục
    clauses         một Khoản một dòng, trỏ về Điều cha (quan hệ parent-child của chunking)
    doc_relations   cạnh quan hệ giữa hai văn bản, đã chuẩn hóa chiều
    external_documents  tên và số hiệu của văn bản ở đầu cạnh mà kho không nạp (lấy từ /diagram)
    article_status  sự kiện hiệu lực ở cấp Điều: điều nào chết, từ khi nào, do văn bản nào
    definitions     bảng thuật ngữ trích từ điều "Giải thích từ ngữ", phục vụ tool lookup_definition

Vận hành (dữ liệu sinh ra lúc chạy, không dựng lại được):
    users           tài khoản người dùng và quản trị viên (email, mật khẩu đã băm, vai trò, khóa)
    auth_tokens     token phiên đăng nhập, chỉ lưu bản băm; đăng xuất là xóa dòng
    sessions        hội thoại; có `user_id` khi người hỏi đã đăng nhập, khách thì để trống
    messages        từng lượt hỏi và trả lời của hội thoại thuộc tài khoản, để xem lại lịch sử
    query_logs      mỗi câu hỏi một dòng: outcome, số vòng lặp, số lượt gọi tool, token
    escalations     hàng đợi leo thang: câu hỏi không trả lời được, kèm ngữ cảnh và lý do
    disabled_documents  văn bản quản trị viên cho ngừng sử dụng; truy xuất bỏ qua chúng ngay

Hai quy ước xuyên suốt:
- Khóa chính của documents/articles/clauses là id chuỗi dựng từ nguồn, không dùng id tự tăng, để
  nạp lại nhiều lần không sinh bản trùng: doc_id là id gateway, article_id là `{doc_id}:{số Điều}`,
  clause_id là `{article_id}:{số Khoản}`, trùng chunk_id trong Qdrant (processing/loader.py).
- Mọi trạng thái hiệu lực lưu cả mã gốc (eff_status_code) lẫn nghĩa đã quy chuẩn (eff_effect),
  vì mã có hậu tố như HHL1P3 chưa rõ nghĩa chữ số cuối, không được tự suy diễn.
"""

from __future__ import annotations

import unicodedata
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    true,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, validates


class Base(DeclarativeBase):
    """Lớp gốc cho mọi bảng; Alembic đọc Base.metadata để sinh migration."""


# --------------------------------------------------------------------------
# Kho tri thức
# --------------------------------------------------------------------------


class Snapshot(Base):
    """Một lần thu thập dữ liệu. Mọi câu trả lời đều gắn với một snapshot cụ thể."""

    __tablename__ = "snapshots"

    snapshot_date: Mapped[date] = mapped_column(Date, primary_key=True)
    source: Mapped[str] = mapped_column(String(200), default="vbpl.vn gateway")
    document_count: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Document(Base):
    """Một văn bản quy phạm pháp luật, metadata lấy từ /doc/{id}."""

    __tablename__ = "documents"

    doc_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    doc_num: Mapped[str | None] = mapped_column(String(120), index=True)
    title: Mapped[str] = mapped_column(Text)
    doc_type: Mapped[str | None] = mapped_column(String(80), index=True)
    doc_group: Mapped[str | None] = mapped_column(String(40))
    agency_name: Mapped[str | None] = mapped_column(String(200))
    issue_date: Mapped[date | None] = mapped_column(Date)
    eff_from: Mapped[date | None] = mapped_column(Date)
    eff_to: Mapped[date | None] = mapped_column(Date)
    # Ngày hết hiệu lực suy từ văn bản thay trực tiếp khi nguồn để trống `eff_to`, và văn bản đó
    # (processing/validity.inferred_eff_to); cùng giá trị với hai trường cùng tên của chunk
    eff_to_inferred: Mapped[date | None] = mapped_column(Date)
    eff_to_inferred_by: Mapped[str | None] = mapped_column(String(64))
    # Văn bản thay trực tiếp văn bản đã chết này (processing/validity.direct_replacer); khác
    # `superseded_by_doc_id` là văn bản cuối chuỗi. Tool get_related_documents trả thẳng văn bản này
    replaced_directly_by_doc_id: Mapped[str | None] = mapped_column(String(64))

    # Hiệu lực: giữ cả mã gốc lẫn nghĩa quy chuẩn, xem vocab.eff_status
    eff_status_code: Mapped[str | None] = mapped_column(String(20), index=True)
    eff_status_name: Mapped[str | None] = mapped_column(String(120))
    eff_effect: Mapped[str | None] = mapped_column(String(40), index=True)

    is_consolidated: Mapped[bool] = mapped_column(Boolean, default=False)
    content_chars: Mapped[int] = mapped_column(Integer, default=0)
    source_url: Mapped[str | None] = mapped_column(Text)
    domain: Mapped[str] = mapped_column(String(40), default="labor", index=True)

    # Nguồn gốc: seed hay tìm được qua quan hệ nào, từ văn bản nào (do discover ghi)
    origin: Mapped[str | None] = mapped_column(String(20))
    origin_via_code: Mapped[int | None] = mapped_column(Integer)
    origin_from_doc_id: Mapped[str | None] = mapped_column(String(64))

    # Cờ mâu thuẫn hiệu lực: effStatus không khớp với cạnh quan hệ hoặc history.
    # Đã gặp thật với Luật BHXH 41/2024, nên đây là dữ liệu chờ người duyệt, không phải lỗi hiếm.
    validity_conflict: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    validity_conflict_note: Mapped[str | None] = mapped_column(Text)
    # Văn bản đã thay thế cả văn bản này (cạnh mã 12 hoặc câu chữ của văn bản mới kiểm được,
    # processing/validity.superseded_by); cùng giá trị với trường `superseded_by_doc_id` của chunk
    superseded_by_doc_id: Mapped[str | None] = mapped_column(String(64))
    # Cảnh báo hiệu lực không đủ chắc để loại (processing/validity.validity_hints); cùng giá trị
    # với trường `validity_hint` của chunk
    validity_hint: Mapped[str | None] = mapped_column(Text)

    snapshot_date: Mapped[date | None] = mapped_column(ForeignKey("snapshots.snapshot_date"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    articles: Mapped[list[Article]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class Article(Base):
    """Một Điều. Đây là đơn vị chunk mặc định theo đề cương mục 3.1."""

    __tablename__ = "articles"

    article_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    doc_id: Mapped[str] = mapped_column(ForeignKey("documents.doc_id"), index=True)

    number: Mapped[str | None] = mapped_column(String(20), index=True)  # "35", "35a"
    title: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    order_index: Mapped[int] = mapped_column(Integer, default=0)

    # Vị trí trong cây văn bản; lưu thành cột thay vì bảng riêng vì chunking chỉ cần chuỗi ngữ cảnh
    part_title: Mapped[str | None] = mapped_column(Text)
    chapter_title: Mapped[str | None] = mapped_column(Text)
    section_title: Mapped[str | None] = mapped_column(Text)
    context_string: Mapped[str] = mapped_column(Text, default="")

    # Hiệu lực ở cấp Điều, suy từ article_status; None nghĩa là theo hiệu lực của văn bản cha
    eff_effect: Mapped[str | None] = mapped_column(String(40), index=True)
    repealed_by_doc_id: Mapped[str | None] = mapped_column(String(64))

    # True khi Điều được lấy bằng đường regex dự phòng (HTML cũ, không có class prov-*)
    from_fallback_parser: Mapped[bool] = mapped_column(Boolean, default=False)

    # Tiêu đề và tóm tắt do LLM sinh cho Điều không có tiêu đề. Chỉ dùng cho embedding và
    # hiển thị gợi ý; trích dẫn luôn lấy từ `text`. Xem đề cương mục 3.1.
    generated_title: Mapped[str | None] = mapped_column(Text)
    generated_summary: Mapped[str | None] = mapped_column(Text)

    document: Mapped[Document] = relationship(back_populates="articles")
    clauses: Mapped[list[Clause]] = relationship(
        back_populates="article", cascade="all, delete-orphan"
    )

    # Không ràng buộc duy nhất (doc_id, number): văn bản cũ chia phần A, B đánh lại mục I, II
    # từ đầu, luật sửa đổi trích lại Điều trùng số. Khóa `article_id` đã phân biệt bằng `@<thứ tự>`.


class Clause(Base):
    """Một Khoản, con của một Điều. Chỉ tách ra chunk riêng khi Điều cha quá dài."""

    __tablename__ = "clauses"

    clause_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    article_id: Mapped[str] = mapped_column(ForeignKey("articles.article_id"), index=True)
    doc_id: Mapped[str] = mapped_column(String(64), index=True)

    number: Mapped[str | None] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(Text)
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    eff_effect: Mapped[str | None] = mapped_column(String(40))

    article: Mapped[Article] = relationship(back_populates="clauses")


class DocRelation(Base):
    """Một cạnh quan hệ giữa hai văn bản, đã chuẩn hóa: văn bản tác động luôn là source.

    Cạnh lấy từ references[] và từ /diagram. Mã quan hệ giữ nguyên số của nguồn; nhãn và nhóm
    tra từ vocab.REFERENCE_TYPES, không tự đặt nhãn.
    """

    __tablename__ = "doc_relations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_doc_id: Mapped[str] = mapped_column(String(64), index=True)
    target_doc_id: Mapped[str] = mapped_column(String(64), index=True)
    reference_type: Mapped[int] = mapped_column(Integer, index=True)
    label_vi: Mapped[str] = mapped_column(String(120))
    group: Mapped[str] = mapped_column(String(20), index=True)  # genealogy | open_citation
    seen_on_doc_id: Mapped[str | None] = mapped_column(String(64))

    __table_args__ = (
        UniqueConstraint(
            "source_doc_id", "target_doc_id", "reference_type", name="uq_relation_triple"
        ),
    )


class ExternalDocument(Base):
    """Văn bản ở đầu cạnh quan hệ mà kho không nạp: chỉ có tên và số hiệu, không có nội dung.

    Tên lấy từ `name` trong `/diagram` (đã tải lúc discover), số hiệu tách từ tên. Tool
    `get_related_documents` trả kèm để Agent biết văn bản đó là gì mà không phải tra thêm.
    """

    __tablename__ = "external_documents"

    doc_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    doc_num: Mapped[str | None] = mapped_column(String(120), index=True)


class ArticleStatus(Base):
    """Sự kiện hiệu lực ở cấp Điều: điều nào hết hiệu lực, từ khi nào, do văn bản nào.

    Nguồn: history[].expiryProvisions khi có (chỉ khoảng 24% văn bản hết hiệu lực một phần), còn
    lại phải suy từ nội dung văn bản sửa đổi. Cột `source` ghi rõ suy ra bằng cách nào để khâu
    đánh giá phân biệt được dữ liệu chắc chắn với dữ liệu suy luận.
    """

    __tablename__ = "article_status"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    doc_id: Mapped[str] = mapped_column(String(64), index=True)
    article_id: Mapped[str | None] = mapped_column(String(64), index=True)
    provision_text: Mapped[str | None] = mapped_column(Text)  # "Khoản 3, Điều 9, Chương II"
    status_code: Mapped[str] = mapped_column(String(20))
    effect: Mapped[str] = mapped_column(String(40))
    event_date: Mapped[date | None] = mapped_column(Date)
    source_doc_id: Mapped[str | None] = mapped_column(String(64))
    source: Mapped[str] = mapped_column(String(30), default="history")  # history | amending_text
    is_legal_date: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (Index("ix_article_status_doc_article", "doc_id", "article_id"),)


class Definition(Base):
    """Thuật ngữ trích từ điều "Giải thích từ ngữ", nguồn dữ liệu của tool lookup_definition."""

    __tablename__ = "definitions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    term: Mapped[str] = mapped_column(String(200), index=True)
    term_normalized: Mapped[str] = mapped_column(String(200), index=True)
    definition: Mapped[str] = mapped_column(Text)
    doc_id: Mapped[str] = mapped_column(String(64), index=True)
    article_id: Mapped[str | None] = mapped_column(String(64))
    clause_number: Mapped[str | None] = mapped_column(String(20))

    __table_args__ = (UniqueConstraint("doc_id", "term_normalized", name="uq_definition_doc_term"),)


# --------------------------------------------------------------------------
# Vận hành
# --------------------------------------------------------------------------


class User(Base):
    """Tài khoản người dùng. Email luôn lưu chữ thường, mật khẩu chỉ lưu bản băm scrypt.

    `role` là `user` hoặc `admin`. Tài khoản admin chỉ được cấp bằng lệnh `make create-admin`, không
    tự đăng ký được. `is_active=False` là tài khoản bị khóa: không đăng nhập được, mọi phiên đã bị
    xóa lúc khóa; `locked_by`, `locked_at`, `lock_reason` ghi ai khóa, khi nào, vì sao.

    Tên hiển thị là duy nhất không phân biệt hoa thường: `display_name_key` là tên đã chuẩn hóa (NFC,
    gộp khoảng trắng, `casefold`), tự tính lại mỗi lần gán `display_name` nên mọi chỗ đổi tên đều giữ
    khớp. Ràng buộc unique đặt trên cột này thay cho index `lower(display_name)` vì `lower()` của
    SQLite chỉ đổi chữ ASCII ("Đ" và "đ" bị coi là khác). Tên rỗng có khóa NULL (không đụng nhau); API
    luôn đặt tên khác rỗng. `email_verified_at` trống là chưa bấm link xác minh email.
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(120), default="")
    display_name_key: Mapped[str | None] = mapped_column(String(120), unique=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    role: Mapped[str] = mapped_column(String(20), default="user", server_default="user", index=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), index=True
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime)
    locked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    lock_reason: Mapped[str | None] = mapped_column(Text)

    @validates("display_name")
    def _sync_name_key(self, _key: str, value: str) -> str:
        self.display_name_key = display_name_key(value)
        return value


def display_name_key(name: str) -> str | None:
    """Khóa so trùng tên hiển thị: NFC, gộp khoảng trắng, casefold; tên rỗng là None."""
    return " ".join(unicodedata.normalize("NFC", name or "").split()).casefold() or None


class AuthToken(Base):
    """Một phiên đăng nhập. Cookie giữ token gốc, bảng này chỉ giữ SHA-256 của nó nên lộ cơ sở dữ
    liệu cũng không đăng nhập thay được. Xóa dòng là đăng xuất, hủy được ngay."""

    __tablename__ = "auth_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class EmailToken(Base):
    """Link một lần gửi qua email: xác minh email (`verify`) hoặc đặt lại mật khẩu (`reset`).

    Như `auth_tokens`, link mang token gốc còn bảng chỉ giữ SHA-256 của nó. Dùng xong ghi `used_at`;
    cấp link mới cùng loại thì xóa các link cũ chưa dùng của tài khoản đó, nên chỉ link gửi sau cùng
    còn dùng được.
    """

    __tablename__ = "email_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(20))  # verify | reset
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime)


class Session(Base):
    """Một hội thoại. `session_id` cũng là `thread_id` của checkpointer.

    Khách (chưa đăng nhập) không có `user_id`, `title` và `messages`. Hội thoại của tài khoản có
    `user_id`; `title` là câu hỏi đầu tiên và chỉ được ghi khi lượt đầu đã có câu trả lời, nên dòng
    chưa có `title` (graph lỗi giữa chừng) không hiện trong danh sách hội thoại.
    """

    __tablename__ = "sessions"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    user_label: Mapped[str | None] = mapped_column(String(120))
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str | None] = mapped_column(String(200))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), index=True
    )


class Message(Base):
    """Một lượt trong hội thoại của tài khoản. Lịch sử trong checkpoint của LangGraph chỉ giữ 12
    lượt chữ của `final_answer`, không có trích dẫn hay cảnh báo, nên giao diện xem lại lịch sử từ
    bảng này: `answer` là JSON đúng như API đã trả cho lượt trả lời."""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("sessions.session_id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(10))  # user | assistant
    content: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)  # JSON, chỉ có ở lượt assistant
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class QueryLog(Base):
    """Mỗi câu hỏi một dòng. Đây là nguồn số liệu vận hành của mục 4.6 trong đề cương.

    Câu chạy lỗi cũng một dòng: `outcome` trống, mã lỗi ở `error`. Câu dừng ở hỏi lại (HITL) ghi ngay
    khi dừng (`awaiting`, `clarify_question`), cập nhật khi người dùng bổ sung (`reply`); người dùng bỏ
    đi thì dòng còn `awaiting`."""

    __tablename__ = "query_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str | None] = mapped_column(ForeignKey("sessions.session_id"), index=True)
    question: Mapped[str] = mapped_column(Text)
    standalone_question: Mapped[str | None] = mapped_column(Text)
    route_label: Mapped[str | None] = mapped_column(String(40))

    # Bốn loại kết quả: answered | clarify | refused | no_basis; trống khi câu chạy lỗi (xem `error`)
    outcome: Mapped[str | None] = mapped_column(String(20), index=True)
    # Câu chạy lỗi: llm_timeout | llm_down | llm_error | qdrant_down | dependency_down | db_down |
    # internal. Không thêm outcome thứ năm để giữ đúng bốn loại kết quả của đề cương.
    error: Mapped[str | None] = mapped_column(String(40), index=True)
    # Đang dừng ở hỏi lại chờ người dùng bổ sung; câu hệ thống hỏi và câu người dùng bổ sung
    awaiting: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    clarify_question: Mapped[str | None] = mapped_column(Text)
    reply: Mapped[str | None] = mapped_column(Text)
    iterations: Mapped[int] = mapped_column(Integer, default=0)
    tool_calls: Mapped[int] = mapped_column(Integer, default=0)
    llm_calls: Mapped[int] = mapped_column(Integer, default=0)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    citation_count: Mapped[int] = mapped_column(Integer, default=0)
    trace_id: Mapped[str | None] = mapped_column(String(64))  # id trace bên Langfuse
    # JSON `Answer` đúng như API đã trả (câu trả lời, trích dẫn, cảnh báo); để quản trị viên xem lại
    # câu trả lời mà người dùng đã đánh giá, kể cả của khách (khách không có `messages`)
    answer: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)


class Escalation(Base):
    """Hàng đợi leo thang: câu hỏi hệ thống không trả lời được, chờ người xem.

    Ba lý do: missing_document (check_source thấy văn bản có trên vbpl.vn nhưng kho chưa nạp),
    retrieval_miss (truy xuất trượt), out_of_scope. Đây cũng là dữ liệu cho phần phân tích lỗi.
    """

    __tablename__ = "escalations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    query_log_id: Mapped[int | None] = mapped_column(ForeignKey("query_logs.id"), index=True)
    question: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(String(40), index=True)
    missing_doc_ref: Mapped[str | None] = mapped_column(String(200))
    retrieved_context: Mapped[str | None] = mapped_column(Text)
    tool_trace: Mapped[str | None] = mapped_column(Text)  # JSON chuỗi tool đã gọi
    resolved: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    # Gộp câu trùng: cùng câu hỏi (đã chuẩn hóa) và cùng lý do, còn chưa xử lý thì tăng `occurrences`
    # thay vì thêm dòng. `question_key` là SHA-256 của câu hỏi chuẩn hóa để tra nhanh.
    question_key: Mapped[str | None] = mapped_column(String(64), index=True)
    occurrences: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime)
    # Quản trị viên đánh dấu đã xử lý: ai, khi nào, ghi chú (đã bổ sung văn bản nào...)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolution_note: Mapped[str | None] = mapped_column(Text)


class DisabledDocument(Base):
    """Văn bản quản trị viên cho ngừng sử dụng (nghiệp vụ AD04). Node `filter_validity` bỏ mọi đoạn
    của văn bản trong bảng này nên chúng không vào ngữ cảnh hay trích dẫn, có tác dụng ngay, không
    cần đánh chỉ mục lại.

    Không có khóa ngoại tới `documents`: `make load-db` xóa rồi chèn lại `documents` mỗi lần nạp, khóa
    ngoại sẽ làm mất (hoặc chặn) quyết định ngừng sử dụng. Bảng thuộc nhóm vận hành, loader không đụng.
    """

    __tablename__ = "disabled_documents"

    doc_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    reason: Mapped[str | None] = mapped_column(Text)
    disabled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    disabled_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AnswerFeedback(Base):
    """Đánh giá của người dùng cho một câu trả lời: hữu ích hay chưa tốt, lý do, ghi chú.

    Mỗi câu trả lời (một dòng `query_logs`) có nhiều nhất một đánh giá; gửi lại là sửa đánh giá cũ.
    Khách cũng đánh giá được (`user_id` NULL), quyền dựa vào `session_id` như khi hỏi tiếp. Xóa hội
    thoại thì đánh giá còn lại làm số liệu nhưng tách khỏi tài khoản, như `query_logs`.
    """

    __tablename__ = "answer_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    query_log_id: Mapped[int] = mapped_column(
        ForeignKey("query_logs.id", ondelete="CASCADE"), unique=True
    )
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    rating: Mapped[str] = mapped_column(String(10), index=True)  # up | down
    reasons: Mapped[str] = mapped_column(Text, default="[]")  # JSON danh sách mã lý do
    comment: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="new", index=True)  # new | resolved
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SiteFeedback(Base):
    """Góp ý chung về hệ thống từ cổng thông tin: báo lỗi, đề xuất, văn bản còn thiếu."""

    __tablename__ = "site_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # Khách để lại email nếu muốn được phản hồi; tài khoản thì lấy email của tài khoản
    email: Mapped[str | None] = mapped_column(String(254))
    kind: Mapped[str] = mapped_column(
        String(30), index=True
    )  # bug | feature | missing_document | other
    content: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="new", index=True)
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)


class AdminAction(Base):
    """Nhật ký thao tác quản trị: ai làm gì, với đối tượng nào, khi nào, chi tiết.

    Trạng thái hiện tại (`users.locked_*`, `disabled_documents`) bị xóa khi mở khóa hay dùng lại văn
    bản; bảng này giữ lại lịch sử. Lệnh chạy trên máy (cấp, thu hồi quyền admin, đặt lại mật khẩu) ghi
    với `admin_id` NULL. Chỉ thêm, không sửa, không xóa.
    """

    __tablename__ = "admin_actions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    admin_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # user.lock | user.unlock | document.disable | document.enable | escalation.resolve | ...
    action: Mapped[str] = mapped_column(String(40), index=True)
    target_type: Mapped[str] = mapped_column(String(20), index=True)  # user | document | escalation
    target_id: Mapped[str] = mapped_column(String(64), index=True)
    # Tên dễ đọc của đối tượng lúc thao tác (email, số hiệu văn bản): đối tượng đổi sau vẫn đọc được
    target_label: Mapped[str | None] = mapped_column(String(300))
    detail: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)
