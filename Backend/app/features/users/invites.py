"""Admin invite administration.

Invites are app-managed for seven days: the token is generated here, only its
SHA-256 hash is stored, and the message is queued in ``email_outbox`` for the
Resend worker. Supabase's invite email is never used. Every mutation writes an
audit row without the email address, name, token or hash.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Literal, cast
from uuid import UUID

from sqlalchemy import Select, and_, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.contracts import UserSummary
from app.core.errors import APIError
from app.core.pagination import decode_cursor, encode_cursor
from app.db.models import EmailOutbox, Invite, User
from app.features.audit.service import record_audit
from app.features.users.invite_tokens import generate_invite_token, hash_invite_token
from app.features.users.schemas import AdminInvite

INVITE_TTL = timedelta(days=7)
InviteStatus = Literal["pending", "accepted", "expired", "revoked"]


def _now() -> datetime:
    return datetime.now(UTC)


def _invite_link(token: str) -> str:
    base = get_settings().app_base_url.rstrip("/")
    return f"{base}/admin/accept-invite?token={token}"


def _enqueue_invite_email(invite: Invite, token: str) -> EmailOutbox:
    message = EmailOutbox(
        kind="staff_invite",
        recipient=invite.email,
        subject="Your Leafclutch staff invitation",
        text_body=(
            f"Hello {invite.name},\n\n"
            "You have been invited to the Leafclutch admin panel.\n\n"
            f"Accept the invitation: {_invite_link(token)}\n\n"
            "This link expires in seven days. If you were not expecting this "
            "message, ignore it and tell the person who invited you.\n"
        ),
        template_data={
            "invite_id": str(invite.id),
            "role": invite.role,
            "expires_at": invite.expires_at.isoformat(),
        },
    )
    return message


def pending_invite_condition(now: datetime):
    """The live pending-invite predicate shared by listing and the dashboard."""
    return and_(
        Invite.accepted_at.is_(None),
        Invite.revoked_at.is_(None),
        Invite.expires_at > now,
    )


def _status_condition(status: InviteStatus, now: datetime):
    if status == "accepted":
        return Invite.accepted_at.is_not(None)
    if status == "revoked":
        return and_(Invite.accepted_at.is_(None), Invite.revoked_at.is_not(None))
    if status == "expired":
        return and_(
            Invite.accepted_at.is_(None),
            Invite.revoked_at.is_(None),
            Invite.expires_at <= now,
        )
    return pending_invite_condition(now)


def _escape_like(value: str) -> str:
    return (
        value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    )


def _search_condition(q: str):
    needle = f"%{_escape_like(q.strip().lower())}%"
    return or_(
        func.lower(Invite.name).like(needle, escape="\\"),
        func.lower(Invite.email).like(needle, escape="\\"),
    )


def _list_query(status: InviteStatus, q: str | None, now: datetime) -> Select:
    query = (
        select(Invite, User.id, User.name)
        .outerjoin(User, Invite.invited_by_user_id == User.id)
        .where(_status_condition(status, now))
    )
    if q and q.strip():
        query = query.where(_search_condition(q))
    return query.order_by(Invite.created_at.desc(), Invite.id.desc())


def _serialize(invite: Invite, invited_by_id, invited_by_name) -> AdminInvite:
    invited_by = (
        UserSummary(id=invited_by_id, name=invited_by_name)
        if invited_by_id is not None
        else None
    )
    return AdminInvite(
        id=invite.id,
        email=invite.email,
        name=invite.name,
        # The database check constraint limits the column to these two values.
        role=cast(Literal["Admin", "Editor"], invite.role),
        expires_at=invite.expires_at,
        created_at=invite.created_at,
        invited_by=invited_by,
    )


async def list_invites(
    session: AsyncSession,
    *,
    status: InviteStatus,
    q: str | None,
    cursor: str | None,
    limit: int,
) -> tuple[list[AdminInvite], str | None]:
    now = _now()
    query = _list_query(status, q, now)
    if cursor is not None:
        created_at, item_id = decode_cursor(cursor)
        query = query.where(
            tuple_(Invite.created_at, Invite.id) < (created_at, item_id)
        )

    rows = list((await session.execute(query.limit(limit + 1))).all())
    has_more = len(rows) > limit
    rows = rows[:limit]
    items = [
        _serialize(invite, invited_by_id, invited_by_name)
        for invite, invited_by_id, invited_by_name in rows
    ]
    next_cursor = (
        encode_cursor(rows[-1][0].created_at, rows[-1][0].id)
        if has_more and rows
        else None
    )
    return items, next_cursor


async def create_invite(
    session: AsyncSession,
    actor: User,
    *,
    email: str,
    name: str,
    role: str,
) -> Invite:
    existing_profile = await session.scalar(
        select(User.id).where(User.email == email)
    )
    if existing_profile is not None:
        raise APIError(409, "email_conflict")

    now = _now()
    pending = await session.scalar(
        select(Invite.id)
        .where(
            Invite.email == email,
            Invite.accepted_at.is_(None),
            Invite.revoked_at.is_(None),
            Invite.expires_at > now,
        )
        .limit(1)
    )
    if pending is not None:
        raise APIError(
            409,
            "invalid_state",
            message="An invite is already pending for this email.",
        )

    token = generate_invite_token()
    invite = Invite(
        name=name,
        email=email,
        role=role,
        token_hash=hash_invite_token(token),
        invited_by_user_id=actor.id,
        created_at=now,
        expires_at=now + INVITE_TTL,
    )
    session.add(invite)
    await session.flush()
    session.add(_enqueue_invite_email(invite, token))
    await record_audit(
        session,
        action="auth.invite",
        entity_type="invite",
        entity_id=invite.id,
        actor_user_id=actor.id,
        summary="Staff invite created.",
        changes={
            "action": "create",
            "role": role,
            "expires_at": invite.expires_at.isoformat(),
        },
        created_at=now,
    )
    await session.commit()
    await session.refresh(invite)
    return invite


async def _locked_invite(session: AsyncSession, invite_id: UUID) -> Invite:
    invite = await session.scalar(
        select(Invite).where(Invite.id == invite_id).with_for_update()
    )
    if invite is None:
        raise APIError(404, "not_found")
    return invite


def _reject_unresendable(invite: Invite) -> None:
    if invite.accepted_at is not None:
        raise APIError(
            409, "invalid_state", message="This invite was already accepted."
        )
    if invite.revoked_at is not None:
        raise APIError(
            409, "invalid_state", message="This invite was revoked."
        )


async def resend_invite(
    session: AsyncSession, actor: User, invite_id: UUID
) -> None:
    invite = await _locked_invite(session, invite_id)
    _reject_unresendable(invite)
    now = _now()

    if invite.expires_at <= now:
        invite.revoked_at = now
        await record_audit(
            session,
            action="auth.invite",
            entity_type="invite",
            entity_id=invite.id,
            actor_user_id=actor.id,
            summary="Expired staff invite revoked before replacement.",
            changes={"action": "revoke", "reason": "expired"},
            created_at=now,
        )
        token = generate_invite_token()
        replacement = Invite(
            name=invite.name,
            email=invite.email,
            role=invite.role,
            token_hash=hash_invite_token(token),
            invited_by_user_id=actor.id,
            created_at=now,
            expires_at=now + INVITE_TTL,
        )
        session.add(replacement)
        await session.flush()
        session.add(_enqueue_invite_email(replacement, token))
        await record_audit(
            session,
            action="auth.invite",
            entity_type="invite",
            entity_id=replacement.id,
            actor_user_id=actor.id,
            summary="Expired staff invite replaced.",
            changes={
                "action": "replace",
                "role": replacement.role,
                "expires_at": replacement.expires_at.isoformat(),
            },
            created_at=now,
        )
    else:
        token = generate_invite_token()
        invite.token_hash = hash_invite_token(token)
        session.add(_enqueue_invite_email(invite, token))
        await record_audit(
            session,
            action="auth.invite",
            entity_type="invite",
            entity_id=invite.id,
            actor_user_id=actor.id,
            summary="Staff invite resent.",
            changes={
                "action": "resend",
                "role": invite.role,
                "expires_at": invite.expires_at.isoformat(),
            },
            created_at=now,
        )

    await session.commit()


async def revoke_invite(
    session: AsyncSession, actor: User, invite_id: UUID
) -> None:
    invite = await _locked_invite(session, invite_id)
    if invite.accepted_at is not None:
        raise APIError(
            409, "invalid_state", message="An accepted invite cannot be revoked."
        )
    if invite.revoked_at is not None:
        return

    now = _now()
    invite.revoked_at = now
    await record_audit(
        session,
        action="auth.invite",
        entity_type="invite",
        entity_id=invite.id,
        actor_user_id=actor.id,
        summary="Staff invite revoked.",
        changes={"action": "revoke"},
        created_at=now,
    )
    await session.commit()
