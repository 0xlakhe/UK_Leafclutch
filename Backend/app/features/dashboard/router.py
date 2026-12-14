"""Admin dashboard aggregate route.

Requires ``aal2`` and a staff role (Admin or Editor). Admins receive every
block; Editors receive content, approvals and media, with the Admin-only
blocks (enquiries, staff, activity, recent_activity) as JSON ``null``. The
service runs no Admin-only query for an Editor. The response carries the
admin ``no-store``, ``noindex`` and request-id headers from the middleware.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User
from app.db.session import get_session
from app.features.auth.dependencies import require_staff
from app.features.dashboard.schemas import DashboardSummary
from app.features.dashboard.service import get_dashboard

router = APIRouter(prefix="/api/v1/admin/dashboard", tags=["Admin dashboard"])


@router.get("", response_model=DashboardSummary)
async def read_dashboard(
    window_days: Annotated[int, Query(ge=1, le=365)] = 30,
    actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
) -> DashboardSummary:
    return await get_dashboard(
        session,
        role=actor.role,
        window_days=window_days,
    )
