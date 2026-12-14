"""Profile loading and sign-in bookkeeping for authenticated staff."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.core.security import VerifiedToken
from app.db.models import User
from app.features.audit.service import record_audit
from app.features.auth.schemas import AuthSessionResponse, AuthUser, SessionInfo

IDLE_TIMEOUT = timedelta(hours=12)


def utcnow() -> datetime:
    return datetime.now(UTC)


def idle_expires_at(last_seen_at: datetime) -> datetime:
    return last_seen_at + IDLE_TIMEOUT


def is_idle(last_seen_at: datetime | None, now: datetime | None = None) -> bool:
    if last_seen_at is None:
        return True
    now = now or utcnow()
    return now - last_seen_at >= IDLE_TIMEOUT


async def load_profile(
    session: AsyncSession,
    token: VerifiedToken,
    *,
    enforce_idle: bool,
    lock: bool = False,
) -> User:
    query = select(User).where(User.id == token.sub)
    if lock:
        query = query.with_for_update()
    profile = await session.scalar(query)
    if profile is None or profile.disabled_at is not None:
        raise APIError(403, "forbidden")
    if enforce_idle and is_idle(profile.last_seen_at):
        raise APIError(401, "session_idle")
    return profile


async def _record_first_mfa(
    session: AsyncSession, profile: User, token: VerifiedToken, now: datetime
) -> None:
    if token.aal != "aal2" or profile.mfa_enrolled_at is not None:
        return
    profile.mfa_enrolled_at = now
    await record_audit(
        session,
        action="auth.mfa_enrolled",
        entity_type="user",
        entity_id=profile.id,
        actor_user_id=profile.id,
        summary="First second-factor request recorded.",
        changes={"aal": "aal2"},
        created_at=now,
    )


async def register_sign_in(
    session: AsyncSession, token: VerifiedToken
) -> tuple[User, datetime]:
    """Register a successful BFF sign-in and sync the verified JWT email.

    A fresh BFF sign-in starts a new idle window; the 12-hour check belongs to
    subsequent authenticated requests such as ``GET /auth/me``.
    """
    profile = await load_profile(
        session, token, enforce_idle=False, lock=True
    )
    now = utcnow()

    if profile.email.casefold() != token.email:
        conflict = await session.scalar(
            select(User.id).where(
                User.email == token.email, User.id != profile.id
            )
        )
        if conflict is not None:
            raise APIError(409, "email_conflict")
        profile.email = token.email

    profile.last_sign_in_at = now
    profile.last_seen_at = now
    await _record_first_mfa(session, profile, token, now)
    await record_audit(
        session,
        action="auth.sign_in",
        entity_type="user",
        entity_id=profile.id,
        actor_user_id=profile.id,
        summary="Staff sign-in registered.",
        changes={"aal": token.aal},
        created_at=now,
    )

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise APIError(409, "email_conflict") from exc
    return profile, now


async def touch_session(
    session: AsyncSession, profile: User, token: VerifiedToken
) -> datetime:
    """Refresh last_seen_at for an authenticated request."""
    now = utcnow()
    profile.last_seen_at = now
    await _record_first_mfa(session, profile, token, now)
    await session.commit()
    return now


def build_session_response(
    profile: User, token: VerifiedToken, last_seen_at: datetime
) -> AuthSessionResponse:
    return AuthSessionResponse(
        user=AuthUser.model_validate(profile),
        session=SessionInfo(
            session_id=token.session_id,
            aal=token.aal,
            idle_expires_at=idle_expires_at(last_seen_at),
            token_expires_at=token.expires_at,
        ),
    )
