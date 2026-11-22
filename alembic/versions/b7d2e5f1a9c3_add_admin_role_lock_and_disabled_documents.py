"""add admin role, account lock and disabled_documents

Revision ID: b7d2e5f1a9c3
Revises: a3f1c6d92b47
Create Date: 2026-11-06 12:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7d2e5f1a9c3"
down_revision: str | None = "a3f1c6d92b47"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Tài khoản đã có trước migration là người dùng thường và không bị khóa
    with op.batch_alter_table("users") as batch:
        batch.add_column(
            sa.Column("role", sa.String(length=20), server_default="user", nullable=False)
        )
        batch.add_column(
            sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False)
        )
        batch.add_column(sa.Column("last_login_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("locked_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("locked_by", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("lock_reason", sa.Text(), nullable=True))
        batch.create_foreign_key(
            "fk_users_locked_by_users", "users", ["locked_by"], ["id"], ondelete="SET NULL"
        )
        batch.create_index(op.f("ix_users_role"), ["role"], unique=False)
        batch.create_index(op.f("ix_users_is_active"), ["is_active"], unique=False)

    op.create_table(
        "disabled_documents",
        sa.Column("doc_id", sa.String(length=64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("disabled_by", sa.Integer(), nullable=True),
        sa.Column("disabled_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["disabled_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("doc_id"),
    )


def downgrade() -> None:
    op.drop_table("disabled_documents")
    with op.batch_alter_table("users") as batch:
        batch.drop_index(op.f("ix_users_is_active"))
        batch.drop_index(op.f("ix_users_role"))
        batch.drop_constraint("fk_users_locked_by_users", type_="foreignkey")
        batch.drop_column("lock_reason")
        batch.drop_column("locked_by")
        batch.drop_column("locked_at")
        batch.drop_column("last_login_at")
        batch.drop_column("is_active")
        batch.drop_column("role")
