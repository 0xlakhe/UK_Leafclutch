"""Admin-initiated credential and TOTP factor reset.

Supabase Auth owns passwords and factors. FastAPI calls the Admin API only:
``generate_link`` (recovery) returns a one-time link which is queued through
``email_outbox`` for Resend, and the admin factor endpoints remove TOTP. The
recovery link, factor ids and any secret are never returned, logged or written
to an audit row.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.supabase_admin import SupabaseAdminClient, SupabaseAdminError
from app.core.config import get_settings
from app.core.errors import APIError
from app.db.models import EmailOutbox, User
from app.features.audit.service import record_audit
from app.features.users.service import get_user


async def send_password_reset(
    session: AsyncSession,
    admin: SupabaseAdminClient,
    actor: User,
    user_id: UUID,
) -> None:
    profile = await get_user(session, user_id)
    base = get_settings().app_base_url.rstrip("/")
    try:
        link = await admin.generate_recovery_link(
            profile.email, f"{base}/admin/reset-password"
        )
    except SupabaseAdminError as exc:
        raise APIError(503, "dependency_unavailable") from exc

    now = datetime.now(UTC)
    session.add(
        EmailOutbox(
            kind="staff_password_reset",
            recipient=profile.email,
            subject="Reset your Leafclutch password",
            text_body=(
                f"Hello {profile.name},\n\n"
                "An administrator asked us to send you a password reset link "
                "for the Leafclutch admin panel.\n\n"
                f"Reset your password: {link}\n\n"
                "This link expires shortly and can be used once. If you did not "
                "expect it, ignore this message and tell an administrator.\n"
            ),
            template_data={"user_id": str(profile.id)},
        )
    )
    await record_audit(
        session,
        action="auth.password_reset",
        entity_type="user",
        entity_id=profile.id,
        actor_user_id=actor.id,
        summary="Admin-initiated password reset queued.",
        changes={"source": "admin"},
        created_at=now,
    )
    await session.commit()


async def reset_mfa(
    session: AsyncSession,
    admin: SupabaseAdminClient,
    actor: User,
    user_id: UUID,
) -> None:
    profile = await get_user(session, user_id)
    try:
        factors = await admin.list_totp_factors(profile.id)
        for factor_id in factors:
            await admin.delete_factor(profile.id, factor_id)
    except SupabaseAdminError as exc:
        raise APIError(503, "dependency_unavailable") from exc

    now = datetime.now(UTC)
    profile.mfa_enrolled_at = None
    await record_audit(
        session,
        action="auth.mfa_reset",
        entity_type="user",
        entity_id=profile.id,
        actor_user_id=actor.id,
        summary="TOTP factors reset by an administrator.",
        changes={"factors_removed": len(factors)},
        created_at=now,
    )
    await session.commit()
