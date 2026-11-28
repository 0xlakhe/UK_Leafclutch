"""Append-only audit writes.

Callers pass only metadata. Raw emails, message bodies, tokens, passwords,
TOTP secrets and recovery codes must never reach ``summary`` or ``changes``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog


async def record_audit(
    session: AsyncSession,
    *,
    action: str,
    entity_type: str,
    summary: str,
    entity_id: UUID | None = None,
    actor_user_id: UUID | None = None,
    changes: dict[str, Any] | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    created_at: datetime | None = None,
) -> AuditLog:
    entry = AuditLog(
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_user_id=actor_user_id,
        summary=summary,
        changes=changes or {},
        ip_address=ip_address,
        user_agent=user_agent,
    )
    if created_at is not None:
        entry.created_at = created_at
    session.add(entry)
    return entry
