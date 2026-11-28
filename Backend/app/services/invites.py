"""App-managed, seven-day invites.

Only the SHA-256 hash of the opaque token is stored. Acceptance creates a
confirmed Supabase user through the injected Admin API, inserts the profile,
marks the invite accepted and audits the event in one application workflow.
The backend never stores a password or hash.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.models import Invite, User
from app.services.audit import record_audit
from app.services.supabase_admin import (
    SupabaseAdminClient,
    SupabaseAdminError,
    SupabaseUserExistsError,
)

INVITE_TOKEN_BYTES = 32


def generate_invite_token() -> str:
    return secrets.token_urlsafe(INVITE_TOKEN_BYTES)


def hash_invite_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _expired(invite: Invite, now: datetime) -> bool:
    return invite.expires_at <= now


async def _find_invite(
    session: AsyncSession, token: str, *, lock: bool = False
) -> Invite | None:
    query = select(Invite).where(Invite.token_hash == hash_invite_token(token))
    if lock:
        query = query.with_for_update()
    return await session.scalar(query)


def _raise_gone() -> None:
    raise APIError(410, "not_found", message="This invite is no longer valid.")


async def get_pending_or_accepted_invite(
    session: AsyncSession, token: str
) -> Invite:
    invite = await _find_invite(session, token)
    if invite is None:
        raise APIError(404, "not_found")
    now = datetime.now(UTC)
    if invite.revoked_at is not None or _expired(invite, now):
        _raise_gone()
    return invite


async def accept_invite(
    session: AsyncSession,
    admin: SupabaseAdminClient,
    *,
    token: str,
    password: str,
) -> User:
    invite = await _find_invite(session, token, lock=True)
    if invite is None:
        raise APIError(404, "not_found")

    now = datetime.now(UTC)
    if invite.revoked_at is not None or _expired(invite, now):
        _raise_gone()
    if invite.accepted_at is not None:
        raise APIError(409, "invalid_state", message="This invite was already used.")

    existing = await session.scalar(
        select(User.id).where(User.email == invite.email)
    )
    if existing is not None:
        raise APIError(409, "email_conflict")

    try:
        user_id = await admin.create_user(invite.email, password)
    except SupabaseUserExistsError as exc:
        raise APIError(
            409,
            "invalid_state",
            message="An account already exists for this email.",
        ) from exc
    except SupabaseAdminError as exc:
        raise APIError(503, "dependency_unavailable") from exc

    profile = User(
        id=user_id,
        name=invite.name,
        email=invite.email,
        role=invite.role,
    )
    session.add(profile)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        await _delete_compensating_user(admin, user_id)
        raise APIError(409, "email_conflict") from exc

    invite.accepted_at = now
    invite.accepted_by_user_id = user_id
    await record_audit(
        session,
        action="auth.invite_accept",
        entity_type="user",
        entity_id=user_id,
        actor_user_id=user_id,
        summary="Staff invite accepted.",
        changes={"role": invite.role},
        created_at=now,
    )

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        await _delete_compensating_user(admin, user_id)
        raise APIError(409, "email_conflict") from exc
    return profile


async def _delete_compensating_user(
    admin: SupabaseAdminClient, user_id: UUID
) -> None:
    try:
        await admin.delete_user(user_id)
    except SupabaseAdminError:
        # The profile was not written; report the conflict. An operator can
        # reconcile the orphan Supabase user without leaking it in the API.
        pass
