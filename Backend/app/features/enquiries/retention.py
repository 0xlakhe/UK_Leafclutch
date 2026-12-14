"""24-month enquiry retention."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import months_before
from app.db.models import Enquiry
from app.features.audit.service import record_audit
from app.features.enquiries.submit import _now

RETENTION_MONTHS = 24

async def purge_expired_enquiries(
    session: AsyncSession, *, now: datetime | None = None
) -> int:
    """Hard-delete enquiries older than 24 months; notes and outbox cascade."""
    cutoff = months_before(now or _now(), RETENTION_MONTHS)
    deleted_ids = (
        await session.execute(
            delete(Enquiry)
            .where(Enquiry.created_at < cutoff)
            .returning(Enquiry.id)
        )
    ).scalars().all()
    deleted = len(deleted_ids)
    if deleted:
        await record_audit(
            session,
            action="enquiry.delete",
            entity_type="enquiry",
            summary="Expired enquiries deleted by retention.",
            changes={"reason": "retention", "count": deleted},
        )
    await session.commit()
    return deleted
