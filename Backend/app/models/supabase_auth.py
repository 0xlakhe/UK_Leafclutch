"""Metadata-only stub for the table Supabase Auth owns.

The application never reads or writes ``auth.users``. The stub exists so
SQLAlchemy can resolve the profile foreign key and so ``alembic check`` can
sort the metadata. Autogenerate skips every object in the ``auth`` schema;
Alembic must never create, alter or drop Supabase's auth tables.
"""

import uuid

from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SupabaseAuthUser(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "auth"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
