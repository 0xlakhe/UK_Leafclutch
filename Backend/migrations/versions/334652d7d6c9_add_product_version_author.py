"""add product version author

Revision ID: 334652d7d6c9
Revises: f849fbbed994
Create Date: 2026-12-29 11:05:00.000000

Adds the nullable user foreign key that preserves a product version's draft
author across approval clones. Existing unapproved rows copy their creator;
existing approved clones keep NULL because their creator is the approver.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "334652d7d6c9"
down_revision: Union[str, None] = "f849fbbed994"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "product_versions",
        sa.Column("author_id", sa.UUID(), nullable=True),
    )
    op.create_foreign_key(
        None,
        "product_versions",
        "users",
        ["author_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    # Approved rows are approval clones whose created_by_user_id is the
    # approver, so they must stay NULL rather than copy the approver. The
    # version rows are append-only, so the one-time backfill runs in this
    # transactional DDL migration with only the immutability trigger disabled;
    # the trigger is re-enabled before commit and a failure rolls both back.
    op.execute(
        "ALTER TABLE product_versions "
        "DISABLE TRIGGER product_versions_immutable"
    )
    op.execute(
        sa.text(
            "UPDATE product_versions "
            "SET author_id = created_by_user_id "
            "WHERE approved_for_uk = false "
            "AND created_by_user_id IS NOT NULL"
        )
    )
    op.execute(
        "ALTER TABLE product_versions "
        "ENABLE TRIGGER product_versions_immutable"
    )


def downgrade() -> None:
    op.drop_constraint(
        "product_versions_author_id_fkey",
        "product_versions",
        type_="foreignkey",
    )
    op.drop_column("product_versions", "author_id")
