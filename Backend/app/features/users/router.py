"""Admin-only staff lifecycle routes.

Every route requires a Bearer token, ``aal2`` and the Admin role through
``require_admin``. Responses stay ``Cache-Control: no-store`` from the request
middleware. Audit rows carry metadata only, never display names, emails, tokens
or secrets.

The invite routes are declared before ``/{user_id}`` so ``invites`` is not
captured as a staff id.
"""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.supabase_admin import SupabaseAdminClient
from app.core.contracts import Accepted
from app.db.models import User
from app.db.session import get_session
from app.features.auth.dependencies import get_supabase_admin_client, require_admin
from app.features.users.credentials import reset_mfa, send_password_reset
from app.features.users.invites import (
    create_invite,
    list_invites,
    resend_invite,
    revoke_invite,
)
from app.features.users.schemas import (
    AdminUser,
    AdminUserList,
    InviteCreate,
    InviteList,
    InvitePublic,
    UserPatch,
)
from app.features.users.service import get_user, list_users, update_user

router = APIRouter(prefix="/api/v1/admin/users", tags=["Admin users"])


@router.get("", response_model=AdminUserList)
async def list_staff_users(
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    _actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> AdminUserList:
    items, next_cursor = await list_users(session, cursor=cursor, limit=limit)
    return AdminUserList(
        items=[AdminUser.model_validate(item) for item in items],
        next_cursor=next_cursor,
    )


@router.get("/invites", response_model=InviteList)
async def list_staff_invites(
    status_filter: Annotated[
        Literal["pending", "accepted", "expired", "revoked"],
        Query(alias="status"),
    ] = "pending",
    q: Annotated[str | None, Query(max_length=200)] = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    _actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> InviteList:
    items, next_cursor = await list_invites(
        session,
        status=status_filter,
        q=q,
        cursor=cursor,
        limit=limit,
    )
    return InviteList(items=items, next_cursor=next_cursor)


@router.post(
    "/invites",
    response_model=InvitePublic,
    status_code=status.HTTP_201_CREATED,
)
async def create_staff_invite(
    payload: InviteCreate,
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> InvitePublic:
    invite = await create_invite(
        session,
        actor,
        email=payload.email,
        name=payload.name,
        role=payload.role,
    )
    return InvitePublic.model_validate(invite)


@router.post(
    "/invites/{invite_id}/resend",
    response_model=Accepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def resend_staff_invite(
    invite_id: Annotated[UUID, Path()],
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> Accepted:
    await resend_invite(session, actor, invite_id)
    return Accepted()


@router.delete("/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_staff_invite(
    invite_id: Annotated[UUID, Path()],
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    await revoke_invite(session, actor, invite_id)


@router.post(
    "/{user_id}/password-reset",
    response_model=Accepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def reset_staff_password(
    user_id: Annotated[UUID, Path()],
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
    admin: SupabaseAdminClient = Depends(get_supabase_admin_client),
) -> Accepted:
    await send_password_reset(session, admin, actor, user_id)
    return Accepted()


@router.post(
    "/{user_id}/mfa/reset",
    response_model=Accepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def reset_staff_mfa(
    user_id: Annotated[UUID, Path()],
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
    admin: SupabaseAdminClient = Depends(get_supabase_admin_client),
) -> Accepted:
    await reset_mfa(session, admin, actor, user_id)
    return Accepted()


@router.get("/{user_id}", response_model=AdminUser)
async def read_staff_user(
    user_id: Annotated[UUID, Path()],
    _actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> AdminUser:
    return AdminUser.model_validate(await get_user(session, user_id))


@router.patch("/{user_id}", response_model=AdminUser)
async def update_staff_user(
    user_id: Annotated[UUID, Path()],
    payload: UserPatch,
    actor: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
    admin: SupabaseAdminClient = Depends(get_supabase_admin_client),
) -> AdminUser:
    profile = await update_user(
        session,
        admin,
        actor,
        user_id,
        name=payload.name,
        role=payload.role,
        disabled=payload.disabled,
    )
    return AdminUser.model_validate(profile)
