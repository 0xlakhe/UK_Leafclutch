from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.supabase_admin import SupabaseAdminClient
from app.core.contracts import Accepted
from app.core.security import VerifiedToken
from app.db.models import User
from app.db.session import get_session
from app.features.audit.service import record_audit
from app.features.auth.dependencies import (
    get_supabase_admin_client,
    get_verified_token,
    require_bff_secret,
)
from app.features.auth.invite_acceptance import (
    accept_invite,
    get_pending_or_accepted_invite,
)
from app.features.auth.schemas import (
    AuthAuditRequest,
    AuthSessionResponse,
    AuthUser,
    InviteAcceptRequest,
    InviteAcceptResponse,
)
from app.features.auth.service import (
    build_session_response,
    load_profile,
    register_sign_in,
    touch_session,
)
from app.features.users.schemas import InvitePublic

router = APIRouter(prefix="/api/v1/auth", tags=["Auth"])

AUDIT_EVENTS = {
    "sign_in_failed": (
        "auth.sign_in_failed",
        "Failed staff sign-in recorded.",
    ),
    "sign_out": ("auth.sign_out", "Staff sign-out recorded."),
    "password_reset": (
        "auth.password_reset",
        "Self-service password reset requested.",
    ),
}


@router.post("/session", response_model=AuthSessionResponse)
async def create_session(
    token: VerifiedToken = Depends(get_verified_token),
    session: AsyncSession = Depends(get_session),
) -> AuthSessionResponse:
    profile, last_seen_at = await register_sign_in(session, token)
    return build_session_response(profile, token, last_seen_at)


@router.get("/me", response_model=AuthSessionResponse)
async def current_user(
    token: VerifiedToken = Depends(get_verified_token),
    session: AsyncSession = Depends(get_session),
) -> AuthSessionResponse:
    profile = await load_profile(session, token, enforce_idle=True, lock=True)
    last_seen_at = await touch_session(session, profile, token)
    return build_session_response(profile, token, last_seen_at)


@router.post(
    "/audit", response_model=Accepted, status_code=status.HTTP_202_ACCEPTED
)
async def record_auth_event(
    payload: AuthAuditRequest,
    _: None = Depends(require_bff_secret),
    session: AsyncSession = Depends(get_session),
) -> Accepted:
    action, summary = AUDIT_EVENTS[payload.event]
    actor_user_id = None
    if payload.user_id is not None:
        actor_user_id = await session.scalar(
            select(User.id).where(User.id == payload.user_id)
        )
    await record_audit(
        session,
        action=action,
        entity_type="user",
        entity_id=payload.user_id,
        actor_user_id=actor_user_id,
        summary=summary,
        changes={"email_hash": payload.email_hash},
        ip_address=payload.ip,
        user_agent=payload.user_agent,
    )
    await session.commit()
    return Accepted()


@router.get("/invites/{token}", response_model=InvitePublic)
async def validate_invite(
    token: Annotated[str, Path(min_length=1, max_length=2048)],
    session: AsyncSession = Depends(get_session),
) -> InvitePublic:
    invite = await get_pending_or_accepted_invite(session, token)
    return InvitePublic.model_validate(invite)


@router.post(
    "/invites/accept",
    response_model=InviteAcceptResponse,
    status_code=status.HTTP_201_CREATED,
)
async def accept_staff_invite(
    payload: InviteAcceptRequest,
    session: AsyncSession = Depends(get_session),
    admin: SupabaseAdminClient = Depends(get_supabase_admin_client),
) -> InviteAcceptResponse:
    profile = await accept_invite(
        session, admin, token=payload.token, password=payload.password
    )
    return InviteAcceptResponse(user=AuthUser.model_validate(profile))
