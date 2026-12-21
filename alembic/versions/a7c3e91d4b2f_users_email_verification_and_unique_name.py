"""users: email verification, unique display name, email_tokens

Đăng ký phải xác minh email, có quên mật khẩu qua email, tên hiển thị không được trùng (review của
nhóm trưởng 06/12). `display_name_key` là tên đã chuẩn hóa (NFC, gộp khoảng trắng, casefold) mang
ràng buộc unique. Tài khoản có sẵn được coi như đã xác minh (`email_verified_at = created_at`) để không
khóa tài khoản đang dùng, kể cả admin.

Revision ID: a7c3e91d4b2f
Revises: f2a9c4e7b1d3
Create Date: 2026-12-06 10:00:00.000000
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7c3e91d4b2f"
down_revision: str | None = "f2a9c4e7b1d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _name_key(name: str) -> str:
    # Chép lại `lawrag.storage.models.display_name_key` (migration không import code ứng dụng, code đổi sau này
    # không được làm đổi kết quả của migration đã chạy)
    return " ".join(unicodedata.normalize("NFC", name).split()).casefold()


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("display_name_key", sa.String(length=120), nullable=True))
        batch.add_column(sa.Column("email_verified_at", sa.DateTime(), nullable=True))

    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, email, display_name FROM users ORDER BY id")).all()
    seen: dict[str, int] = {}
    for user_id, email, display_name in rows:
        name = " ".join(unicodedata.normalize("NFC", display_name or "").split())
        name = name or email.split("@")[0]
        key = _name_key(name)
        if key in seen:
            # Không tự đổi tên của người dùng: dừng để người vận hành sửa tay rồi chạy lại
            raise RuntimeError(
                f"tên hiển thị trùng giữa tài khoản {seen[key]} và {user_id}: {name!r}; "
                "đổi tên một trong hai rồi chạy lại migration"
            )
        seen[key] = user_id
        conn.execute(
            sa.text(
                "UPDATE users SET display_name = :name, display_name_key = :key WHERE id = :id"
            ),
            {"name": name, "key": key, "id": user_id},
        )
    conn.execute(sa.text("UPDATE users SET email_verified_at = created_at"))

    with op.batch_alter_table("users") as batch:
        batch.create_unique_constraint("uq_users_display_name_key", ["display_name_key"])

    op.create_table(
        "email_tokens",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("purpose", sa.String(length=20), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("used_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_email_tokens_user_id", "email_tokens", ["user_id"])
    op.create_index("ix_email_tokens_token_hash", "email_tokens", ["token_hash"], unique=True)
    op.create_index("ix_email_tokens_expires_at", "email_tokens", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_email_tokens_expires_at", table_name="email_tokens")
    op.drop_index("ix_email_tokens_token_hash", table_name="email_tokens")
    op.drop_index("ix_email_tokens_user_id", table_name="email_tokens")
    op.drop_table("email_tokens")
    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("uq_users_display_name_key", type_="unique")
        batch.drop_column("email_verified_at")
        batch.drop_column("display_name_key")
