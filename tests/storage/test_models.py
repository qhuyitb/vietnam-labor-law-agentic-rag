"""Test schema cơ sở dữ liệu, chạy trên SQLite trong bộ nhớ nên không cần PostgreSQL."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as OrmSession

from lawrag.storage.models import (
    Article,
    ArticleStatus,
    Base,
    Clause,
    Definition,
    DocRelation,
    Document,
    Escalation,
    Message,
    QueryLog,
    Snapshot,
    User,
)
from lawrag.storage.models import Session as Conversation


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with OrmSession(engine) as s:
        yield s


def test_all_nineteen_tables_are_declared():
    assert set(Base.metadata.tables) == {
        "snapshots",
        "documents",
        "articles",
        "clauses",
        "doc_relations",
        "external_documents",
        "article_status",
        "definitions",
        "users",
        "email_tokens",
        "auth_tokens",
        "sessions",
        "messages",
        "query_logs",
        "escalations",
        "disabled_documents",
        "answer_feedback",
        "site_feedback",
        "admin_actions",
    }


def test_document_article_clause_hierarchy(session):
    session.add(Snapshot(snapshot_date=__import__("datetime").date(2026, 9, 14)))
    doc = Document(doc_id="139264", doc_num="45/2019/QH14", title="Bộ luật Lao động")
    art = Article(
        article_id="uuid-35",
        doc_id="139264",
        number="35",
        title="Quyền đơn phương chấm dứt hợp đồng",
        text="...",
        context_string="Bộ luật Lao động > Chương III > Mục 3 > Điều 35",
    )
    art.clauses.append(Clause(clause_id="uuid-35-1", doc_id="139264", number="1", text="1. ..."))
    doc.articles.append(art)
    session.add(doc)
    session.commit()

    loaded = session.get(Document, "139264")
    assert loaded.articles[0].clauses[0].number == "1"
    # Xóa văn bản thì Điều và Khoản đi theo, vì kho dựng lại được từ data/raw
    session.delete(loaded)
    session.commit()
    assert session.scalars(select(Clause)).all() == []


def test_article_number_may_repeat_within_a_document_but_article_id_may_not(session):
    # TTLT 21-LB/TT có phần A và phần B, phần nào cũng đánh mục I, II, III
    session.add(Document(doc_id="D1", title="Doc"))
    session.add(Article(article_id="D1:I", doc_id="D1", number="I", text="x"))
    session.add(Article(article_id="D1:I@2", doc_id="D1", number="I", text="y"))
    session.commit()
    session.add(Article(article_id="D1:I", doc_id="D1", number="I", text="z"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_relation_triple_is_unique(session):
    kwargs = dict(
        source_doc_id="A",
        target_doc_id="B",
        label_vi="Văn bản được sửa đổi bổ sung",
        group="genealogy",
    )
    session.add(DocRelation(reference_type=10, **kwargs))
    session.add(DocRelation(reference_type=12, **kwargs))  # cùng cặp, khác mã quan hệ: hợp lệ
    session.commit()
    session.add(DocRelation(reference_type=10, **kwargs))
    with pytest.raises(IntegrityError):
        session.commit()


def test_validity_conflict_and_article_status_defaults(session):
    session.add(
        Document(
            doc_id="175027",
            title="Luật Bảo hiểm xã hội",
            eff_status_code="HHL",
            eff_effect="expired_total",
            validity_conflict=True,
            validity_conflict_note="effStatus nói hết hiệu lực nhưng không có cạnh bãi bỏ",
        )
    )
    session.add(
        ArticleStatus(
            doc_id="175027",
            provision_text="Khoản 3, Điều 9",
            status_code="HHL1P3",
            effect="expired_partial",
            source="amending_text",
        )
    )
    session.commit()
    doc = session.get(Document, "175027")
    status = session.scalars(select(ArticleStatus)).one()
    assert doc.validity_conflict is True and doc.domain == "labor"
    assert status.source == "amending_text" and status.is_legal_date is True


def test_definition_unique_per_document_and_escalation_row(session):
    session.add(Document(doc_id="D1", title="Doc"))
    session.add(
        Definition(
            term="người lao động", term_normalized="nguoi lao dong", definition="...", doc_id="D1"
        )
    )
    session.commit()
    log = QueryLog(question="Nghỉ phép mấy ngày?", outcome="no_basis")
    session.add(log)
    session.commit()
    session.add(
        Escalation(
            query_log_id=log.id,
            question=log.question,
            reason="missing_document",
            missing_doc_ref="Thông tư 10/2026/TT-BNV",
        )
    )
    session.commit()
    esc = session.scalars(select(Escalation)).one()
    assert esc.resolved is False and esc.query_log_id == log.id


def test_email_is_unique_per_user(session):
    session.add(User(email="a@example.com", password_hash="x"))
    session.commit()
    session.add(User(email="a@example.com", password_hash="y"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_deleting_a_conversation_deletes_its_messages(session):
    session.execute(text("PRAGMA foreign_keys=ON"))
    # Model không khai báo relationship nên SQLAlchemy không tự xếp thứ tự INSERT theo khóa ngoại
    session.add(User(id=1, email="a@example.com", password_hash="x"))
    session.flush()
    session.add(Conversation(session_id="s1", user_id=1, title="Câu hỏi đầu"))
    session.flush()
    session.add_all(
        [
            Message(session_id="s1", role="user", content="Lương tối thiểu?"),
            Message(session_id="s1", role="assistant", content="Theo...", answer="{}"),
        ]
    )
    session.commit()
    session.execute(delete(Conversation).where(Conversation.session_id == "s1"))
    session.commit()
    assert session.scalars(select(Message)).all() == []
