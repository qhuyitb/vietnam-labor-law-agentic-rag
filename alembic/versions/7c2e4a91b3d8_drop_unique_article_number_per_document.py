"""drop unique article number per document

Revision ID: 7c2e4a91b3d8
Revises: 1303624fc2df
Create Date: 2026-10-01 15:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "7c2e4a91b3d8"
down_revision: str | None = "1303624fc2df"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # batch để chạy được cả trên SQLite (không có ALTER TABLE DROP CONSTRAINT)
    with op.batch_alter_table("articles") as batch:
        batch.drop_constraint("uq_article_doc_number", type_="unique")


def downgrade() -> None:
    with op.batch_alter_table("articles") as batch:
        batch.create_unique_constraint("uq_article_doc_number", ["doc_id", "number"])
