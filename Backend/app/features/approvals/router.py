"""Admin client proof approval routes.

Editors and Admins list approvals. Recording and revoking are Admin-only and
require ``aal2``; the routers enforce both through ``require_staff`` and
``require_admin``. Evidence is returned as a media id only, never as a URL or
a storage object key.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User
from app.db.session import get_session
from app.features.approvals import service as approval_service
from app.features.approvals.schemas import (
    Approval,
    ApprovalCreate,
    ApprovalList,
    ApprovalStatus,
)
from app.features.auth.dependencies import require_admin, require_staff

router = APIRouter(prefix="/api/v1/admin/approvals", tags=["Admin approvals"])


@router.get("", response_model=ApprovalList)
async def list_admin_approvals(
    project_version_id: Annotated[UUID | None, Query()] = None,
    proof_item_version_id: Annotated[UUID | None, Query()] = None,
    status_filter: Annotated[ApprovalStatus | None, Query(alias="status")] = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    _actor: User = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
) -> ApprovalList:
    return await approval_service.list_approvals(
        session,
        project_version_id=project_version_id,
        proof_item_version_id=proof_item_version_id,
        status=status_filter,
        cursor=cursor,
        limit=limit,
    )


@router.post(
    "", response_model=Approval, status_code=status.HTTP_201_CREATED
)
async def create_admin_approval(
    payload: ApprovalCreate,
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> Approval:
    return await approval_service.create_approval(session, actor, payload)


@router.post("/{approval_id}/revoke", response_model=Approval)
async def revoke_admin_approval(
    approval_id: Annotated[UUID, Path()],
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> Approval:
    return await approval_service.revoke_approval(
        session, actor, approval_id
    )
