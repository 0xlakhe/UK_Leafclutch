import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.ids import uuid7


class IdentityMixin:
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid7)
    draft_version_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    published_version_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    draft_state: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OrderedIdentityMixin(IdentityMixin):
    draft_sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    published_sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class VersionMixin:
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid7)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )


def identity_args(table: str, versions: str, version_identity_column: str) -> tuple:
    return (
        ForeignKeyConstraint(
            ["id", "draft_version_id"],
            [f"{versions}.{version_identity_column}", f"{versions}.id"],
            name=f"fk_{table}_draft_version_identity",
            ondelete="RESTRICT",
            use_alter=True,
        ),
        ForeignKeyConstraint(
            ["id", "published_version_id"],
            [f"{versions}.{version_identity_column}", f"{versions}.id"],
            name=f"fk_{table}_published_version_identity",
            ondelete="RESTRICT",
            use_alter=True,
        ),
        CheckConstraint(
            "draft_state IN ('draft', 'in_review')", name=f"ck_{table}_draft_state"
        ),
        Index(f"ix_{table}_draft_version_id", "draft_version_id"),
        Index(f"ix_{table}_published_version_id", "published_version_id"),
    )


def ordered_identity_args(table: str, versions: str, version_identity_column: str) -> tuple:
    return identity_args(table, versions, version_identity_column) + (
        CheckConstraint(
            "draft_sort_order >= 0 AND published_sort_order >= 0",
            name=f"ck_{table}_sort_orders",
        ),
        Index(
            f"ix_{table}_published_order",
            "published_sort_order",
            postgresql_where=text("published_version_id IS NOT NULL AND deleted_at IS NULL"),
        ),
        Index(
            f"ix_{table}_live_order",
            "published_sort_order",
            "id",
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )


def version_args(table: str, identity_column: str) -> tuple:
    return (
        UniqueConstraint(identity_column, "version_number", name=f"uq_{table}_number"),
        UniqueConstraint(identity_column, "id", name=f"uq_{table}_identity_id"),
        CheckConstraint("version_number > 0", name=f"ck_{table}_number_positive"),
    )
