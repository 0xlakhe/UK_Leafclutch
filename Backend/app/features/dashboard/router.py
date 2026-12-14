"""Admin dashboard aggregate route.

Requires ``aal2`` and a staff role (Admin or Editor). Admins receive every
section; Editors receive content, approvals and media, with the
Admin-only sections (enquiries, staff, audit) as JSON ``null``. The
response is covered by the admin ``no-store`` and ``noindex`` headers in
the middleware.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User
from app.db.session import get_session
from app.features.auth.dependencies import require_staff
from app.features.dashboard.schemas import Dashboard
from app.features.dashboard.service import get_dashboard

router = APIRouter(prefix="/api/v1/admin/dashboard", tags=["Admin dashboard"])


@router.get("", response_model=Dashboard)
async def read_dashboard(
    actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
) -> Dashboard:
    return await get_dashboard(session, role=actor.role)
