"""Audit-row fixtures shared by the audit read and retention tests."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.ids import uuid7


async def create_audit_entry(
    session: AsyncSession,
    *,
    action: str = "content.publish",
    entity_type: str = "faq",
    entity_id: UUID | None = None,
    actor_user_id: UUID | None = None,
    summary: str = "Content published.",
    changes: dict[str, Any] | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    created_at: datetime | None = None,
) -> UUID:
    audit_id = uuid7()
    await session.execute(
        text(
            "INSERT INTO audit_log "
            "(id, action, entity_type, entity_id, actor_user_id, summary, changes, "
            "ip_address, user_agent, created_at) "
            "VALUES (:id, :action, :entity_type, :entity_id, :actor, :summary, "
            "CAST(:changes AS jsonb), :ip, :agent, COALESCE(:created_at, now()))"
        ),
        {
            "id": audit_id,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "actor": actor_user_id,
            "summary": summary,
            "changes": json.dumps(changes or {}),
            "ip": ip_address,
            "agent": user_agent,
            "created_at": created_at,
        },
    )
    return audit_id
