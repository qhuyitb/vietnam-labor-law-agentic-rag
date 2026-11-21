"""query_logs: record failed runs and clarify pauses

Câu chạy lỗi vẫn ghi một dòng (`outcome` để trống, mã lỗi ở `error`); câu dừng ở hỏi lại (HITL) ghi
ngay khi dừng (`awaiting`, `clarify_question`) và được cập nhật khi người dùng bổ sung (`reply`).
Review #129 B2, B3.

Revision ID: f2a9c4e7b1d3
Revises: e9b3f7c2a5d1
Create Date: 2026-11-14 10:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f2a9c4e7b1d3"
down_revision: str | None = "e9b3f7c2a5d1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("query_logs") as batch:
        batch.alter_column("outcome", existing_type=sa.String(length=20), nullable=True)
        batch.add_column(sa.Column("error", sa.String(length=40), nullable=True))
        batch.add_column(
            sa.Column("awaiting", sa.Boolean(), server_default=sa.false(), nullable=False)
        )
        batch.add_column(sa.Column("clarify_question", sa.Text(), nullable=True))
        batch.add_column(sa.Column("reply", sa.Text(), nullable=True))
        batch.create_index("ix_query_logs_error", ["error"])


def downgrade() -> None:
    # Dòng câu lỗi không có outcome: đặt chuỗi rỗng như cách ghi cũ trước khi bắt buộc lại cột
    op.execute("UPDATE query_logs SET outcome = '' WHERE outcome IS NULL")
    with op.batch_alter_table("query_logs") as batch:
        batch.drop_index("ix_query_logs_error")
        batch.drop_column("reply")
        batch.drop_column("clarify_question")
        batch.drop_column("awaiting")
        batch.drop_column("error")
        batch.alter_column("outcome", existing_type=sa.String(length=20), nullable=False)
