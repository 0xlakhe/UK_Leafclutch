"""Admin enquiry hard delete."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.enquiries.queries import _locked_enquiry
from app.models import User
from app.services.audit import record_audit


async def delete_enquiry(
    session: AsyncSession, actor: User, enquiry_id: UUID
) -> None:
    enquiry = await _locked_enquiry(session, enquiry_id)
    await record_audit(
        session,
        action="enquiry.delete",
        entity_type="enquiry",
        entity_id=enquiry.id,
        actor_user_id=actor.id,
        summary="Enquiry deleted.",
        changes={"reason": "admin"},
    )
    await session.delete(enquiry)
    await session.commit()
