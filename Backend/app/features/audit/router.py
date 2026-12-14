"""Admin-only audit read.

The route requires ``aal2`` and the Admin role. It is read-only and bounded to
the 12-month retention window; the response carries action, entity metadata,
the actor summary and timestamps only. Stored IP addresses, user agents,
message contents, note bodies, raw emails, tokens and secrets are not returned.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.models import User
from app.db.session import get_session
from app.features.audit.schemas import AuditList
from app.features.audit.service import list_audit_entries
from app.features.auth.dependencies import require_admin

router = APIRouter(prefix="/api/v1/admin/audit", tags=["Admin audit"])


@router.get("", response_model=AuditList)
async def read_audit_log(
    actor_id: Annotated[UUID | None, Query()] = None,
    entity_type: Annotated[str | None, Query(max_length=100)] = None,
    entity_id: Annotated[UUID | None, Query()] = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    _actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> AuditList:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise APIError(
            422,
            "validation_error",
            fields={"from": "The start date must not be after the end date."},
        )
    items, next_cursor = await list_audit_entries(
        session,
        actor_id=actor_id,
        entity_type=entity_type,
        entity_id=entity_id,
        date_from=date_from,
        date_to=date_to,
        cursor=cursor,
        limit=limit,
    )
    return AuditList(items=items, next_cursor=next_cursor)
