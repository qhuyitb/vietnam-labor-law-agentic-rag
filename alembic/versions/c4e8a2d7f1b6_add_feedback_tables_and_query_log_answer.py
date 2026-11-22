"""add answer_feedback, site_feedback and query_logs.answer

Revision ID: c4e8a2d7f1b6
Revises: b7d2e5f1a9c3
Create Date: 2026-11-07 10:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c4e8a2d7f1b6"
down_revision: str | None = "b7d2e5f1a9c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Dòng cũ không có câu trả lời đã lưu: để NULL, quản trị viên chỉ thấy câu hỏi
    with op.batch_alter_table("query_logs") as batch:
        batch.add_column(sa.Column("answer", sa.Text(), nullable=True))

    op.create_table(
        "answer_feedback",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("query_log_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("rating", sa.String(length=10), nullable=False),
        sa.Column("reasons", sa.Text(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("resolved_by", sa.Integer(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["query_log_id"], ["query_logs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["resolved_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("query_log_id"),
    )
    for column in ("user_id", "rating", "status", "created_at"):
        op.create_index(op.f(f"ix_answer_feedback_{column}"), "answer_feedback", [column])

    op.create_table(
        "site_feedback",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("resolved_by", sa.Integer(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["resolved_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("user_id", "kind", "status", "created_at"):
        op.create_index(op.f(f"ix_site_feedback_{column}"), "site_feedback", [column])


def downgrade() -> None:
    for column in ("user_id", "kind", "status", "created_at"):
        op.drop_index(op.f(f"ix_site_feedback_{column}"), table_name="site_feedback")
    op.drop_table("site_feedback")
    for column in ("user_id", "rating", "status", "created_at"):
        op.drop_index(op.f(f"ix_answer_feedback_{column}"), table_name="answer_feedback")
    op.drop_table("answer_feedback")
    with op.batch_alter_table("query_logs") as batch:
        batch.drop_column("answer")
