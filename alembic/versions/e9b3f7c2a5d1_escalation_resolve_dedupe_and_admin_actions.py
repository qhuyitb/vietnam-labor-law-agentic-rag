"""escalation resolve and dedupe columns, admin_actions audit log

Revision ID: e9b3f7c2a5d1
Revises: c4e8a2d7f1b6
Create Date: 2026-11-08 10:00:00.000000
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e9b3f7c2a5d1"
down_revision: str | None = "c4e8a2d7f1b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _question_key(question: str) -> str:
    # Chép từ lawrag.agent.nodes.escalation.question_key: migration không import mã ứng dụng, để
    # sửa mã sau này không làm hỏng migration cũ
    normalized = " ".join(question.split()).lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def upgrade() -> None:
    with op.batch_alter_table("escalations") as batch:
        batch.add_column(sa.Column("question_key", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("occurrences", sa.Integer(), server_default="1", nullable=False))
        batch.add_column(sa.Column("last_seen_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("resolved_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("resolved_by", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("resolution_note", sa.Text(), nullable=True))
        batch.create_foreign_key(
            "fk_escalations_resolved_by_users",
            "users",
            ["resolved_by"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index(op.f("ix_escalations_question_key"), ["question_key"], unique=False)

    # Dòng cũ: tính khóa câu hỏi và lần gặp gần nhất, để gộp câu trùng áp dụng cả cho dữ liệu cũ
    bind = op.get_bind()
    escalations = sa.table(
        "escalations",
        sa.column("id", sa.Integer),
        sa.column("question", sa.Text),
        sa.column("created_at", sa.DateTime),
        sa.column("question_key", sa.String),
        sa.column("last_seen_at", sa.DateTime),
    )
    rows = bind.execute(
        sa.select(escalations.c.id, escalations.c.question, escalations.c.created_at)
    ).all()
    for row_id, question, created_at in rows:
        bind.execute(
            escalations.update()
            .where(escalations.c.id == row_id)
            .values(question_key=_question_key(question or ""), last_seen_at=created_at)
        )

    op.create_table(
        "admin_actions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("admin_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("target_type", sa.String(length=20), nullable=False),
        sa.Column("target_id", sa.String(length=64), nullable=False),
        sa.Column("target_label", sa.String(length=300), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["admin_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("admin_id", "action", "target_type", "target_id", "created_at"):
        op.create_index(op.f(f"ix_admin_actions_{column}"), "admin_actions", [column])


def downgrade() -> None:
    for column in ("admin_id", "action", "target_type", "target_id", "created_at"):
        op.drop_index(op.f(f"ix_admin_actions_{column}"), table_name="admin_actions")
    op.drop_table("admin_actions")
    with op.batch_alter_table("escalations") as batch:
        batch.drop_index(op.f("ix_escalations_question_key"))
        batch.drop_constraint("fk_escalations_resolved_by_users", type_="foreignkey")
        batch.drop_column("resolution_note")
        batch.drop_column("resolved_by")
        batch.drop_column("resolved_at")
        batch.drop_column("last_seen_at")
        batch.drop_column("occurrences")
        batch.drop_column("question_key")
