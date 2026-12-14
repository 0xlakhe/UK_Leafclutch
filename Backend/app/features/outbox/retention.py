"""Retention helpers for mail that contains a one-time staff link.

Staff invites and Admin-initiated password resets carry a raw token in the
``email_outbox`` body. Delivered rows are kept long enough to investigate a
delivery, then purged after 24 hours. Permanently failed rows stay available
for inspection and resend for the seven-day invite window, then are purged so
the raw link cannot outlive the invite. Pending rows stay for the worker.
Enquiry mail and the 24-month enquiry deletion are handled by
``app.services.enquiries`` and the audit delete by ``app.features.audit.service``.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import and_, delete, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import utc_now
from app.db.models import EmailOutbox

OUTBOX_LINK_KINDS = ("staff_invite", "staff_password_reset")
OUTBOX_LINK_RETENTION_HOURS = 24
OUTBOX_FAILED_LINK_RETENTION_DAYS = 7


async def purge_outbox_links(
    session: AsyncSession, *, now: datetime | None = None
) -> int:
    """Delete delivered staff links after 24h and failed ones after seven days."""
    current = now or utc_now()
    delivered_cutoff = current - timedelta(hours=OUTBOX_LINK_RETENTION_HOURS)
    failed_cutoff = current - timedelta(days=OUTBOX_FAILED_LINK_RETENTION_DAYS)
    delivered_before_cutoff = or_(
        EmailOutbox.sent_at < delivered_cutoff,
        and_(
            EmailOutbox.sent_at.is_(None),
            EmailOutbox.created_at < delivered_cutoff,
        ),
    )
    # Failed rows are terminal after the last retry. Keep them for the invite
    # window so an Admin can inspect or resend, but never beyond it.
    expired_link = or_(
        and_(
            EmailOutbox.status == "sent",
            delivered_before_cutoff,
        ),
        and_(
            EmailOutbox.status == "failed",
            EmailOutbox.created_at < failed_cutoff,
        ),
    )
    deleted_ids = (
        await session.execute(
            delete(EmailOutbox)
            .where(
                EmailOutbox.kind.in_(OUTBOX_LINK_KINDS),
                expired_link,
            )
            .returning(EmailOutbox.id)
        )
    ).scalars().all()
    await session.commit()
    return len(deleted_ids)
