"""Admin enquiry status changes and notes."""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import APIError
from app.db.models import EnquiryNote, User
from app.features.audit.service import record_audit
from app.features.enquiries.queries import (
    _detail,
    _locked_enquiry,
    _note_schema,
    _status,
)
from app.features.enquiries.schemas import (
    EnquiryDetail,
    EnquiryPatch,
)
from app.features.enquiries.schemas import (
    EnquiryNote as EnquiryNoteSchema,
)


async def update_enquiry(
    session: AsyncSession,
    actor: User,
    enquiry_id: UUID,
    payload: EnquiryPatch,
) -> EnquiryDetail:
    enquiry = await _locked_enquiry(session, enquiry_id)
    changes: dict[str, Any] = {}

    if "first_replied_at" in payload.model_fields_set:
        replied_at = payload.first_replied_at
        if replied_at is not None and replied_at < enquiry.created_at:
            raise APIError(
                422,
                "validation_error",
                fields={
                    "first_replied_at": (
                        "The first reply cannot be before the enquiry was received."
                    )
                },
            )

    if "status" in payload.model_fields_set:
        new_status = _status(cast(str, payload.status))
        if new_status != enquiry.status:
            enquiry.status = new_status
            changes["status"] = new_status

    if "first_replied_at" in payload.model_fields_set:
        replied_at = payload.first_replied_at
        if replied_at != enquiry.first_replied_at:
            enquiry.first_replied_at = replied_at
            changes["first_replied_at"] = (
                replied_at.isoformat() if replied_at is not None else None
            )

    if changes:
        await record_audit(
            session,
            action="enquiry.status",
            entity_type="enquiry",
            entity_id=enquiry.id,
            actor_user_id=actor.id,
            summary="Enquiry status updated.",
            changes=changes,
        )
    await session.commit()
    return await _detail(session, enquiry)


async def add_note(
    session: AsyncSession,
    actor: User,
    enquiry_id: UUID,
    *,
    body: str,
) -> EnquiryNoteSchema:
    enquiry = await _locked_enquiry(session, enquiry_id)
    note = EnquiryNote(
        enquiry_id=enquiry.id,
        author_user_id=actor.id,
        body=body,
    )
    session.add(note)
    await session.flush()
    await record_audit(
        session,
        action="enquiry.note",
        entity_type="enquiry",
        entity_id=enquiry.id,
        actor_user_id=actor.id,
        summary="Enquiry note added.",
        changes={"note_id": str(note.id)},
    )
    await session.commit()
    await session.refresh(note)
    return _note_schema(note, actor.id, actor.name)
