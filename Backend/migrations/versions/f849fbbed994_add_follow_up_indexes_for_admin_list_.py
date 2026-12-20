"""add follow-up indexes for admin list reads

Revision ID: f849fbbed994
Revises: b4e7c2a9d1f5
Create Date: 2026-12-20 11:41:52.767334

Adds default admin-list indexes for media and enquiries and live-order indexes
for the six ordered content collections. Existing public partial
``ix_<table>_published_order`` indexes stay in place.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "f849fbbed994"
down_revision: Union[str, None] = "b4e7c2a9d1f5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ORDERED_TABLES = (
    "faqs",
    "products",
    "projects",
    "proof_items",
    "service_categories",
    "services",
)


def upgrade() -> None:
    op.create_index(
        "ix_media_live_created_at",
        "media",
        ["created_at", "id"],
        unique=False,
        postgresql_ops={"created_at": "DESC", "id": "DESC"},
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_enquiries_created_at",
        "enquiries",
        ["created_at", "id"],
        unique=False,
        postgresql_ops={"created_at": "DESC", "id": "DESC"},
    )
    for table in ORDERED_TABLES:
        op.create_index(
            f"ix_{table}_live_order",
            table,
            ["published_sort_order", "id"],
            unique=False,
            postgresql_where=sa.text("deleted_at IS NULL"),
        )


def downgrade() -> None:
    for table in reversed(ORDERED_TABLES):
        op.drop_index(
            f"ix_{table}_live_order",
            table_name=table,
            postgresql_where=sa.text("deleted_at IS NULL"),
        )
    op.drop_index(
        "ix_enquiries_created_at",
        table_name="enquiries",
        postgresql_ops={"created_at": "DESC", "id": "DESC"},
    )
    op.drop_index(
        "ix_media_live_created_at",
        table_name="media",
        postgresql_ops={"created_at": "DESC", "id": "DESC"},
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
