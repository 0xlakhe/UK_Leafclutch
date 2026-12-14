"""Read contract for the append-only audit log.

Entries carry action, entity metadata, the actor summary and timestamps.
Message contents, note bodies, raw email addresses, tokens, hashes used as
credentials and secrets are never returned; the admin read also omits the
stored IP address and user agent.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from app.features.users.schemas import UserSummary


class AuditEntry(BaseModel):
    id: UUID
    actor: UserSummary | None
    action: str
    entity_type: str
    entity_id: UUID | None
    summary: str
    changes: dict[str, Any]
    created_at: datetime


class AuditList(BaseModel):
    items: list[AuditEntry]
    next_cursor: str | None
