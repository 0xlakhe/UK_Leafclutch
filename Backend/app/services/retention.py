"""Retention helpers for delivered mail that contains a one-time link.

Staff invites and Admin-initiated password resets carry a raw token in the
``email_outbox`` body. The row is kept long enough to investigate a delivery,
then purged; unsent and failed rows stay for the worker and the Admin. Enquiry
mail and the 24-month enquiry deletion are handled by ``app.services.enquiries``
and the audit delete by ``app.services.audit``.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import and_, delete, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import utc_now
from app.models import EmailOutbox

OUTBOX_LINK_KINDS = ("staff_invite", "staff_password_reset")
OUTBOX_LINK_RETENTION_HOURS = 24


async def purge_delivered_outbox_links(
    session: AsyncSession, *, now: datetime | None = None
) -> int:
    """Delete delivered invite and recovery rows older than the grace period."""
    cutoff = (now or utc_now()) - timedelta(hours=OUTBOX_LINK_RETENTION_HOURS)
    delivered_before_cutoff = or_(
        EmailOutbox.sent_at < cutoff,
        and_(
            EmailOutbox.sent_at.is_(None),
            EmailOutbox.created_at < cutoff,
        ),
    )
    deleted_ids = (
        await session.execute(
            delete(EmailOutbox)
            .where(
                EmailOutbox.kind.in_(OUTBOX_LINK_KINDS),
                EmailOutbox.status == "sent",
                delivered_before_cutoff,
            )
            .returning(EmailOutbox.id)
        )
    ).scalars().all()
    await session.commit()
    return len(deleted_ids)
