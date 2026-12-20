"""Admin staff profile reads and lifecycle changes.

Authorisation is enforced by the route dependency before these functions run.
The service owns the last-active-Admin check, the Supabase ban/unban calls and
the ``public.revoke_user_sessions`` call that a disable needs. The database
trigger remains the final, race-resistant guard; a trigger rejection is mapped
back to the contract's ``409 last_admin``.

Audit rows carry role/name/state metadata only. No display name, email, token,
password or TOTP secret is ever written to ``summary`` or ``changes``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, text, tuple_
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.supabase_admin import SupabaseAdminClient, SupabaseAdminError
from app.core.errors import APIError
from app.core.pagination import decode_cursor, encode_cursor
from app.db.models import User
from app.features.audit.service import record_audit


async def list_users(
    session: AsyncSession, *, cursor: str | None, limit: int
) -> tuple[list[User], str | None]:
    query = select(User).order_by(User.created_at.desc(), User.id.desc())
    if cursor is not None:
        created_at, item_id = decode_cursor(cursor)
        query = query.where(tuple_(User.created_at, User.id) < (created_at, item_id))

    rows = list(await session.scalars(query.limit(limit + 1)))
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = (
        encode_cursor(rows[-1].created_at, rows[-1].id)
        if has_more and rows
        else None
    )
    return rows, next_cursor


async def get_user(session: AsyncSession, user_id: UUID) -> User:
    profile = await session.scalar(select(User).where(User.id == user_id))
    if profile is None:
        raise APIError(404, "not_found")
    return profile


async def _other_active_admin_exists(
    session: AsyncSession, user_id: UUID
) -> bool:
    # Deliberately unlocked: the users_guard trigger re-checks under a row
    # lock during the update, so a concurrent demotion still fails safely
    # instead of deadlocking two Admins acting on each other.
    other = await session.scalar(
        select(User.id)
        .where(
            User.role == "Admin",
            User.disabled_at.is_(None),
            User.id != user_id,
        )
        .limit(1)
    )
    return other is not None


async def update_user(
    session: AsyncSession,
    admin: SupabaseAdminClient,
    actor: User,
    user_id: UUID,
    *,
    name: str | None,
    role: str | None,
    disabled: bool | None,
) -> User:
    profile = await session.scalar(
        select(User).where(User.id == user_id).with_for_update()
    )
    if profile is None:
        raise APIError(404, "not_found")

    now = datetime.now(UTC)
    target_role = profile.role if role is None else role
    target_disabled = (
        profile.disabled_at is not None if disabled is None else disabled
    )
    was_active_admin = profile.role == "Admin" and profile.disabled_at is None
    will_be_active_admin = target_role == "Admin" and not target_disabled
    if (
        was_active_admin
        and not will_be_active_admin
        and not await _other_active_admin_exists(session, user_id)
    ):
        raise APIError(409, "last_admin")

    if role is not None and role != profile.role:
        await record_audit(
            session,
            action="user.role_change",
            entity_type="user",
            entity_id=profile.id,
            actor_user_id=actor.id,
            summary="Staff role changed.",
            changes={"from": profile.role, "to": role},
            created_at=now,
        )
        profile.role = role

    if name is not None and name != profile.name:
        await record_audit(
            session,
            action="user.name_change",
            entity_type="user",
            entity_id=profile.id,
            actor_user_id=actor.id,
            summary="Staff display name changed.",
            changes={},
            created_at=now,
        )
        profile.name = name

    if disabled is True and profile.disabled_at is None:
        profile.disabled_at = now
        await _ban(session, admin, profile.id)
        await session.execute(
            text("SELECT public.revoke_user_sessions(:user_id)"),
            {"user_id": profile.id},
        )
        await record_audit(
            session,
            action="user.disable",
            entity_type="user",
            entity_id=profile.id,
            actor_user_id=actor.id,
            summary="Staff account disabled.",
            changes={"disabled": True},
            created_at=now,
        )
    elif disabled is False and profile.disabled_at is not None:
        try:
            await admin.unban_user(profile.id)
        except SupabaseAdminError as exc:
            await session.rollback()
            raise APIError(503, "dependency_unavailable") from exc
        profile.disabled_at = None
        await record_audit(
            session,
            action="user.enable",
            entity_type="user",
            entity_id=profile.id,
            actor_user_id=actor.id,
            summary="Staff account enabled.",
            changes={"disabled": False},
            created_at=now,
        )

    await _commit(session)
    await session.refresh(profile)
    return profile


async def _ban(
    session: AsyncSession, admin: SupabaseAdminClient, user_id: UUID
) -> None:
    try:
        await admin.ban_user(user_id)
    except SupabaseAdminError as exc:
        await session.rollback()
        raise APIError(503, "dependency_unavailable") from exc


async def _commit(session: AsyncSession) -> None:
    try:
        await session.commit()
    except DBAPIError as exc:
        await session.rollback()
        if "last active Admin" in str(exc.orig):
            raise APIError(409, "last_admin") from exc
        raise
