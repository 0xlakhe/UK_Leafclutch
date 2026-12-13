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

from app.api.deps import require_staff
from app.db.session import get_session
from app.models import User
from app.schemas.dashboard import Dashboard
from app.services.dashboard import get_dashboard

router = APIRouter(prefix="/api/v1/admin/dashboard", tags=["Admin dashboard"])


@router.get("", response_model=Dashboard)
async def read_dashboard(
    actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
) -> Dashboard:
    return await get_dashboard(session, role=actor.role)
